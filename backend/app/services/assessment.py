import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import RuleInput
from app.core.database import now
from app.models import Assessment, Buyer, Contact, Evidence, Product, SystemConfig


def assess(db: Session, buyer: Buyer) -> dict:
    configured = db.get(SystemConfig, "qualification")
    rules = RuleInput.model_validate(configured.value if configured else {}).model_dump()
    version = configured.updated_at if configured else "baseline-v1"
    evidence = list(db.scalars(select(Evidence).where(Evidence.buyer_id == buyer.id)))
    contacts = list(db.scalars(select(Contact).where(Contact.buyer_id == buyer.id)))
    fresh_after = (datetime.now(UTC) - timedelta(days=rules["stale_days"])).isoformat()
    source_evidence = [item for item in evidence if item.kind == "FACT"
                       and item.field in ("source_observation", "refreshed_observation")]
    fresh_sources = [item for item in source_evidence if item.collected_at >= fresh_after]
    # Only quoted source text is eligible for keyword matching, not invented descriptions.
    text = " ".join(item.excerpt for item in fresh_sources).casefold()
    matches = []
    for product in db.scalars(select(Product).where(Product.status == "active")):
        if product.target_countries and buyer.country not in product.target_countries:
            continue
        hits = [k for k in product.search_keywords if re.search(
            r"(?<!\w)" + re.escape(k.casefold()) + r"(?!\w)", text
        )]
        if hits:
            matches.append({
                "product_id": product.id, "product_name": product.name,
                "level": "Medium", "confidence": "Low",
                "reasons": [f"Source text contains configured keyword: {word}" for word in hits]
                + ["Product relevance only; selling a product does not prove purchasing intent."],
            })
    fresh = bool(fresh_sources)
    duplicate = bool(buyer.domain and db.scalar(select(func.count()).select_from(Buyer).where(
        Buyer.domain == buyer.domain, Buyer.id != buyer.id
    )))
    reasons = ["No independently verified purchasing activity; activity remains Unknown.",
               "Mailbox deliverability and marketing eligibility have not been verified.",
               "Outreach is disabled in this evidence-first release, regardless of score.",
               "FACT identifies a recorded source assertion, not independently established truth."]
    missing = ["verified purchasing evidence", "verified mailbox", "marketing assessment"]
    if not evidence:
        missing.append("source evidence")
    if not buyer.website:
        missing.append("website")
    if not contacts:
        missing.append("published contact")
    if not matches:
        missing.append("supported active-product match")
    if not fresh:
        missing.append("fresh source evidence")
    if duplicate:
        reasons.append("Shared domain detected: possible duplicate or company group. Review required; no auto-merge.")
        missing.append("duplicate review")
    score = min(100, sum([
        rules["evidence_weight"] if evidence else 0,
        rules["website_weight"] if buyer.website else 0,
        rules["contact_weight"] if contacts else 0,
        rules["match_weight"] if matches else 0,
        rules["freshness_weight"] if fresh else 0,
    ]))
    priority = "C" if evidence and matches and fresh and not duplicate else "D"
    reasons.append("C: relevant candidate requiring verification." if priority == "C"
                   else "D: insufficient current evidence/product fit or unresolved duplicate.")
    reasons.append("Quality score measures completeness, not truth or permission to send.")
    result = {"priority": priority, "quality_score": score, "reasons": reasons,
              "missing_fields": missing, "outreach_ready": False, "matches": matches,
              "rule_version": version, "inputs": {"evidence_ids": [e.id for e in evidence],
              "contact_ids": [c.id for c in contacts], "rules": rules}}
    buyer.priority, buyer.quality_score, buyer.updated_at = priority, score, now()
    db.add(Assessment(buyer_id=buyer.id, rule_version=version, result=result))
    db.flush()
    return result