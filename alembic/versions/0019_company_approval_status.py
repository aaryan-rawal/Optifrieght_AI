"""Persist terminal company registration decisions separately from access status."""
from alembic import op
import sqlalchemy as sa

revision = "0019_company_approval_status"
down_revision = "0018_company_owner_requests"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "organizations",
        sa.Column("approval_status", sa.String(length=24), nullable=False, server_default="approved"),
    )
    op.execute(
        """
        UPDATE organizations
        SET approval_status = CASE
            WHEN status = 'pending_owner_approval' THEN 'pending'
            WHEN status = 'rejected' THEN 'denied'
            ELSE 'approved'
        END
        """
    )
    op.alter_column("organizations", "approval_status", server_default=None)


def downgrade():
    op.drop_column("organizations", "approval_status")
