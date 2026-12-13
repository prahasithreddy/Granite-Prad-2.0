from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, now, uid


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    product_name: Mapped[str] = mapped_column(String)
    countries: Mapped[list] = mapped_column(JSON)
    keywords: Mapped[list] = mapped_column(JSON)
    # Buyer/industry segments searched in this run (e.g. "importer distributor").
    industries: Mapped[list] = mapped_column(JSON, default=list)
    queries: Mapped[list] = mapped_column(JSON)
    provider: Mapped[str] = mapped_column(String)
    max_candidates_per_country: Mapped[int] = mapped_column()
    created_at: Mapped[str] = mapped_column(String, default=now, index=True)


class DiscoveryCandidate(Base):
    __tablename__ = "discovery_candidates"
    __table_args__ = (
        UniqueConstraint("run_id", "country", "domain"),
        CheckConstraint("status IN ('queued','collected','rejected','failed','duplicate')"),
    )
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    run_id: Mapped[str] = mapped_column(ForeignKey("discovery_runs.id"), index=True)
    country: Mapped[str] = mapped_column(String)
    domain: Mapped[str] = mapped_column(String)
    url: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    snippet: Mapped[str] = mapped_column(String)
    search_query: Mapped[str] = mapped_column(String)
    industry: Mapped[str] = mapped_column(String, default="")
    search_url: Mapped[str] = mapped_column(String)
    raw_record_id: Mapped[str] = mapped_column(ForeignKey("raw_source_records.id"))
    status: Mapped[str] = mapped_column(String, default="queued")
    reason: Mapped[str] = mapped_column(String, default="Awaiting source collection and relevance checks.")
    buyer_id: Mapped[str | None] = mapped_column(ForeignKey("buyers.id"))
    created_at: Mapped[str] = mapped_column(String, default=now)