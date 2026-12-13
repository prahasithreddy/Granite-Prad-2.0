import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from app.api.dependencies import DB, CurrentUser, Editor
from app.api.schemas import BulkEmailInput, SendEmailInput
from app.core.database import uid
from app.models import DiscoveryCandidate, DiscoveryRun, Product
from app.models.email import EmailLog
from app.models.intelligence import Buyer, Contact, Evidence
from app.services.audit import audit
from app.services.email import (
    OutgoingEmail,
    generate_buyer_contact_email,
    generate_product_email,
    generate_test_email,
    placeholder_values,
    product_email_template,
    render_placeholders,
    send_batch,
    send_smtp_email,
    smtp_configured,
)

logger = logging.getLogger("granite.api.emails")

router = APIRouter(prefix="/emails", tags=["emails"])


def _email_log_dict(log: EmailLog) -> dict:
    return {
        "id": log.id,
        "buyer_id": log.buyer_id,
        "contact_id": log.contact_id,
        "recipient_email": log.recipient_email,
        "recipient_name": log.recipient_name,
        "subject": log.subject,
        "body": log.body,
        "sender_email": log.sender_email,
        "status": log.status,
        "error_message": log.error_message,
        "actor_id": log.actor_id,
        "created_at": log.created_at,
    }


@router.get("/config")
def get_email_config(request: Request, user: CurrentUser):
    settings = request.app.state.settings
    configured = smtp_configured(settings)
    return {
        "smtp_host": settings.smtp_host,
        "smtp_port": settings.smtp_port,
        "smtp_user": settings.smtp_user,
        "smtp_from_email": settings.smtp_from_email or settings.smtp_user,
        "smtp_from_name": settings.smtp_from_name,
        "smtp_use_tls": settings.smtp_use_tls,
        "configured": configured,
    }


def buyer_product(db, buyer: Buyer) -> Product | None:
    """The catalogue product this company was most recently discovered for, if any."""
    product_id = db.scalar(
        select(DiscoveryRun.product_id)
        .join(DiscoveryCandidate, DiscoveryCandidate.run_id == DiscoveryRun.id)
        .where(DiscoveryCandidate.buyer_id == buyer.id)
        .order_by(DiscoveryRun.created_at.desc()).limit(1)
    )
    return db.get(Product, product_id) if product_id else None


def best_contact(db, buyer: Buyer) -> Contact | None:
    """Preferred email recipient: a named person with a role first, then any published email."""
    contacts = [c for c in db.scalars(select(Contact).where(Contact.buyer_id == buyer.id)
                                      .order_by(Contact.created_at))
                if c.email and c.email_status != "Invalid"]
    contacts.sort(key=lambda c: (c.email_status != "Verified", not c.name, not c.role))
    return contacts[0] if contacts else None


@router.get("/bulk-template")
def get_bulk_template(db: DB, user: CurrentUser, product_id: str = Query(default="", max_length=64)):
    """Template with {{placeholders}} that are filled in separately for every recipient."""
    product = db.get(Product, product_id) if product_id else None
    subject, body = product_email_template(product)
    return {"subject": subject, "body": body, "product_id": product.id if product else None,
            "placeholders": ["company", "contact_name", "greeting_name", "country", "product",
                             "sender_name", "sender_email"]}


@router.get("/template")
def get_email_template(
    request: Request,
    db: DB,
    user: CurrentUser,
    buyer_id: str = Query(default="", max_length=64),
    contact_id: str = Query(default="", max_length=64),
    recipient_email: str = Query(default="", max_length=200),
    product_id: str = Query(default="", max_length=64),
):
    buyer: Buyer | None = None
    contact: Contact | None = None

    if buyer_id:
        buyer = db.get(Buyer, buyer_id)
    if contact_id:
        contact = db.get(Contact, contact_id)
        if contact and not buyer and contact.buyer_id:
            buyer = db.get(Buyer, contact.buyer_id)

    product = db.get(Product, product_id) if product_id else (buyer_product(db, buyer) if buyer else None)
    if buyer and product:
        subject, body = generate_product_email(buyer, contact, product, request.app.state.settings)
        target_email = (contact.email if contact and contact.email else recipient_email) or ""
        target_name = (contact.name if contact and contact.name else buyer.name) or ""
    elif buyer:
        subject, body = generate_buyer_contact_email(buyer, contact)
        target_email = (contact.email if contact and contact.email else recipient_email) or ""
        target_name = (contact.name if contact and contact.name else buyer.name) or ""
    else:
        subject, body = generate_test_email(recipient_email)
        target_email = recipient_email
        target_name = ""

    return {
        "subject": subject,
        "body": body,
        "recipient_email": target_email,
        "recipient_name": target_name,
        "buyer_id": buyer.id if buyer else None,
        "buyer_name": buyer.name if buyer else None,
        "contact_id": contact.id if contact else None,
        "product_id": product.id if product else None,
        "product_name": product.name if product else None,
    }


