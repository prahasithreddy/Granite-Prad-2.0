import asyncio
import hashlib
import logging
import random

import aiohttp
from sqlalchemy import func, select, text

from app.api.schemas import BuyerInput
from app.core.config import Settings
from app.core.database import now, uid
from app.core.security import future
from app.models import Buyer, Contact, DiscoveryCandidate, Evidence, Job, RawRecord
from app.providers.extraction import contact_page_links, extract
from app.providers.web import CollectionError, RetryableCollectionError, collect
from app.services.assessment import assess
from app.services.audit import audit
from app.services.buyers import enrich_contacts, merge_contacts, promote, refresh
from app.services.discovery import execute_search, relevance_failure

logger = logging.getLogger(__name__)

MAX_CONTACT_PAGES = 2
QUEUE_CAPACITY = 200


def queue_contact_pages(db, job: Job, buyer: Buyer, raw: RawRecord) -> int:
    """Queue the company's contact/about pages when the first page lacked an email or phone.

    Each page is a separate bounded job, so robots.txt, size limits and retries still apply.
    """
    contacts = list(db.scalars(select(Contact).where(Contact.buyer_id == buyer.id)))
    if any(c.email for c in contacts) and any(c.phone for c in contacts):
        return 0
    queued = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"])))
    queued_pages = 0
    for url in contact_page_links(raw.body, raw.source_url, MAX_CONTACT_PAGES):
        if queued + queued_pages >= QUEUE_CAPACITY:
            break
        if db.scalar(select(Job.id).where(Job.url == url, Job.buyer_id == buyer.id).limit(1)):
            continue
        db.add(Job(kind="enrich_contacts", url=url, country=buyer.country, actor_id=job.actor_id,
                   buyer_id=buyer.id, payload={"parent_job_id": job.id}))
        queued_pages += 1
    return queued_pages


def claim(sessions) -> tuple[str, str] | None:
    with sessions() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        # Recover only expired leases. A crashed final attempt becomes visibly failed.
        for expired in db.scalars(select(Job).where(Job.status == "running", Job.lease_until < now())):
            expired.status = "failed" if expired.attempts >= 3 else "queued"
            expired.error = "Worker lease expired; interrupted work recovered."
            expired.lease_token = None
            if expired.status == "failed":
                expired.finished_at, expired.records_failed = now(), 1
                if expired.candidate_id:
                    candidate = db.get(DiscoveryCandidate, expired.candidate_id)
                    candidate.status, candidate.reason = "failed", expired.error
        db.flush()
        job = db.scalar(select(Job).where(Job.status == "queued", Job.available_at <= now())
                        .order_by(Job.created_at).limit(1))
        if not job:
            db.commit()
            return None
        token = uid()
        job.status, job.started_at = "running", now()
        job.attempts += 1
        job.lease_until, job.lease_token = future(seconds=180), token
        db.commit()
        return job.id, token


