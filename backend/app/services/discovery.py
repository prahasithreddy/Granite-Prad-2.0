import asyncio
import hashlib
import re
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.core.config import Settings
from app.core.countries import get_country_name
from app.core.database import now
from app.models import Buyer, DiscoveryCandidate, DiscoveryRun, Job, Product, RawRecord
from app.providers.discovery import get_providers, provider_by_name
from app.providers.web import CollectionError
from app.services.audit import audit
from app.services.buyers import columns

MAX_SEARCHES_PER_RUN = 60


def create_run(db, payload, actor, settings: Settings):
    if not settings.discovery_enabled:
        raise HTTPException(503, "Product discovery is disabled by the operator.")
    db.commit()
    db.execute(text("BEGIN IMMEDIATE"))
    product = db.get(Product, payload.product_id)
    if not product or product.status != "active":
        raise HTTPException(422, "Select an active product before starting discovery.")
    if not product.search_keywords:
        raise HTTPException(422, "Add at least one relevant search keyword to this product first.")
    if product.target_countries and not set(payload.countries).issubset(product.target_countries):
        raise HTTPException(422, "Selected countries must be included in the product's target markets.")
    existing = db.scalars(select(DiscoveryRun).where(DiscoveryRun.product_id == product.id)
                         .order_by(DiscoveryRun.created_at.desc()).limit(30))
    terms = payload.industries or settings.discovery_buyer_terms[:2]
    for run in existing:
        if set(run.countries) == set(payload.countries) and set(run.industries or []) == set(terms) \
                and db.scalar(select(Job.id).where(
            Job.discovery_run_id == run.id, Job.status.in_(["queued", "running"])).limit(1)):
            db.commit()
            return run
    pending = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"])))
    if pending >= 150:
        raise HTTPException(429, "Finish pending collection jobs before starting another discovery run.")
    if not terms or any(not term.strip() or len(term) > 100 for term in terms):
        raise HTTPException(503, "Configure one or two bounded discovery buyer-role search terms.")
    if len(terms) * len(payload.countries) > MAX_SEARCHES_PER_RUN:
        raise HTTPException(422, f"Too many searches in one run ({len(terms) * len(payload.countries)}). "
                                 f"Countries x industries must be at most {MAX_SEARCHES_PER_RUN}.")
    # Snapshot product keywords: subsequent edits cannot silently change an in-flight run.
    keywords = product.search_keywords[:5]
    queries = [{"country": country, "industry": term,
                "query": f'{product.name} {keywords[index % len(keywords)]} {term} {get_country_name(country)}'}
               for country in payload.countries for index, term in enumerate(terms)]
    provider_names = " + ".join(p.name for p in get_providers())
    run = DiscoveryRun(product_id=product.id, actor_id=actor.id, product_name=product.name,
                       countries=payload.countries, keywords=keywords, queries=queries,
                       industries=terms,
                       provider=provider_names,
                       max_candidates_per_country=payload.max_candidates_per_country)
    db.add(run)
    db.flush()
    for query in queries:
        db.add(Job(kind="search_product", country=query["country"], actor_id=actor.id,
                   discovery_run_id=run.id,
                   payload={"query": query["query"], "industry": query["industry"]}))
    audit(db, actor.id, "discovery.policy_acknowledged_and_started", "discovery_run", run.id)
    db.commit()
    return run


def run_dict(db, run, detailed=False):
    jobs = list(db.scalars(select(Job).where(Job.discovery_run_id == run.id).order_by(Job.created_at)))
    candidates = list(db.scalars(select(DiscoveryCandidate).where(DiscoveryCandidate.run_id == run.id)))
    searches = [job for job in jobs if job.kind == "search_product"]
    counts = {"candidates": len(candidates), "searches_total": len(searches),
              "searches_done": sum(j.status in {"succeeded", "failed"} for j in searches)}
    counts.update({key: sum(c.status == status for c in candidates) for key, status in [
        ("collected", "collected"), ("rejected", "rejected"), ("failed", "failed"), ("duplicates", "duplicate")]})
    active = any(j.status in {"queued", "running"} for j in jobs)
    if active:
        status = "queued" if all(j.status == "queued" and j.attempts == 0 for j in jobs) else "running"
    elif searches and all(j.status == "failed" for j in searches):
        status = "failed"
    elif any(j.status == "failed" for j in jobs):
        status = "partial"
    else:
        status = "completed"
    result = {k: v for k, v in columns(run).items() if k != "actor_id"}
    result.update(status=status, counts=counts)
    if detailed:
        from app.api.jobs import job_dict
        result.update(candidates=[columns(c) for c in candidates], jobs=[job_dict(j) for j in jobs])
    return result


