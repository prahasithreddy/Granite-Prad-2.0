"""Product-led discovery runs, source candidates and search/collection lineage."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("discovery_runs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("product_id", sa.String(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("actor_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("product_name", sa.String(), nullable=False),
        sa.Column("countries", sa.JSON(), nullable=False),
        sa.Column("keywords", sa.JSON(), nullable=False),
        sa.Column("queries", sa.JSON(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("max_candidates_per_country", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False))
    op.create_index("ix_discovery_runs_created_at", "discovery_runs", ["created_at"])
    op.create_table("discovery_candidates",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("run_id", sa.String(), sa.ForeignKey("discovery_runs.id"), nullable=False),
        sa.Column("country", sa.String(), nullable=False),
        sa.Column("domain", sa.String(), nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("snippet", sa.String(), nullable=False),
        sa.Column("search_query", sa.String(), nullable=False),
        sa.Column("search_url", sa.String(), nullable=False),
        sa.Column("raw_record_id", sa.String(), sa.ForeignKey("raw_source_records.id"), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("buyer_id", sa.String(), sa.ForeignKey("buyers.id")),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.UniqueConstraint("run_id", "country", "domain"),
        sa.CheckConstraint("status IN ('queued','collected','rejected','failed','duplicate')"))
    op.create_index("ix_discovery_candidates_run_id", "discovery_candidates", ["run_id"])
    with op.batch_alter_table("jobs", table_args=(
        sa.CheckConstraint("status IN ('queued','running','succeeded','failed')", name="ck_jobs_status"),
    )) as batch:
        batch.alter_column("url", existing_type=sa.String(), nullable=True)
        batch.add_column(sa.Column("discovery_run_id", sa.String(), nullable=True))
        batch.add_column(sa.Column("candidate_id", sa.String(), nullable=True))
        batch.add_column(sa.Column("payload", sa.JSON(), nullable=False, server_default="{}"))
        batch.create_foreign_key("fk_jobs_discovery_run", "discovery_runs", ["discovery_run_id"], ["id"])
        batch.create_foreign_key("fk_jobs_candidate", "discovery_candidates", ["candidate_id"], ["id"])
        batch.create_unique_constraint("uq_jobs_candidate", ["candidate_id"])
        batch.create_index("ix_jobs_discovery_run_id", ["discovery_run_id"])


def downgrade():
    raise RuntimeError("This migration preserves discovery lineage. Restore a pre-upgrade backup to roll back.")