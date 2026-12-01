"""Add server-backed TOTP MFA and login challenges."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0012_server_mfa"
down_revision = "0011_delivery_proofs"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "app_users",
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("app_users", sa.Column("mfa_secret_encrypted", sa.Text(), nullable=True))
    op.add_column("app_users", sa.Column("mfa_pending_secret_encrypted", sa.Text(), nullable=True))
    op.add_column(
        "app_users",
        sa.Column("mfa_enrollment_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "app_users",
        sa.Column(
            "mfa_recovery_hashes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("app_users", sa.Column("mfa_last_counter", sa.Integer(), nullable=True))
    op.add_column(
        "app_users",
        sa.Column("mfa_disable_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("app_users", sa.Column("mfa_disable_locked_until", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "mfa_login_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consumed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_mfa_login_challenges_user_id", "mfa_login_challenges", ["user_id"])
    op.create_index(
        "ix_mfa_login_challenges_user_created",
        "mfa_login_challenges",
        ["user_id", "created_at"],
    )


def downgrade():
    op.drop_index("ix_mfa_login_challenges_user_created", table_name="mfa_login_challenges")
    op.drop_index("ix_mfa_login_challenges_user_id", table_name="mfa_login_challenges")
    op.drop_table("mfa_login_challenges")
    op.drop_column("app_users", "mfa_disable_locked_until")
    op.drop_column("app_users", "mfa_disable_attempts")
    op.drop_column("app_users", "mfa_last_counter")
    op.drop_column("app_users", "mfa_recovery_hashes")
    op.drop_column("app_users", "mfa_enrollment_attempts")
    op.drop_column("app_users", "mfa_pending_secret_encrypted")
    op.drop_column("app_users", "mfa_secret_encrypted")
    op.drop_column("app_users", "mfa_enabled")
