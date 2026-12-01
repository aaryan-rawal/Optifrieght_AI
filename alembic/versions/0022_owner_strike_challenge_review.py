"""Preserve Company Owner intervention on Driver strike challenges."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0022_owner_strike_review"
down_revision = "0021_company_portal_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "strike_challenges",
        sa.Column("owner_decision", sa.String(length=24), nullable=True),
    )
    op.add_column(
        "strike_challenges",
        sa.Column(
            "owner_reviewed_by_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "strike_challenges",
        sa.Column("owner_reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "strike_challenges",
        sa.Column("owner_review_note", sa.Text(), nullable=True),
    )


def downgrade():
    op.drop_column("strike_challenges", "owner_review_note")
    op.drop_column("strike_challenges", "owner_reviewed_at")
    op.drop_column("strike_challenges", "owner_reviewed_by_user_id")
    op.drop_column("strike_challenges", "owner_decision")
