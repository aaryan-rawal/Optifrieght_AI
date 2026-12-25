"""Store server-authoritative demo subscription selections."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013_demo_subscriptions"
down_revision = "0012_server_mfa"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "demo_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("scope_key", sa.String(140), nullable=False),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.String(100), nullable=True),
        sa.Column("plan", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="demo"),
        sa.Column("billing_cycle", sa.String(20), nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("scope_key", name="uq_demo_subscriptions_scope_key"),
    )
    op.create_index("ix_demo_subscriptions_organization_id", "demo_subscriptions", ["organization_id"])


def downgrade():
    op.drop_index("ix_demo_subscriptions_organization_id", table_name="demo_subscriptions")
    op.drop_table("demo_subscriptions")