def rejected_domain(host: str, settings: Settings) -> bool:
    return any(host == excluded or host.endswith("." + excluded)
               for excluded in settings.discovery_excluded_domains)


async def execute_search(sessions, job_id, token, settings):
    if not settings.discovery_enabled:
        raise CollectionError("Search disabled by operator.")
    with sessions() as db:
        job = db.get(Job, job_id)
        if job.lease_token != token or job.lease_until <= now():
            return
        query, country, raw_id = job.payload["query"], job.country, job.raw_record_id
        industry = job.payload.get("industry", "")
    if not raw_id:
        page, used_provider, last_error = None, None, None
        for candidate_provider in get_providers():
            try:
                page = await asyncio.wait_for(candidate_provider.search(query, country), timeout=90)
                used_provider = candidate_provider
                break
            except CollectionError as exc:
                last_error = exc
                continue
        if page is None:
            raise last_error
        with sessions() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            job = db.get(Job, job_id)
            if job.lease_token != token or job.lease_until <= now():
                return
            raw = RawRecord(source_url=page.url, body=page.text, method="public_search",
                            parser_version=used_provider.name, content_hash=hashlib.sha256(page.text.encode()).hexdigest())
            db.add(raw)
            db.flush()
            job.raw_record_id = raw.id
            raw_id = raw.id
            db.commit()
    with sessions() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        job = db.get(Job, job_id)
        if job.lease_token != token or job.lease_until <= now():
            return
        raw = db.get(RawRecord, raw_id)
        from app.providers.web import Page
        hits = provider_by_name(raw.parser_version).parse(Page(raw.source_url, raw.body, 200))
        run = db.get(DiscoveryRun, job.discovery_run_id)
        accepted = db.scalar(select(func.count()).select_from(DiscoveryCandidate).where(
            DiscoveryCandidate.run_id == run.id, DiscoveryCandidate.country == country,
            DiscoveryCandidate.status != "rejected"))
        processed = 0
        for hit in hits:
            domain = (urlsplit(hit.url).hostname or "").lower().removeprefix("www.")
            if db.scalar(select(DiscoveryCandidate.id).where(
                DiscoveryCandidate.run_id == run.id, DiscoveryCandidate.country == country,
                DiscoveryCandidate.domain == domain)):
                continue
            if accepted >= run.max_candidates_per_country:
                break
            candidate = DiscoveryCandidate(run_id=run.id, country=country, domain=domain,
                url=hit.url, title=hit.title, snippet=hit.snippet, search_query=query, industry=industry,
                search_url=raw.source_url, raw_record_id=raw.id)
            db.add(candidate)
            db.flush()
            processed += 1
            if rejected_domain(domain, settings):
                candidate.status, candidate.reason = "rejected", "Directory, marketplace or social domain; not treated as a company website."
                continue
            existing = db.scalar(select(Buyer).where(Buyer.domain == domain).limit(1))
            pending = db.scalar(select(Job).where(Job.url == hit.url,
                               Job.status.in_(["queued", "running"])).limit(1))
            if existing or pending:
                candidate.status = "duplicate"
                candidate.reason = "Domain already recorded or URL queued; review identity/market separately. No automatic merge."
                candidate.buyer_id = existing.id if existing else None
            else:
                queued = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"])))
                if queued >= 200:
                    candidate.status, candidate.reason = "failed", "Local queue capacity reached; start a later run."
                else:
                    db.add(Job(url=hit.url, country=country, actor_id=run.actor_id,
                               discovery_run_id=run.id, candidate_id=candidate.id,
                               payload={"keywords": run.keywords}))
                    candidate.reason = "Discovered by product/country search; awaiting page evidence. Location and purchasing intent unverified."
            accepted += 1
            db.flush()
        raw.status, raw.parsed = "parsed", {"query": query, "country": country, "result_count": len(hits)}
        job.status, job.finished_at, job.lease_token = "succeeded", now(), None
        job.records_processed, job.records_successful, job.records_failed = processed, processed, 0
        job.error = None
        audit(db, job.actor_id, "discovery.search_completed", "job", job.id)
        db.commit()


def relevance_failure(text, keywords):
    if not any(re.search(r"(?<!\w)" + re.escape(word.casefold()) + r"(?!\w)", text.casefold())
               for word in keywords):
        return "Collected page does not support the selected product keywords. No buyer record created."
    return None