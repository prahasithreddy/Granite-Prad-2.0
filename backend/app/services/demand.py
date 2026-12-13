"""Market demand identification for a product across geographies and industries.

Demand is derived only from evidence this platform has collected: public search results
for the product in each market/industry, how many of the resulting company pages really
mention the product, how many carry buying/import signals, and how many could be
contacted. It is a comparative *signal* for prioritising markets, not a market-size or
sales forecast, and the report says so.
"""
import re
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.countries import get_country_name
from app.core.database import now
from app.models import Contact, DiscoveryCandidate, DiscoveryRun, Job, Product, RawRecord

# Words in a search title/snippet that indicate a company buys, imports or resells.
DEMAND_SIGNALS = (
    "import", "importer", "importers", "buyer", "buyers", "buy", "purchase", "purchasing",
    "procurement", "sourcing", "wholesale", "wholesaler", "distributor", "distributors",
    "dealer", "dealers", "stockist", "supplier", "suppliers", "trader", "trading",
    "tender", "rfq", "quotation", "requirement", "looking for", "wanted", "project",
    "projects", "contractor", "contractors",
)
SIGNAL_RE = re.compile(r"(?<!\w)(" + "|".join(re.escape(s) for s in DEMAND_SIGNALS) + r")(?!\w)", re.I)

GENERAL_SEGMENT = "general"
METHOD = (
    "Demand score (0-100) per market and industry, from this platform's own search evidence: "
    "35% volume of relevant companies found (pages that mention the product; 10+ is full marks), "
    "30% relevance rate of checked pages, 20% share of search results with buying/import signals, "
    "15% share of relevant companies with a published email or phone. "
    "It ranks where demand evidence is strongest. It is not a market-size or sales forecast, "
    "and small samples are marked low confidence."
)


def level_for(score: int | None, searched: int, failed: int, pending: int = 0) -> str:
    if searched == 0:
        if pending:
            return "Scanning"
        return "Search unavailable" if failed else "Not scanned"
    if score is None:
        return "Not scanned"
    if score >= 60:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


class Bucket:
    def __init__(self):
        self.searches = 0
        self.searches_failed = 0
        self.searches_pending = 0
        self.search_results = 0
        self.candidates = 0
        self.relevant = 0           # pages confirmed to mention the product (incl. known companies)
        self.rejected = 0           # pages checked that did not mention the product
        self.excluded = 0           # directories/marketplaces/social, never counted as companies
        self.signals = 0
        self.buyer_ids: set[str] = set()
        self.with_email: set[str] = set()
        self.with_phone: set[str] = set()

    def score(self) -> int | None:
        checked = self.relevant + self.rejected
        if self.searches == 0 or (checked == 0 and self.candidates == 0):
            return None if self.searches == 0 else 0
        volume = min(1.0, self.relevant / 10)
        relevance = self.relevant / checked if checked else 0.0
        considered = self.candidates - self.excluded
        signal_rate = self.signals / considered if considered > 0 else 0.0
        reachable = len(self.with_email | self.with_phone)
        contactability = reachable / len(self.buyer_ids) if self.buyer_ids else 0.0
        return round(100 * (0.35 * volume + 0.30 * relevance + 0.20 * signal_rate + 0.15 * contactability))

    def as_dict(self) -> dict:
        score = self.score()
        checked = self.relevant + self.rejected
        return {
            "score": score,
            "level": level_for(score, self.searches, self.searches_failed, self.searches_pending),
            "confidence": "low" if checked < 5 else "medium" if checked < 15 else "high",
            "searches": self.searches,
            "searches_failed": self.searches_failed,
            "searches_pending": self.searches_pending,
            "search_results": self.search_results,
            "candidates": self.candidates,
            "pages_checked": checked,
            "relevant_companies": self.relevant,
            "demand_signals": self.signals,
            "buyers": len(self.buyer_ids),
            "buyers_with_email": len(self.with_email),
            "buyers_with_phone": len(self.with_phone),
        }


def _industry_for(run: DiscoveryRun, query: str, recorded: str) -> str:
    if recorded:
        return recorded
    for item in run.queries or []:
        if item.get("query") == query and item.get("industry"):
            return item["industry"]
    return GENERAL_SEGMENT


