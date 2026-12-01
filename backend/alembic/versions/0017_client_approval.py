"""Persist Platform Owner client registration decisions."""
from alembic import op
import sqlalchemy as sa

revision = "0017_client_approval"
down_revision = "0016_driver_enforcement"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "app_users",
        sa.Column("approval_status", sa.String(length=24), nullable=False, server_default="approved"),
    )
    op.alter_column("app_users", "approval_status", server_default=None)


def downgrade():
    op.drop_column("app_users", "approval_status")
