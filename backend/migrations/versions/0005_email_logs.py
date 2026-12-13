"""Add email_logs table for email outreach and testing tracking."""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "email_logs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("buyer_id", sa.String(), sa.ForeignKey("buyers.id"), nullable=True),
        sa.Column("contact_id", sa.String(), sa.ForeignKey("contacts.id"), nullable=True),
        sa.Column("recipient_email", sa.String(), nullable=False),
        sa.Column("recipient_name", sa.String(), nullable=False, server_default=""),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("sender_email", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="sent"),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("actor_id", sa.String(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index("ix_email_logs_buyer_id", "email_logs", ["buyer_id"])
    op.create_index("ix_email_logs_contact_id", "email_logs", ["contact_id"])
    op.create_index("ix_email_logs_recipient_email", "email_logs", ["recipient_email"])
    op.create_index("ix_email_logs_created_at", "email_logs", ["created_at"])


def downgrade():
    op.drop_index("ix_email_logs_created_at", table_name="email_logs")
    op.drop_index("ix_email_logs_recipient_email", table_name="email_logs")
    op.drop_index("ix_email_logs_contact_id", table_name="email_logs")
    op.drop_index("ix_email_logs_buyer_id", table_name="email_logs")
    op.drop_table("email_logs")