async def execute(sessions, job_id: str, token: str, settings: Settings | None = None):
    with sessions() as db:
        job = db.get(Job, job_id)
        if not job or job.status != "running" or job.lease_token != token or job.lease_until <= now():
            return
        url, country, raw_id, kind = job.url, job.country, job.raw_record_id, job.kind
    try:
        if kind == "search_product":
            await execute_search(sessions, job_id, token, settings or Settings())
            return
        # Raw acquisition is committed independently so failed parsing is reprocessable.
        if not raw_id:
            page = await asyncio.wait_for(collect(url), timeout=90)
            with sessions() as db:
                db.execute(text("BEGIN IMMEDIATE"))
                job = db.get(Job, job_id)
                if job.lease_token != token or job.lease_until <= now():
                    return
                raw = RawRecord(source_url=page.url, body=page.text,
                                method=kind if kind in {"refresh_website", "enrich_contacts"} else "public_website",
                                content_hash=hashlib.sha256(page.text.encode()).hexdigest())
                db.add(raw)
                db.flush()
                job.raw_record_id = raw.id
                db.commit()
                raw_id = raw.id
        if kind in {"refresh_website", "enrich_contacts"}:
            with sessions() as db:
                db.execute(text("BEGIN IMMEDIATE"))
                job = db.get(Job, job_id)
                if job.lease_token != token or job.lease_until <= now():
                    return
                raw = db.get(RawRecord, raw_id)
                extracted = extract(raw.body)
                buyer = db.get(Buyer, job.buyer_id)
                if kind == "enrich_contacts":
                    new_contacts = enrich_contacts(db, buyer, raw, extracted)
                else:
                    new_contacts = refresh(db, buyer, raw, extracted)
                job.status, job.buyer_id, job.finished_at = "succeeded", buyer.id, now()
                job.records_processed, job.records_successful, job.records_failed = 1, 1, 0
                job.error, job.lease_token = None, None
                audit(db, job.actor_id, "buyer.contacts_enriched" if kind == "enrich_contacts"
                      else "buyer.refreshed", "buyer", buyer.id)
                db.commit()
            logger.info("job_finished job_id=%s outcome=refreshed new_contacts=%s", job_id, new_contacts)
            return
        with sessions() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            job = db.get(Job, job_id)
            if job.lease_token != token or job.lease_until <= now():
                return
            raw = db.get(RawRecord, raw_id)
            extracted = extract(raw.body)
            candidate = db.get(DiscoveryCandidate, job.candidate_id) if job.candidate_id else None
            if candidate:
                rejection = relevance_failure(extracted.text, job.payload.get("keywords", []))
                if rejection:
                    candidate.status, candidate.reason = "rejected", rejection
                    raw.status, raw.parsed = "rejected", {"reason": rejection}
                    job.status, job.finished_at, job.lease_token = "succeeded", now(), None
                    job.records_processed, job.records_successful, job.records_failed = 1, 0, 0
                    audit(db, job.actor_id, "discovery.candidate_rejected", "discovery_candidate", candidate.id)
                    db.commit()
                    return
            payload = BuyerInput(name=extracted.name, country=country, website=raw.source_url,
                                 description=extracted.description or extracted.text[:300],
                                 address=extracted.address, source_url=raw.source_url,
                                 source_excerpt=extracted.text)

            raw.parsed, raw.status = payload.model_dump(), "validated"
            buyer = promote(db, payload, raw)
            if extracted.address and not buyer.address:
                buyer.address = extracted.address
                db.add(Evidence(
                    buyer_id=buyer.id, raw_record_id=raw.id,
                    field="address", value=extracted.address,
                    source_url=raw.source_url,
                    excerpt="Published company postal/street address."
                ))
            if candidate:
                if candidate.industry and buyer.buyer_category == "Unknown":
                    # Segment the company was found under; labelled as search targeting, not verified.
                    buyer.buyer_category = candidate.industry.title()[:100]
                    db.add(Evidence(buyer_id=buyer.id, raw_record_id=candidate.raw_record_id,
                        field="business_type", value=buyer.buyer_category,
                        source_url=candidate.search_url,
                        excerpt="Industry/buyer segment used in the discovery search. Not independently verified."))
                candidate.status, candidate.buyer_id = "collected", buyer.id
                candidate.reason = "Page contains selected product keywords. Company identity, target-country location and purchasing intent still require review."
                db.add(Evidence(buyer_id=buyer.id, raw_record_id=candidate.raw_record_id,
                    field="discovery_provenance", value=candidate.search_query,
                    source_url=candidate.search_url,
                    excerpt="Discovered through product/country search. Search targeting does not verify location or buyer activity."))
            merge_contacts(db, buyer, raw, extracted)
            queued_pages = queue_contact_pages(db, job, buyer, raw)
            db.flush()
            assess(db, buyer)
            job.status, job.buyer_id, job.finished_at = "succeeded", buyer.id, now()
            job.records_processed, job.records_successful, job.records_failed = 1, 1, 0
            job.error, job.lease_token = None, None
            audit(db, job.actor_id, "collection.succeeded", "buyer", buyer.id)
            db.commit()
        logger.info("job_finished job_id=%s outcome=succeeded contact_pages_queued=%s", job_id, queued_pages)
    except Exception as exc:
        transient = isinstance(exc, (RetryableCollectionError, aiohttp.ClientError, TimeoutError))
        message = str(exc) if isinstance(exc, CollectionError) else "Collection failed; source unavailable or processing error."
        with sessions() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            job = db.get(Job, job_id)
            if job.lease_token != token:
                return
            retry = transient and job.attempts < 3
            job.status = "queued" if retry else "failed"
            job.error, job.records_processed, job.records_failed = message, 1, 1
            delay = max(60 * 2 ** job.attempts + random.uniform(1, 10),
                        exc.retry_after if isinstance(exc, RetryableCollectionError) else 0)
            job.available_at = future(seconds=delay)
            job.finished_at = None if retry else now()
            job.lease_token = None
            if job.candidate_id:
                candidate = db.get(DiscoveryCandidate, job.candidate_id)
                candidate.status = "queued" if retry else "failed"
                candidate.reason = message
            audit(db, job.actor_id, "collection.retry" if retry else "collection.failed", "job", job.id)
            db.commit()
        logger.warning("job_failed job_id=%s exception_type=%s retry=%s", job_id, type(exc).__name__, retry)