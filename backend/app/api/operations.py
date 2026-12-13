from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.api.dependencies import DB, Admin, CurrentUser
from app.api.jobs import job_dict
from app.api.schemas import RuleInput
from app.core.database import now
from app.core.security import future
from app.models import (
    Audit,
    Buyer,
    Contact,
    DiscoveryCandidate,
    DiscoveryRun,
    Job,
    Product,
    SystemConfig,
)
from app.services.audit import audit
from app.services.buyers import buyer_dict, columns
from app.services.email import smtp_configured

router = APIRouter(tags=["operations"])


@router.get("/dashboard")
def dashboard(db: DB, user: CurrentUser):
    def count(model, *criteria):
        return db.scalar(select(func.count()).select_from(model).where(*criteria)) or 0

    products_breakdown = []
    products = list(db.scalars(select(Product).where(Product.status == "active").order_by(Product.name)))
    for p in products:
        b_ids = set(db.scalars(
            select(DiscoveryCandidate.buyer_id)
            .join(DiscoveryRun, DiscoveryCandidate.run_id == DiscoveryRun.id)
            .where(DiscoveryRun.product_id == p.id, DiscoveryCandidate.buyer_id.is_not(None))
        ))
        c_count = 0
        by_country: dict[str, int] = {}
        if b_ids:
            c_count = db.scalar(select(func.count(Contact.id)).where(Contact.buyer_id.in_(b_ids))) or 0
            by_country = dict(db.execute(select(Buyer.country, func.count(Buyer.id))
                                         .where(Buyer.id.in_(b_ids)).group_by(Buyer.country)).all())
        top_countries = [{"country": code, "count": n} for code, n in
                         sorted(by_country.items(), key=lambda item: -item[1])[:3]]
        products_breakdown.append({
            "product_id": p.id,
            "product_name": p.name,
            "category": p.category,
            "variety": p.variety,
            "buyers_count": len(b_ids),
            "contacts_count": c_count,
            "in_buyers": by_country.get("IN", 0),
            "gb_buyers": by_country.get("GB", 0),
            "top_countries": top_countries,
        })
    products_breakdown.sort(key=lambda x: (x["buyers_count"], x["contacts_count"]), reverse=True)

    country_counts = dict(
        db.execute(
            select(Buyer.country, func.count(Buyer.id)).group_by(Buyer.country)
        ).all()
    )
    country_counts.setdefault("IN", 0)
    country_counts.setdefault("GB", 0)

    return {"buyers": count(Buyer), "products": count(Product), "contacts": count(Contact),
            "verified_contacts": count(Contact, Contact.email_status == "Verified"),
            "pending_jobs": count(Job, Job.status.in_(["queued", "running"])),
            "failed_jobs": count(Job, Job.status == "failed"),
            "qualified_buyers": count(Buyer, Buyer.priority.in_(["A", "B"])),
            "countries": country_counts,
            "priorities": {p: count(Buyer, Buyer.priority == p) for p in ["A", "B", "C", "D"]},
            "products_breakdown": products_breakdown,
            "recent_buyers": [buyer_dict(b) for b in db.scalars(select(Buyer).order_by(Buyer.created_at.desc()).limit(5))],
            "recent_jobs": [job_dict(j) for j in db.scalars(select(Job).order_by(Job.created_at.desc()).limit(5))]}


@router.get("/settings")
def settings(request: Request, db: DB, user: CurrentUser):
    config = request.app.state.settings
    heartbeat = db.get(SystemConfig, "worker_heartbeat")
    active_model = config.groq_model or config.active_model or None
    return {
        "groq_enabled": config.groq_enabled,
        "groq_model": active_model,
        "llm_provider": config.active_llm_provider,
        "embedding_model": config.active_embedding_model,
        "embedding_provider": config.active_embedding_provider,
        "database": "sqlite",
        "outreach_enabled": smtp_configured(config),
        "version": "0.1.0",
        "worker_heartbeat": heartbeat.updated_at if heartbeat else None,
        "worker_status": "running" if heartbeat and heartbeat.updated_at > future(seconds=-120) else "offline",
    }



@router.get("/settings/rules")
def rules(db: DB, user: CurrentUser):
    configured = db.get(SystemConfig, "qualification")
    return {"rules": configured.value if configured else RuleInput().model_dump(),
            "version": configured.updated_at if configured else "baseline-v1"}


@router.put("/settings/rules")
def update_rules(payload: RuleInput, db: DB, user: Admin):
    configured = db.get(SystemConfig, "qualification")
    if not configured:
        configured = SystemConfig(key="qualification", value=payload.model_dump())
        db.add(configured)
    configured.value, configured.updated_at = payload.model_dump(), now()
    audit(db, user.id, "rules.updated", "system_configuration", "qualification")
    db.commit()
    return {"rules": configured.value, "version": configured.updated_at}


@router.get("/audit")
def list_audit(db: DB, user: Admin):
    return [columns(a) for a in db.scalars(select(Audit).order_by(Audit.created_at.desc()).limit(100))]