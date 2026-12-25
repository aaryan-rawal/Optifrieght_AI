"""Add client cargo details and server-enforced listing expiry."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010_client_cargo_expiry"
down_revision = "0009_cargo_assignment"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("manual_cargo", sa.Column("food_storage_type", sa.String(32), nullable=False, server_default="not_food"))
    op.add_column("manual_cargo", sa.Column("package_count", sa.Integer(), nullable=True))
    op.add_column("manual_cargo", sa.Column("cargo_dimensions", postgresql.JSONB(), nullable=True))
    op.add_column("manual_cargo", sa.Column("volume_m3", sa.Float(), nullable=True))
    op.add_column("manual_cargo", sa.Column("required_vehicle_type", sa.String(80), nullable=True))
    op.add_column("manual_cargo", sa.Column("special_handling", sa.Text(), nullable=True))
    op.add_column("manual_cargo", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_manual_cargo_expires_at", "manual_cargo", ["expires_at"])
    # Backfill existing listings with the default 24-hour lifetime.
    op.execute("UPDATE manual_cargo SET expires_at = created_at + INTERVAL '24 hours' WHERE expires_at IS NULL")

def downgrade():
    op.drop_index("ix_manual_cargo_expires_at", table_name="manual_cargo")
    for column in ["expires_at", "special_handling", "required_vehicle_type", "volume_m3", "cargo_dimensions", "package_count", "food_storage_type"]:
        op.drop_column("manual_cargo", column)