@router.get("/logs")
def list_email_logs(
    db: DB,
    user: CurrentUser,
    buyer_id: str = Query(default="", max_length=64),
    contact_id: str = Query(default="", max_length=64),
    recipient_email: str = Query(default="", max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
):
    query = select(EmailLog)
    if buyer_id:
        query = query.where(EmailLog.buyer_id == buyer_id)
    if contact_id:
        query = query.where(EmailLog.contact_id == contact_id)
    if recipient_email:
        query = query.where(EmailLog.recipient_email == recipient_email)

    logs = list(db.scalars(query.order_by(EmailLog.created_at.desc()).limit(limit)))
    return [_email_log_dict(log) for log in logs]


@router.post("/send")
def send_email_endpoint(
    payload: SendEmailInput,
    request: Request,
    db: DB,
    user: Editor,
):
    settings = request.app.state.settings

    # Attempt to send via Office 365 SMTP
    success, detail_message = send_smtp_email(
        to_email=payload.recipient_email,
        subject=payload.subject,
        body=payload.body,
        settings=settings,
        to_name=payload.recipient_name,
    )

    status_str = "sent" if success else "failed"

    # Persist in EmailLog
    email_log = EmailLog(
        id=uid(),
        buyer_id=payload.buyer_id,
        contact_id=payload.contact_id,
        recipient_email=payload.recipient_email,
        recipient_name=payload.recipient_name,
        subject=payload.subject,
        body=payload.body,
        sender_email=settings.smtp_from_email or settings.smtp_user,
        status=status_str,
        error_message=None if success else detail_message,
        actor_id=user.id,
    )
    db.add(email_log)
    db.flush()

    # If linked to a buyer, record evidence of outreach
    if payload.buyer_id:
        buyer = db.get(Buyer, payload.buyer_id)
        if buyer:
            evidence_status = "SENT" if success else "DELIVERY_FAILED"
            db.add(
                Evidence(
                    buyer_id=buyer.id,
                    kind="FACT",
                    field="outreach_email",
                    value=f"To: {payload.recipient_email} | Subject: {payload.subject}",
                    source_url=f"mailto:{payload.recipient_email}",
                    excerpt=f"Outreach attempt [{evidence_status}] via {settings.smtp_user}. Details: {detail_message}",
                )
            )

    audit(db, user.id, f"email.{status_str}", "email_log", email_log.id)
    db.commit()

    return {
        "success": success,
        "message": detail_message,
        "log": _email_log_dict(email_log),
    }


@router.post("/bulk")
def send_bulk(payload: BulkEmailInput, request: Request, db: DB, user: Editor):
    """Send one personalised email to the best published address of each selected buyer.

    Buyers without an email address, and recipients already emailed successfully within
    `skip_recent_days`, are skipped and reported, never silently dropped.
    """
    settings = request.app.state.settings
    product = db.get(Product, payload.product_id) if payload.product_id else None
    if payload.product_id and not product:
        raise HTTPException(404, "Product not found.")
    cutoff = (datetime.now(UTC) - timedelta(days=payload.skip_recent_days)).isoformat()

    results: list[dict] = []
    planned: list[tuple[int, Buyer, Contact, OutgoingEmail]] = []
    seen_recipients: set[str] = set()
    for buyer_id in payload.buyer_ids:
        buyer = db.get(Buyer, buyer_id)
        if not buyer:
            results.append({"buyer_id": buyer_id, "buyer_name": "", "recipient_email": None,
                            "status": "skipped", "message": "Buyer not found."})
            continue
        contact = best_contact(db, buyer)
        row = {"buyer_id": buyer.id, "buyer_name": buyer.name,
               "recipient_email": contact.email if contact else None}
        if not contact:
            results.append({**row, "status": "skipped", "message": "No email address on file for this company."})
            continue
        recipient = contact.email.lower()
        if recipient in seen_recipients:
            results.append({**row, "status": "skipped", "message": "Same address already in this batch."})
            continue
        if payload.skip_recent_days and db.scalar(select(EmailLog.id).where(
                EmailLog.recipient_email == contact.email, EmailLog.status == "sent",
                EmailLog.created_at >= cutoff).limit(1)):
            results.append({**row, "status": "skipped",
                            "message": f"Already emailed in the last {payload.skip_recent_days} days."})
            continue
        seen_recipients.add(recipient)
        linked = product or buyer_product(db, buyer)
        values = placeholder_values(buyer, contact, linked.name if linked else "", settings)
        item = OutgoingEmail(contact.email, render_placeholders(payload.subject, values).strip(),
                             render_placeholders(payload.body, values).strip(), contact.name or "")
        results.append({**row, "status": "pending", "message": ""})
        planned.append((len(results) - 1, buyer, contact, item))

    outcomes = send_batch([item for *_rest, item in planned], settings) if planned else []
    sender = settings.smtp_from_email or settings.smtp_user
    for (index, buyer, contact, item), (success, message) in zip(planned, outcomes, strict=True):
        status = "sent" if success else "failed"
        log = EmailLog(id=uid(), buyer_id=buyer.id, contact_id=contact.id, recipient_email=item.to_email,
                       recipient_name=item.to_name, subject=item.subject, body=item.body,
                       sender_email=sender, status=status, error_message=None if success else message,
                       actor_id=user.id)
        db.add(log)
        db.add(Evidence(buyer_id=buyer.id, kind="FACT", field="outreach_email",
                        value=f"To: {item.to_email} | Subject: {item.subject}",
                        source_url=f"mailto:{item.to_email}",
                        excerpt=f"Bulk outreach [{'SENT' if success else 'DELIVERY_FAILED'}] via {sender}. Details: {message}"))
        db.flush()
        audit(db, user.id, f"email.{status}", "email_log", log.id)
        results[index].update(status=status, message=message, log_id=log.id)
    db.commit()
    counts = {key: sum(r["status"] == key for r in results) for key in ("sent", "failed", "skipped")}
    return {**counts, "results": results}
