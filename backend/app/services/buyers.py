import hashlib
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import BuyerInput
from app.core.database import now
from app.models import (
    AIInterpretation,
    Assessment,
    Buyer,
    Contact,
    Evidence,
    Product,
    RawRecord,
    SystemConfig,
)
from app.providers.extraction import Extracted
from app.services.assessment import assess


def columns(record) -> dict:
    return {column.name: getattr(record, column.name) for column in record.__table__.columns}


def buyer_dict(buyer: Buyer) -> dict:
    return {k: v for k, v in columns(buyer).items() if k != "source_record_id"}


def detail(db: Session, buyer: Buyer) -> dict:
    latest = db.scalar(select(Assessment).where(Assessment.buyer_id == buyer.id)
                       .order_by(Assessment.created_at.desc()).limit(1))
    result = latest.result if latest else {"priority": "D", "quality_score": 0,
        "reasons": ["Not assessed"], "missing_fields": [], "outreach_ready": False, "matches": []}
    newest_product = db.scalar(select(func.max(Product.updated_at)))
    configured = db.get(SystemConfig, "qualification")
    if latest and ((newest_product and newest_product > latest.created_at)
                   or (configured and configured.updated_at > latest.created_at)):
        result = {**result, "reasons": [*result["reasons"],
            "Assessment snapshot is stale: catalogue or rules changed. Run Reassess."],
            "assessment_stale": True}
    ai = db.scalar(select(AIInterpretation).where(
        AIInterpretation.buyer_id == buyer.id, AIInterpretation.status == "succeeded"
    ).order_by(AIInterpretation.created_at.desc()).limit(1))
    return {**buyer_dict(buyer), "contacts": [columns(c) for c in db.scalars(
        select(Contact).where(Contact.buyer_id == buyer.id))],
        "evidence": [columns(e) for e in db.scalars(select(Evidence).where(Evidence.buyer_id == buyer.id))],
        "assessment": result, "matches": result["matches"],
        "ai_summary": columns(ai) if ai else None}


def promote(db: Session, payload: BuyerInput, raw: RawRecord) -> Buyer:
    existing = db.scalar(select(Buyer).where(Buyer.source_record_id == raw.id))
    if existing:
        return existing
    data = payload.model_dump(exclude={"source_url", "source_excerpt"})
    domain = urlsplit(payload.website).hostname if payload.website else None
    buyer = Buyer(**data, domain=domain.lower().removeprefix("www.") if domain else None,
                  source_record_id=raw.id)
    db.add(buyer)
    db.flush()
    db.add(Evidence(buyer_id=buyer.id, raw_record_id=raw.id, field="source_observation",
                    value=payload.description or payload.name, source_url=payload.source_url,
                    excerpt=payload.source_excerpt))
    db.add(Evidence(buyer_id=buyer.id, raw_record_id=raw.id, field="country",
                    value=payload.country, source_url=payload.source_url,
                    excerpt="Target country supplied by intake/discovery configuration; actual company location is not independently verified."))
    if payload.address:
        db.add(Evidence(buyer_id=buyer.id, raw_record_id=raw.id, field="address",
                        value=payload.address, source_url=payload.source_url,
                        excerpt="Published company postal/street address."))
    raw.status = "promoted"
    db.flush()
    assess(db, buyer)
    return buyer


def refresh(db: Session, buyer: Buyer, raw: RawRecord, extracted: Extracted) -> int:
    """Update an existing buyer from a fresh fetch instead of creating a duplicate.

    Returns the number of newly recorded contacts. The original discovery evidence
    is kept; a new evidence row is appended so the update is auditable, not silent.
    """
    raw.status = "promoted"
    if extracted.description:
        buyer.description = extracted.description
    if extracted.address:
        buyer.address = extracted.address
        db.add(Evidence(buyer_id=buyer.id, raw_record_id=raw.id, field="address",
                        value=extracted.address, source_url=raw.source_url,
                        excerpt="Refreshed company postal/street address."))
    buyer.updated_at = now()
    db.add(Evidence(buyer_id=buyer.id, raw_record_id=raw.id, field="refreshed_observation",
                    value=extracted.description or extracted.name, source_url=raw.source_url,
                    excerpt=extracted.text))
    new_contacts = merge_contacts(db, buyer, raw, extracted)
    db.flush()
    assess(db, buyer)
    return new_contacts