def product_demand(db: Session, product: Product) -> dict:
    runs = list(db.scalars(select(DiscoveryRun).where(DiscoveryRun.product_id == product.id)))
    run_by_id = {run.id: run for run in runs}
    total, by_country, by_industry = Bucket(), defaultdict(Bucket), defaultdict(Bucket)
    matrix: dict[tuple[str, str], Bucket] = defaultdict(Bucket)

    def buckets(country: str, industry: str):
        return (total, by_country[country], by_industry[industry], matrix[(country, industry)])

    if run_by_id:
        searches = db.scalars(select(Job).where(Job.discovery_run_id.in_(run_by_id),
                                                Job.kind == "search_product"))
        for job in searches:
            run = run_by_id[job.discovery_run_id]
            industry = _industry_for(run, job.payload.get("query", ""), job.payload.get("industry", ""))
            for bucket in buckets(job.country, industry):
                if job.status == "succeeded":
                    bucket.searches += 1
                elif job.status == "failed":
                    bucket.searches_failed += 1
                else:
                    bucket.searches_pending += 1
            if job.status == "succeeded" and job.raw_record_id:
                raw = db.get(RawRecord, job.raw_record_id)
                count = int((raw.parsed or {}).get("result_count", 0)) if raw else 0
                for bucket in buckets(job.country, industry):
                    bucket.search_results += count

    candidates = list(db.scalars(select(DiscoveryCandidate).where(
        DiscoveryCandidate.run_id.in_(run_by_id)))) if run_by_id else []
    buyer_ids = {c.buyer_id for c in candidates if c.buyer_id}
    contacts = list(db.scalars(select(Contact).where(Contact.buyer_id.in_(buyer_ids)))) if buyer_ids else []
    emails = {c.buyer_id for c in contacts if c.email and c.email_status != "Invalid"}
    phones = {c.buyer_id for c in contacts if c.phone}

    keywords = [k.casefold() for k in (product.search_keywords or [])] + [product.name.casefold()]
    signal_examples: list[dict] = []
    for candidate in candidates:
        industry = _industry_for(run_by_id[candidate.run_id], candidate.search_query, candidate.industry)
        text = f"{candidate.title} {candidate.snippet}"
        # Directories/marketplaces/social sites are excluded before collection.
        excluded = candidate.status == "rejected" and "Directory" in candidate.reason
        signal = None
        if not excluded:
            match = SIGNAL_RE.search(text)
            if match and any(k in text.casefold() for k in keywords):
                signal = match.group(1).lower()
        for bucket in buckets(candidate.country, industry):
            bucket.candidates += 1
            if excluded:
                bucket.excluded += 1
            elif candidate.status in {"collected", "duplicate"}:
                bucket.relevant += 1
            elif candidate.status == "rejected":
                bucket.rejected += 1
            if signal:
                bucket.signals += 1
            if candidate.buyer_id and candidate.status in {"collected", "duplicate"}:
                bucket.buyer_ids.add(candidate.buyer_id)
                if candidate.buyer_id in emails:
                    bucket.with_email.add(candidate.buyer_id)
                if candidate.buyer_id in phones:
                    bucket.with_phone.add(candidate.buyer_id)
        if signal and len(signal_examples) < 8:
            signal_examples.append({"country": candidate.country, "industry": industry, "signal": signal,
                                    "title": candidate.title, "snippet": candidate.snippet[:300],
                                    "url": candidate.url, "buyer_id": candidate.buyer_id})

    def ranked(items: dict, key_name: str, label) -> list[dict]:
        rows = [{key_name: key, "label": label(key), **bucket.as_dict()} for key, bucket in items.items()]
        return sorted(rows, key=lambda r: (r["score"] is None, -(r["score"] or 0), -r["relevant_companies"]))

    countries = ranked(by_country, "country", get_country_name)
    industries = ranked(by_industry, "industry", lambda i: i.title())
    cells = sorted(({"country": c, "industry": i, **b.as_dict()} for (c, i), b in matrix.items()),
                   key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    summary = total.as_dict()
    scored_countries = [row for row in countries if row["score"] is not None]
    scored_industries = [row for row in industries if row["score"] is not None]
    return {
        "product_id": product.id, "product_name": product.name, "category": product.category,
        "generated_at": now(), "method": METHOD, "runs": len(runs),
        "summary": summary,
        "top_market": scored_countries[0] if scored_countries else None,
        "top_industry": scored_industries[0] if scored_industries else None,
        "by_country": countries, "by_industry": industries, "matrix": cells,
        "signal_examples": signal_examples,
    }


def demand_overview(db: Session) -> list[dict]:
    """One line per non-archived product: overall demand level and its strongest market."""
    rows = []
    for product in db.scalars(select(Product).where(Product.status != "archived").order_by(Product.name)):
        report = product_demand(db, product)
        rows.append({
            "product_id": product.id, "product_name": product.name, "category": product.category,
            "status": product.status, "runs": report["runs"], **report["summary"],
            "top_market": report["top_market"]["label"] if report["top_market"] else None,
            "top_industry": report["top_industry"]["label"] if report["top_industry"] else None,
        })
    return rows
