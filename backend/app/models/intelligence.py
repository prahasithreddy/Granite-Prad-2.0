from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, now, uid


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("status IN ('draft','active','archived')"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String, default="")
    variety: Mapped[str] = mapped_column(String, default="")
    finish: Mapped[str] = mapped_column(String, default="")
    target_countries: Mapped[list] = mapped_column(JSON, default=list)
    search_keywords: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String, default="draft")
    created_at: Mapped[str] = mapped_column(String, default=now)
    updated_at: Mapped[str] = mapped_column(String, default=now)


class Buyer(Base):
    __tablename__ = "buyers"
    __table_args__ = (
        CheckConstraint("length(country) = 2"),
        CheckConstraint("priority IN ('A','B','C','D')"),
        CheckConstraint("quality_score >= 0 AND quality_score <= 100"),
    )
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    source_record_id: Mapped[str | None] = mapped_column(
        ForeignKey("raw_source_records.id"), unique=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String, index=True)
    country: Mapped[str] = mapped_column(String, index=True)
    website: Mapped[str | None] = mapped_column(String, nullable=True)
    domain: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    description: Mapped[str] = mapped_column(String, default="")
    buyer_category: Mapped[str] = mapped_column(String, default="Unknown")
    activity_status: Mapped[str] = mapped_column(String, default="Unknown")
    priority: Mapped[str] = mapped_column(String, default="D", index=True)
    quality_score: Mapped[int] = mapped_column(default=0)
    verification_state: Mapped[str] = mapped_column(String, default="NOT_VERIFIED")
    address: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[str] = mapped_column(String, default=now)
    updated_at: Mapped[str] = mapped_column(String, default=now)


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (CheckConstraint("kind IN ('FACT','AI_INTERPRETATION')"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id"), index=True)
    raw_record_id: Mapped[str | None] = mapped_column(ForeignKey("raw_source_records.id"))
    kind: Mapped[str] = mapped_column(String, default="FACT")
    field: Mapped[str] = mapped_column(String)
    value: Mapped[str] = mapped_column(String)
    source_url: Mapped[str] = mapped_column(String)
    excerpt: Mapped[str] = mapped_column(String)
    collected_at: Mapped[str] = mapped_column(String, default=now)


class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("buyer_id", "email"),
        CheckConstraint("email_status IN ('Verified','Invalid','Risky','Catch-all','Unknown')"),
        CheckConstraint("phone_status IN ('Verified','Unverified','Invalid','Unknown')"),
    )
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id"), index=True)
    name: Mapped[str] = mapped_column(String, default="")
    email: Mapped[str | None] = mapped_column(String, nullable=True, default=None)
    phone: Mapped[str] = mapped_column(String, default="")
    role: Mapped[str] = mapped_column(String, default="")
    social_url: Mapped[str] = mapped_column(String, default="")
    social_platform: Mapped[str] = mapped_column(String, default="")
    address: Mapped[str] = mapped_column(String, default="")
    email_status: Mapped[str] = mapped_column(String, default="Unknown")
    phone_status: Mapped[str] = mapped_column(String, default="Unknown")
    source_url: Mapped[str] = mapped_column(String)
    created_at: Mapped[str] = mapped_column(String, default=now)


class Assessment(Base):
    __tablename__ = "assessments"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id"), index=True)
    rule_version: Mapped[str] = mapped_column(String)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(String, default=now, index=True)


class AIInterpretation(Base):
    __tablename__ = "ai_interpretations"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id"), index=True)
    text: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String, default="AI_INTERPRETATION")
    status: Mapped[str] = mapped_column(String, default="pending")
    created_at: Mapped[str] = mapped_column(String, default=now, index=True)