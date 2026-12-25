"""Persist monthly plan prices and next-cycle price change notifications."""

from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0023_subscription_prices"
down_revision = "0022_owner_strike_review"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "subscription_plan_history",
        sa.Column("subscription_id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("previous_plan", sa.String(length=30), nullable=False),
        sa.Column("previous_billing_cycle", sa.String(length=20), nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
    )
    op.create_table(
        "subscription_plan_prices",
        sa.Column("account_type", sa.String(length=16), primary_key=True),
        sa.Column("plan", sa.String(length=16), primary_key=True),
        sa.Column("monthly_price_inr", sa.Numeric(12, 2), nullable=True),
        sa.Column(
            "updated_by_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    prices = sa.table(
        "subscription_plan_prices",
        sa.column("account_type", sa.String),
        sa.column("plan", sa.String),
        sa.column("monthly_price_inr", sa.Numeric(12, 2)),
        sa.column("updated_by_user_id", postgresql.UUID(as_uuid=False)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(timezone.utc)
    company_initial = {
        "basic": 30000,
        "plus": 100000,
        "pro": 300000,
        "ultra": None,
    }
    client_initial = {
        "basic": None,
        "plus": None,
        "pro": None,
        "ultra": None,
    }
    op.bulk_insert(prices, [
        {
            "account_type": account_type,
            "plan": plan,
            "monthly_price_inr": amount,
            "updated_by_user_id": None,
            "updated_at": now,
        }
        for account_type, initial in (
            ("company", company_initial),
            ("client", client_initial),
        )
        for plan, amount in initial.items()
    ])
    op.create_table(
        "subscription_price_changes",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("account_type", sa.String(length=16), nullable=False),
        sa.Column("plan", sa.String(length=16), nullable=False),
        sa.Column("previous_price_inr", sa.Numeric(12, 2), nullable=True),
        sa.Column("new_price_inr", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "changed_by_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_subscription_price_changes_account_plan",
        "subscription_price_changes",
        ["account_type", "plan", "created_at"],
    )
    op.create_table(
        "subscription_price_change_notifications",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("subscription_price_changes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_user_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("app_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("demo_subscriptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "notification_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("in_portal_notifications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "event_id",
            "recipient_user_id",
            name="uq_price_change_notification_recipient",
        ),
    )
    op.add_column(
        "demo_subscriptions",
        sa.Column("current_price_inr", sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        "demo_subscriptions",
        sa.Column("pending_price_inr", sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        "demo_subscriptions",
        sa.Column("pending_price_effective_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO subscription_plan_history (
                subscription_id, previous_plan, previous_billing_cycle,
                current_period_start, current_period_end, cancel_at_period_end,
                recorded_at, reason
            )
            SELECT id, plan, billing_cycle, current_period_start, current_period_end,
                   cancel_at_period_end, now(), 'plan_catalog_migration'
            FROM demo_subscriptions
            WHERE plan IN ('professional', 'enterprise') OR billing_cycle <> 'monthly'
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE demo_subscriptions
            SET plan = CASE plan
                WHEN 'professional' THEN 'plus'
                WHEN 'enterprise' THEN 'pro'
                ELSE plan
            END,
            billing_cycle = 'monthly'
            WHERE plan IN ('professional', 'enterprise') OR billing_cycle <> 'monthly'
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE demo_subscriptions AS subscription
            SET current_price_inr = price.monthly_price_inr
            FROM subscription_plan_prices AS price
            WHERE subscription.current_price_inr IS NULL
              AND price.account_type = CASE
                    WHEN subscription.organization_id IS NOT NULL THEN 'company'
                    ELSE 'client'
                  END
              AND price.plan = subscription.plan
            """
        )
    )


def downgrade():
    op.drop_column("demo_subscriptions", "pending_price_effective_at")
    op.drop_column("demo_subscriptions", "pending_price_inr")
    op.drop_column("demo_subscriptions", "current_price_inr")
    op.drop_table("subscription_price_change_notifications")
    op.drop_index("ix_subscription_price_changes_account_plan", table_name="subscription_price_changes")
    op.drop_table("subscription_price_changes")
    op.drop_table("subscription_plan_prices")
    op.drop_table("subscription_plan_history")
