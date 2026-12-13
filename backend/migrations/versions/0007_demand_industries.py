"""Record the industry/buyer segment searched by discovery runs and candidates."""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("discovery_runs") as batch:
        batch.add_column(sa.Column("industries", sa.JSON(), nullable=False, server_default="[]"))
    with op.batch_alter_table("discovery_candidates") as batch:
        batch.add_column(sa.Column("industry", sa.String(), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("discovery_candidates") as batch:
        batch.drop_column("industry")
    with op.batch_alter_table("discovery_runs") as batch:
        batch.drop_column("industries")
