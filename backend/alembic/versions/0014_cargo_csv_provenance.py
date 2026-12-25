"""Track source IDs and file hashes for imported manual cargo."""
from alembic import op
import sqlalchemy as sa

revision = "0014_cargo_csv_provenance"
down_revision = "0013_demo_subscriptions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("manual_cargo", sa.Column("source_record_id", sa.String(128), nullable=True))
    op.add_column("manual_cargo", sa.Column("source_file_sha256", sa.String(64), nullable=True))
    op.create_unique_constraint(
        "uq_manual_cargo_owner_source_record",
        "manual_cargo",
        ["owner_id", "source_record_id"],
    )


def downgrade():
    op.drop_constraint("uq_manual_cargo_owner_source_record", "manual_cargo", type_="unique")
    op.drop_column("manual_cargo", "source_file_sha256")
    op.drop_column("manual_cargo", "source_record_id")
