"""Add address to buyers, and social_url, social_platform, address to contacts."""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("buyers") as batch:
        batch.add_column(sa.Column("address", sa.String(), nullable=False, server_default=""))

    with op.batch_alter_table("contacts", table_args=(
        sa.UniqueConstraint("buyer_id", "email"),
        sa.CheckConstraint("email_status IN ('Verified','Invalid','Risky','Catch-all','Unknown')"),
        sa.CheckConstraint("phone_status IN ('Verified','Unverified','Invalid','Unknown')"),
    )) as batch:
        batch.add_column(sa.Column("social_url", sa.String(), nullable=False, server_default=""))
        batch.add_column(sa.Column("social_platform", sa.String(), nullable=False, server_default=""))
        batch.add_column(sa.Column("address", sa.String(), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("contacts", table_args=(
        sa.UniqueConstraint("buyer_id", "email"),
        sa.CheckConstraint("email_status IN ('Verified','Invalid','Risky','Catch-all','Unknown')"),
        sa.CheckConstraint("phone_status IN ('Verified','Unverified','Invalid','Unknown')"),
    )) as batch:
        batch.drop_column("address")
        batch.drop_column("social_platform")
        batch.drop_column("social_url")

    with op.batch_alter_table("buyers") as batch:
        batch.drop_column("address")
