"""Add phone and phone_status to contacts, allow nullable email."""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("contacts", table_args=(
        sa.UniqueConstraint("buyer_id", "email"),
        sa.CheckConstraint("email_status IN ('Verified','Invalid','Risky','Catch-all','Unknown')"),
        sa.CheckConstraint("phone_status IN ('Verified','Unverified','Invalid','Unknown')"),
    )) as batch:
        batch.alter_column("email", existing_type=sa.String(), nullable=True)
        batch.add_column(sa.Column("phone", sa.String(), nullable=False, server_default=""))
        batch.add_column(sa.Column("phone_status", sa.String(), nullable=False, server_default="Unknown"))


def downgrade():
    with op.batch_alter_table("contacts", table_args=(
        sa.UniqueConstraint("buyer_id", "email"),
        sa.CheckConstraint("email_status IN ('Verified','Invalid','Risky','Catch-all','Unknown')"),
    )) as batch:
        batch.drop_column("phone_status")
        batch.drop_column("phone")
        batch.alter_column("email", existing_type=sa.String(), nullable=False)
