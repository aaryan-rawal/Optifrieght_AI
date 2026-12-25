"""Persist role profiles, Driver assignment, route requests and report appeals."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0021_company_portal_lifecycle"
down_revision = "0020_shipment_assignment_audit"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "app_users",
        sa.Column(
            "profile",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "app_users",
        sa.Column(
            "assigned_admin_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_app_users_assigned_admin_user_id",
        "app_users",
        ["assigned_admin_user_id"],
    )
    op.add_column(
        "app_users",
        sa.Column("profile_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "driver_reports",
        sa.Column("resolver_role", sa.String(length=32), nullable=True),
    )
    op.execute(
        "UPDATE driver_reports SET resolver_role = 'organization_admin' "
        "WHERE status IN ('accepted', 'rejected')"
    )
    op.execute(
        "UPDATE driver_reports SET status = CASE "
        "WHEN status = 'accepted' THEN 'resolved_admin_strike' "
        "WHEN status = 'rejected' THEN 'resolved_admin_no_strike' "
        "ELSE status END "
        "WHERE status IN ('accepted', 'rejected')"
    )
    op.add_column(
        "driver_strikes",
        sa.Column("challenge_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE driver_strikes SET challenge_expires_at = created_at + INTERVAL '24 hours' "
        "WHERE challenge_expires_at IS NULL"
    )
    op.add_column(
        "driver_cargo_requests",
        sa.Column(
            "match_run_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("match_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "driver_cargo_requests",
        sa.Column(
            "route_plan_shipment_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("shipments.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_table(
        "client_report_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "report_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("driver_reports.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "client_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column(
            "reviewed_by_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_client_report_challenges_client_user_id",
        "client_report_challenges",
        ["client_user_id"],
    )
    op.create_index(
        "ix_client_report_challenges_status",
        "client_report_challenges",
        ["status"],
    )
    op.create_index(
        "ix_client_report_challenges_created_at",
        "client_report_challenges",
        ["created_at"],
    )


def downgrade():
    op.drop_index("ix_client_report_challenges_created_at", table_name="client_report_challenges")
    op.drop_index("ix_client_report_challenges_status", table_name="client_report_challenges")
    op.drop_index("ix_client_report_challenges_client_user_id", table_name="client_report_challenges")
    op.drop_table("client_report_challenges")
    op.drop_column("driver_cargo_requests", "route_plan_shipment_id")
    op.drop_column("driver_cargo_requests", "match_run_id")
    op.drop_column("driver_strikes", "challenge_expires_at")
    op.drop_column("driver_reports", "resolver_role")
    op.drop_column("app_users", "profile_completed_at")
    op.drop_index("ix_app_users_assigned_admin_user_id", table_name="app_users")
    op.drop_column("app_users", "assigned_admin_user_id")
    op.drop_column("app_users", "profile")
