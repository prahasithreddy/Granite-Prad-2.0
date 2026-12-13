from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DB, CurrentUser, Editor
from app.api.schemas import BuyerInput, ContactInput
from app.models import Buyer, Contact, DiscoveryCandidate, DiscoveryRun, Evidence, Job
from app.providers.groq import summarize
from app.providers.web import CollectionError, validate_url
from app.services.assessment import assess
from app.services.audit import audit
from app.services.buyers import buyer_dict, columns, detail, manual_intake

router = APIRouter(prefix="/buyers", tags=["buyers"])


def find_buyer(db, buyer_id):
    buyer = db.get(Buyer, buyer_id)
    if not buyer:
        raise HTTPException(404, "Buyer not found.")
    return buyer


@router.get("/categories")
def list_categories(db: DB, user: CurrentUser):
    """Distinct industry/buyer categories on record, for filtering."""
    return sorted(c for c in db.scalars(select(Buyer.buyer_category).distinct()) if c)


@router.get("")
def list_buyers(db: DB, user: CurrentUser, q: str = Query(default="", max_length=200),
                country: str = "", priority: str = "", product_id: str = "",
                category: str = Query(default="", max_length=100)):
    query = select(Buyer)
    if q:
        query = query.where(Buyer.name.icontains(q, autoescape=True))
    if category:
        query = query.where(Buyer.buyer_category == category)
    if country:
        query = query.where(Buyer.country == country)
    if priority:
        query = query.where(Buyer.priority == priority)
    if product_id:
        candidate_buyer_ids = select(DiscoveryCandidate.buyer_id).join(
            DiscoveryRun, DiscoveryCandidate.run_id == DiscoveryRun.id
        ).where(DiscoveryRun.product_id == product_id, DiscoveryCandidate.buyer_id.is_not(None))
        query = query.where(Buyer.id.in_(candidate_buyer_ids))

    buyers = list(db.scalars(query.order_by(Buyer.created_at.desc()).limit(200)))
    if not buyers:
        return []

    buyer_ids = [b.id for b in buyers]

    contact_counts_query = (
        select(Contact.buyer_id, func.count(Contact.id))
        .where(Contact.buyer_id.in_(buyer_ids))
        .group_by(Contact.buyer_id)
    )
    contact_counts = dict(db.execute(contact_counts_query).all())

    product_query = (
        select(DiscoveryCandidate.buyer_id, DiscoveryRun.product_name)
        .join(DiscoveryRun, DiscoveryCandidate.run_id == DiscoveryRun.id)
        .where(DiscoveryCandidate.buyer_id.in_(buyer_ids), DiscoveryRun.product_name.is_not(None))
        .distinct()
    )
    buyer_products: dict[str, list[str]] = {}
    for b_id, p_name in db.execute(product_query).all():
        if b_id not in buyer_products:
            buyer_products[b_id] = []
        if p_name and p_name not in buyer_products[b_id]:
            buyer_products[b_id].append(p_name)

    # First published email and phone per company, so the directory is directly usable.
    primary_email: dict[str, str] = {}
    primary_phone: dict[str, str] = {}
    for contact in db.scalars(select(Contact).where(Contact.buyer_id.in_(buyer_ids))
                              .order_by(Contact.created_at)):
        if contact.email and contact.email_status != "Invalid":
            primary_email.setdefault(contact.buyer_id, contact.email)
        if contact.phone:
            primary_phone.setdefault(contact.buyer_id, contact.phone)

    results = []
    for b in buyers:
        d = buyer_dict(b)
        d["contacts_count"] = contact_counts.get(b.id, 0)
        d["primary_email"] = primary_email.get(b.id)
        d["primary_phone"] = primary_phone.get(b.id)
        d["matched_products"] = buyer_products.get(b.id, [])
        results.append(d)

    return results


@router.post("", status_code=201)
def create_buyer(payload: BuyerInput, db: DB, user: Editor):
    db.commit()
    db.execute(text("BEGIN IMMEDIATE"))
    buyer = manual_intake(db, payload)
    audit(db, user.id, "buyer.intake", "buyer", buyer.id)
    db.commit()
    return detail(db, buyer)


