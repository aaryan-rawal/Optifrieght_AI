"""Persist company branding and detail-change requests."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0018_company_owner_requests"
down_revision = "0017_client_approval"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "company_owner_requests",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "submitted_by_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column(
            "reviewed_by_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_company_owner_requests_organization_id", "company_owner_requests", ["organization_id"])
    op.create_index("ix_company_owner_requests_submitted_by_user_id", "company_owner_requests", ["submitted_by_user_id"])
    op.create_index("ix_company_owner_requests_kind", "company_owner_requests", ["kind"])
    op.create_index("ix_company_owner_requests_status", "company_owner_requests", ["status"])
    op.create_index("ix_company_owner_requests_created_at", "company_owner_requests", ["created_at"])


def downgrade():
    op.drop_table("company_owner_requests")
