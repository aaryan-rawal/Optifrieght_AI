"""Record the actor and time for new shipment assignments."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0020_shipment_assignment_audit"
down_revision = "0019_company_approval_status"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "shipments",
        sa.Column(
            "assigned_by_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "shipments",
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_column("shipments", "assigned_at")
    op.drop_column("shipments", "assigned_by_user_id")