def merge_contacts(db: Session, buyer: Buyer, raw: RawRecord, extracted: Extracted) -> int:
    """Record published contacts (email, phone, social, address) without duplicates.

    Existing contacts are only filled in, never overwritten. Every new channel gets an
    evidence row pointing at the page it was published on. Returns new contact count.
    """
    new_contacts = 0
    contacts_to_process = getattr(extracted, "contacts", [])
    if contacts_to_process:
        for c in contacts_to_process:
            email_val = c.email or None
            phone_val = c.phone or ""
            social_val = c.social_url or ""
            address_val = c.address or ""
            existing = None
            if email_val:
                existing = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.email == email_val))
            elif phone_val:
                existing = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.phone == phone_val))
            elif social_val:
                existing = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.social_url == social_val))
            elif address_val:
                existing = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.address == address_val))

            if existing:
                if not existing.phone and phone_val:
                    existing.phone = phone_val
                if not existing.name and c.name:
                    existing.name = c.name
                if not existing.role and c.role:
                    existing.role = c.role
                if not existing.social_url and social_val:
                    existing.social_url = social_val
                if not existing.social_platform and c.social_platform:
                    existing.social_platform = c.social_platform
                if not existing.address and address_val:
                    existing.address = address_val
            else:
                db.add(Contact(
                    buyer_id=buyer.id,
                    name=c.name or "",
                    email=email_val,
                    phone=phone_val,
                    role=c.role or "",
                    social_url=social_val,
                    social_platform=c.social_platform or "",
                    address=address_val,
                    source_url=raw.source_url,
                ))
                new_contacts += 1
                if phone_val:
                    db.add(Evidence(
                        buyer_id=buyer.id,
                        raw_record_id=raw.id,
                        field="contact_phone",
                        value=phone_val,
                        source_url=raw.source_url,
                        excerpt=f"Published phone for {c.name or buyer.name}" if c.name else "Published company telephone."
                    ))
                if email_val:
                    db.add(Evidence(
                        buyer_id=buyer.id,
                        raw_record_id=raw.id,
                        field="contact_email",
                        value=email_val,
                        source_url=raw.source_url,
                        excerpt="Published company email address."
                    ))
                if social_val:
                    db.add(Evidence(
                        buyer_id=buyer.id,
                        raw_record_id=raw.id,
                        field="contact_social",
                        value=social_val,
                        source_url=raw.source_url,
                        excerpt=f"Published {c.social_platform.title()} profile link." if c.social_platform else "Published social media link."
                    ))
                if address_val:
                    db.add(Evidence(
                        buyer_id=buyer.id,
                        raw_record_id=raw.id,
                        field="contact_address",
                        value=address_val,
                        source_url=raw.source_url,
                        excerpt="Published office address."
                    ))
    else:
        for email in extracted.emails:
            if not db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.email == email)):
                db.add(Contact(buyer_id=buyer.id, email=email, source_url=raw.source_url))
                new_contacts += 1
    db.flush()
    return new_contacts


def enrich_contacts(db: Session, buyer: Buyer, raw: RawRecord, extracted: Extracted) -> int:
    """Add contacts found on a secondary company page (contact/about) to an existing buyer.

    Unlike refresh(), the description is left alone: a contact page is not a company profile.
    """
    raw.status = "promoted"
    if extracted.address and not buyer.address:
        buyer.address = extracted.address
        db.add(Evidence(buyer_id=buyer.id, raw_record_id=raw.id, field="address",
                        value=extracted.address, source_url=raw.source_url,
                        excerpt="Published company postal/street address (contact page)."))
    new_contacts = merge_contacts(db, buyer, raw, extracted)
    buyer.updated_at = now()
    assess(db, buyer)
    return new_contacts


def manual_intake(db: Session, payload: BuyerInput) -> Buyer:
    body = payload.model_dump_json()
    content_hash = hashlib.sha256(body.encode()).hexdigest()
    raw = db.scalar(select(RawRecord).where(
        RawRecord.content_hash == content_hash, RawRecord.method == "manual"
    ))
    if not raw:
        raw = RawRecord(source_url=payload.source_url, content_hash=content_hash, body=body,
                        method="manual", parser_version="manual-v1", status="validated",
                        parsed=payload.model_dump())
        db.add(raw)
        db.flush()
    return promote(db, payload, raw)