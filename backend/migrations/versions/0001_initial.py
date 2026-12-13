"""Frozen initial schema; no imports from mutable application model definitions."""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def string(name, *, nullable=False, primary=False, foreign=None, unique=False):
    args = [sa.ForeignKey(foreign)] if foreign else []
    return sa.Column(name, sa.String(), *args, nullable=nullable, primary_key=primary, unique=unique)


def upgrade():
    op.create_table("users", string("id", primary=True), string("email", unique=True),
        string("password_hash"), string("role"), sa.Column("active", sa.Boolean(), nullable=False),
        string("created_at"), sa.CheckConstraint("role IN ('admin','analyst','sales','viewer')"))
    op.create_table("sessions", string("token_hash", primary=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        string("csrf_token"), string("expires_at"))
    op.create_table("login_attempts", string("key", primary=True),
        sa.Column("attempts", sa.Integer(), nullable=False), string("window_start"))
    op.create_table("audit_logs", string("id", primary=True),
        string("actor_id", foreign="users.id", nullable=True), string("action"),
        string("entity_type"), string("entity_id"), string("created_at"))
    op.create_table("products", string("id", primary=True), string("name"), string("category"),
        string("description"), string("variety"), string("finish"),
        sa.Column("target_countries", sa.JSON(), nullable=False),
        sa.Column("search_keywords", sa.JSON(), nullable=False), string("status"),
        string("created_at"), string("updated_at"),
        sa.CheckConstraint("status IN ('draft','active','archived')"))
    op.create_table("raw_source_records", string("id", primary=True), string("source_url"),
        string("content_hash"), string("body"), string("method"), string("parser_version"),
        string("status"), sa.Column("parsed", sa.JSON(), nullable=False), string("collected_at"))
    op.create_table("buyers", string("id", primary=True),
        string("source_record_id", foreign="raw_source_records.id", unique=True, nullable=True),
        string("name"), string("country"), string("website", nullable=True),
        string("domain", nullable=True), string("description"), string("buyer_category"),
        string("activity_status"), string("priority"), sa.Column("quality_score", sa.Integer(), nullable=False),
        string("verification_state"), string("created_at"), string("updated_at"),
        sa.CheckConstraint("country IN ('IN','GB')"), sa.CheckConstraint("priority IN ('A','B','C','D')"),
        sa.CheckConstraint("quality_score >= 0 AND quality_score <= 100"))
    op.create_table("evidence", string("id", primary=True), string("buyer_id", foreign="buyers.id"),
        string("raw_record_id", foreign="raw_source_records.id", nullable=True), string("kind"),
        string("field"), string("value"), string("source_url"), string("excerpt"), string("collected_at"),
        sa.CheckConstraint("kind IN ('FACT','AI_INTERPRETATION')"))
    op.create_table("contacts", string("id", primary=True), string("buyer_id", foreign="buyers.id"),
        string("name"), string("email"), string("role"), string("email_status"), string("source_url"),
        string("created_at"), sa.UniqueConstraint("buyer_id", "email"),
        sa.CheckConstraint("email_status IN ('Verified','Invalid','Risky','Catch-all','Unknown')"))
    op.create_table("assessments", string("id", primary=True), string("buyer_id", foreign="buyers.id"),
        string("rule_version"), sa.Column("result", sa.JSON(), nullable=False), string("created_at"))
    op.create_table("ai_interpretations", string("id", primary=True), string("buyer_id", foreign="buyers.id"),
        string("text"), string("model"), string("kind"), string("status"), string("created_at"))
    op.create_table("jobs", string("id", primary=True), string("kind"), string("status"),
        string("url"), string("country"), string("actor_id", foreign="users.id"),
        string("raw_record_id", foreign="raw_source_records.id", nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("records_processed", sa.Integer(), nullable=False),
        sa.Column("records_successful", sa.Integer(), nullable=False),
        sa.Column("records_failed", sa.Integer(), nullable=False), string("error", nullable=True),
        string("buyer_id", foreign="buyers.id", nullable=True), string("created_at"),
        string("started_at", nullable=True), string("finished_at", nullable=True), string("available_at"),
        string("lease_until", nullable=True), string("lease_token", nullable=True),
        sa.CheckConstraint("status IN ('queued','running','succeeded','failed')"))
    op.create_table("system_configuration", string("key", primary=True),
        sa.Column("value", sa.JSON(), nullable=False), string("updated_at"))
    indexes = {
        "sessions": ["user_id", "expires_at"], "audit_logs": ["created_at"],
        "raw_source_records": ["content_hash"], "buyers": ["name", "country", "domain", "priority"],
        "evidence": ["buyer_id"], "contacts": ["buyer_id"],
        "assessments": ["buyer_id", "created_at"], "ai_interpretations": ["buyer_id", "created_at"],
        "jobs": ["status", "available_at"],
    }
    for table, names in indexes.items():
        for name in names:
            op.create_index(f"ix_{table}_{name}", table, [name])


def downgrade():
    for table in ["system_configuration", "jobs", "ai_interpretations", "assessments", "contacts",
                  "evidence", "buyers", "raw_source_records", "products", "audit_logs",
                  "login_attempts", "sessions", "users"]:
        op.drop_table(table)