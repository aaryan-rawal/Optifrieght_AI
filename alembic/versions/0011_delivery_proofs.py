"""Persist private delivery proof uploads and review outcomes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011_delivery_proofs"
down_revision = "0010_client_cargo_expiry"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "delivery_proofs",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("shipment_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("submitted_by_user_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("app_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("driver_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("fleet_drivers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_storage_key", sa.String(255), nullable=False, unique=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
    )
    op.create_index("ix_delivery_proofs_shipment_id", "delivery_proofs", ["shipment_id"])
    op.create_index("ix_delivery_proofs_submitted_by_user_id", "delivery_proofs", ["submitted_by_user_id"])
    op.create_index("ix_delivery_proofs_driver_id", "delivery_proofs", ["driver_id"])
    op.create_index("ix_delivery_proofs_status", "delivery_proofs", ["status"])


def downgrade():
    op.drop_index("ix_delivery_proofs_status", table_name="delivery_proofs")
    op.drop_index("ix_delivery_proofs_driver_id", table_name="delivery_proofs")
    op.drop_index("ix_delivery_proofs_submitted_by_user_id", table_name="delivery_proofs")
    op.drop_index("ix_delivery_proofs_shipment_id", table_name="delivery_proofs")
    op.drop_table("delivery_proofs")