@router.get("/{buyer_id}")
def get_buyer(buyer_id: str, db: DB, user: CurrentUser):
    return detail(db, find_buyer(db, buyer_id))


@router.post("/{buyer_id}/assess")
def reassess(buyer_id: str, db: DB, user: Editor):
    buyer = find_buyer(db, buyer_id)
    assess(db, buyer)
    audit(db, user.id, "buyer.assessed", "buyer", buyer.id)
    db.commit()
    return detail(db, buyer)


@router.post("/{buyer_id}/contacts", status_code=201)
def create_contact(buyer_id: str, payload: ContactInput, db: DB, user: Editor):
    buyer = find_buyer(db, buyer_id)
    data = payload.model_dump()
    if data.get("phone"):
        existing_phone = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.phone == data["phone"]))
        if existing_phone:
            raise HTTPException(409, "This phone number is already recorded for this buyer.")
    if data.get("email"):
        existing_email = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.email == data["email"]))
        if existing_email:
            raise HTTPException(409, "This email is already recorded for this buyer.")
    if data.get("social_url"):
        existing_social = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.social_url == data["social_url"]))
        if existing_social:
            raise HTTPException(409, "This social link is already recorded for this buyer.")
    if data.get("address"):
        existing_addr = db.scalar(select(Contact).where(Contact.buyer_id == buyer.id, Contact.address == data["address"]))
        if existing_addr:
            raise HTTPException(409, "This address is already recorded for this buyer.")
    contact = Contact(buyer_id=buyer.id, **data)
    db.add(contact)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This contact is already recorded for this buyer.") from None
    if contact.email:
        db.add(Evidence(buyer_id=buyer.id, field="contact_email", value=contact.email,
                        source_url=payload.source_url,
                        excerpt="Operator recorded a published address; mailbox not verified."))
    if contact.phone:
        db.add(Evidence(buyer_id=buyer.id, field="contact_phone", value=contact.phone,
                        source_url=payload.source_url,
                        excerpt="Operator recorded a published phone number; line not verified."))
    if contact.social_url:
        db.add(Evidence(buyer_id=buyer.id, field="contact_social", value=contact.social_url,
                        source_url=payload.source_url,
                        excerpt="Operator recorded a published social media link."))
    if contact.address:
        db.add(Evidence(buyer_id=buyer.id, field="contact_address", value=contact.address,
                        source_url=payload.source_url,
                        excerpt="Operator recorded a published office address."))
    audit(db, user.id, "contact.created", "contact", contact.id)
    assess(db, buyer)
    db.commit()
    return columns(contact)


@router.post("/{buyer_id}/ai-summary")
def ai_summary(buyer_id: str, request: Request, db: DB, user: Editor):
    result = summarize(db, find_buyer(db, buyer_id), request.app.state.settings)
    audit(db, user.id, "ai.summary", "buyer", buyer_id)
    db.commit()
    return columns(result)


@router.post("/{buyer_id}/refresh", status_code=202)
def refresh_buyer(buyer_id: str, db: DB, user: Editor):
    """Re-check the company's own website and update this record. Manual, on demand only."""
    from app.api.jobs import job_dict

    buyer = find_buyer(db, buyer_id)
    if not buyer.website:
        raise HTTPException(422, "This company has no website on file, so there is nothing to refresh yet.")
    try:
        url = validate_url(buyer.website)
    except CollectionError as exc:
        raise HTTPException(422, str(exc)) from None
    db.commit()
    db.execute(text("BEGIN IMMEDIATE"))
    existing = db.scalar(select(Job).where(Job.buyer_id == buyer.id, Job.kind == "refresh_website",
                                           Job.status.in_(["queued", "running"])).limit(1))
    if existing:
        db.commit()
        return job_dict(existing)
    job = Job(kind="refresh_website", url=url, country=buyer.country, actor_id=user.id, buyer_id=buyer.id)
    db.add(job)
    db.flush()
    audit(db, user.id, "buyer.refresh_requested", "buyer", buyer.id)
    db.commit()
    return job_dict(job)