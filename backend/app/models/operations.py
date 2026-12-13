from sqlalchemy import JSON, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, now, uid


class RawRecord(Base):
    __tablename__ = "raw_source_records"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    source_url: Mapped[str] = mapped_column(String)
    content_hash: Mapped[str] = mapped_column(String, index=True)
    body: Mapped[str] = mapped_column(String)
    method: Mapped[str] = mapped_column(String)
    parser_version: Mapped[str] = mapped_column(String, default="html-v1")
    status: Mapped[str] = mapped_column(String, default="raw")
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)
    collected_at: Mapped[str] = mapped_column(String, default=now)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (CheckConstraint("status IN ('queued','running','succeeded','failed')", name="ck_jobs_status"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String, default="collect_website")
    status: Mapped[str] = mapped_column(String, default="queued", index=True)
    url: Mapped[str | None] = mapped_column(String, nullable=True)
    country: Mapped[str] = mapped_column(String)
    discovery_run_id: Mapped[str | None] = mapped_column(ForeignKey("discovery_runs.id"), index=True)
    candidate_id: Mapped[str | None] = mapped_column(ForeignKey("discovery_candidates.id"), unique=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    raw_record_id: Mapped[str | None] = mapped_column(ForeignKey("raw_source_records.id"))
    attempts: Mapped[int] = mapped_column(default=0)
    records_processed: Mapped[int] = mapped_column(default=0)
    records_successful: Mapped[int] = mapped_column(default=0)
    records_failed: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String)
    buyer_id: Mapped[str | None] = mapped_column(ForeignKey("buyers.id"))
    created_at: Mapped[str] = mapped_column(String, default=now)
    started_at: Mapped[str | None] = mapped_column(String)
    finished_at: Mapped[str | None] = mapped_column(String)
    available_at: Mapped[str] = mapped_column(String, default=now, index=True)
    lease_until: Mapped[str | None] = mapped_column(String)
    lease_token: Mapped[str | None] = mapped_column(String)


class SystemConfig(Base):
    __tablename__ = "system_configuration"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[str] = mapped_column(String, default=now)