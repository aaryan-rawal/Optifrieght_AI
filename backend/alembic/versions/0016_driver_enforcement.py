"""Add persistent blacklist, report, strike and permanent-ban workflows."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0016_driver_enforcement"
down_revision = "0015_textbee_phone_otp"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("app_users", sa.Column("blacklisted", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("app_users", sa.Column("blacklist_reason", sa.Text(), nullable=True))
    op.add_column("app_users", sa.Column("banned", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("app_users", sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("app_users", sa.Column("ban_reason", sa.Text(), nullable=True))
    op.add_column("app_users", sa.Column("identity_fingerprints", postgresql.JSONB(), server_default="[]", nullable=False))
    op.add_column("organizations", sa.Column("banned", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("organizations", sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("organizations", sa.Column("ban_reason", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("blacklist_previous_status", sa.String(length=30), nullable=True))
    op.add_column("fleet_drivers", sa.Column("banned", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("fleet_drivers", sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("fleet_drivers", sa.Column("ban_reason", sa.Text(), nullable=True))
    op.add_column("fleet_drivers", sa.Column("license_fingerprint", sa.String(length=64), nullable=True))
    op.create_index("ix_fleet_drivers_license_fingerprint", "fleet_drivers", ["license_fingerprint"])

    uuid = postgresql.UUID(as_uuid=False)
    created = sa.DateTime(timezone=True)
    op.create_table(
        "blacklist_events",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("target_id", sa.String(80), nullable=False),
        sa.Column("organization_id", uuid, nullable=True),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("actor_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", created, nullable=False),
    )
    op.create_index("ix_blacklist_events_target_type", "blacklist_events", ["target_type"])
    op.create_index("ix_blacklist_events_target_id", "blacklist_events", ["target_id"])
    op.create_index("ix_blacklist_events_organization_id", "blacklist_events", ["organization_id"])
    op.create_index("ix_blacklist_events_created_at", "blacklist_events", ["created_at"])

    op.create_table(
        "driver_reports",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("shipment_id", uuid, sa.ForeignKey("shipments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("client_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("driver_id", uuid, sa.ForeignKey("fleet_drivers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("organization_id", uuid, nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("reviewed_by_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", created, nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", created, nullable=False),
        sa.UniqueConstraint("client_user_id", "shipment_id", name="uq_driver_report_client_shipment"),
    )
    for name, column in (
        ("ix_driver_reports_shipment_id", "shipment_id"),
        ("ix_driver_reports_client_user_id", "client_user_id"),
        ("ix_driver_reports_driver_id", "driver_id"),
        ("ix_driver_reports_organization_id", "organization_id"),
        ("ix_driver_reports_status", "status"),
        ("ix_driver_reports_created_at", "created_at"),
    ):
        op.create_index(name, "driver_reports", [column])

    op.create_table(
        "driver_strikes",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("driver_id", uuid, sa.ForeignKey("fleet_drivers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("organization_id", uuid, nullable=False),
        sa.Column("report_id", uuid, sa.ForeignKey("driver_reports.id", ondelete="RESTRICT"), nullable=True, unique=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_by_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", created, nullable=False),
        sa.Column("removed_by_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("removed_at", created, nullable=True),
        sa.Column("removal_reason", sa.Text(), nullable=True),
    )
    for name, column in (
        ("ix_driver_strikes_driver_id", "driver_id"),
        ("ix_driver_strikes_organization_id", "organization_id"),
        ("ix_driver_strikes_active", "active"),
        ("ix_driver_strikes_created_at", "created_at"),
    ):
        op.create_index(name, "driver_strikes", [column])

    op.create_table(
        "strike_challenges",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("strike_id", uuid, sa.ForeignKey("driver_strikes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("driver_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("reviewed_by_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", created, nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", created, nullable=False),
    )
    for name, column in (
        ("ix_strike_challenges_strike_id", "strike_id"),
        ("ix_strike_challenges_driver_user_id", "driver_user_id"),
        ("ix_strike_challenges_status", "status"),
        ("ix_strike_challenges_created_at", "created_at"),
    ):
        op.create_index(name, "strike_challenges", [column])
    op.create_index(
        "uq_strike_challenges_one_pending",
        "strike_challenges",
        ["strike_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "permanent_bans",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("target_id", sa.String(80), nullable=False),
        sa.Column("organization_id", uuid, nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("actor_user_id", uuid, sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("identity_fingerprints", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("sms_status", sa.String(24), server_default="not_applicable", nullable=False),
        sa.Column("sms_error", sa.Text(), nullable=True),
        sa.Column("created_at", created, nullable=False),
        sa.UniqueConstraint("target_type", "target_id", name="uq_permanent_ban_target"),
    )
    for name, column in (
        ("ix_permanent_bans_target_type", "target_type"),
        ("ix_permanent_bans_target_id", "target_id"),
        ("ix_permanent_bans_organization_id", "organization_id"),
        ("ix_permanent_bans_created_at", "created_at"),
    ):
        op.create_index(name, "permanent_bans", [column])

    op.create_table(
        "ban_identities",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("identity_type", sa.String(24), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False, unique=True),
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("target_id", sa.String(80), nullable=False),
        sa.Column("created_at", created, nullable=False),
    )
    op.create_index("ix_ban_identities_fingerprint", "ban_identities", ["fingerprint"])
    op.create_index("ix_ban_identities_created_at", "ban_identities", ["created_at"])

    op.alter_column("app_users", "blacklisted", server_default=None)
    op.alter_column("app_users", "banned", server_default=None)
    op.alter_column("organizations", "banned", server_default=None)
    op.alter_column("fleet_drivers", "banned", server_default=None)
    op.alter_column("app_users", "identity_fingerprints", server_default=None)
    op.alter_column("permanent_bans", "identity_fingerprints", server_default=None)
    op.alter_column("permanent_bans", "sms_status", server_default=None)


def downgrade():
    for table in ("ban_identities", "permanent_bans", "strike_challenges", "driver_strikes", "driver_reports", "blacklist_events"):
        op.drop_table(table)
    op.drop_index("ix_fleet_drivers_license_fingerprint", table_name="fleet_drivers")
    for column in ("license_fingerprint", "ban_reason", "banned_at", "banned"):
        op.drop_column("fleet_drivers", column)
    for column in ("blacklist_previous_status", "ban_reason", "banned_at", "banned"):
        op.drop_column("organizations", column)
    for column in ("identity_fingerprints", "ban_reason", "banned_at", "banned", "blacklist_reason", "blacklisted"):
        op.drop_column("app_users", column)
