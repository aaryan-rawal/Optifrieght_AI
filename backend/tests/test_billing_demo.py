import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from app.api.billing import (
    DemoSubscriptionSelection,
    PlanPriceUpdate,
    cancel_demo_subscription,
    get_subscription,
    save_demo_subscription,
    update_plan_price,
)
from app.config import settings
from app.models import InPortalNotification, SubscriptionPriceChangeNotification


def _user(role="client", organization_id=None):
    return SimpleNamespace(
        id="user-id",
        role=role,
        tier="professional",
        organization_id=organization_id,
        email="owner@example.test",
    )


def _subscription(**overrides):
    values = {
        "id": "subscription-id",
        "owner_user_id": "user-id",
        "organization_id": None,
        "plan": "professional",
        "status": "demo",
        "billing_cycle": "monthly",
        "current_period_start": datetime.now(timezone.utc),
        "current_period_end": datetime.now(timezone.utc) + timedelta(days=14),
        "cancel_at_period_end": False,
        "current_price_inr": Decimal("4999.00"),
        "pending_price_inr": None,
        "pending_price_effective_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _rows(values):
    return SimpleNamespace(all=lambda: values)


def test_default_subscription_is_explicitly_demo_only_and_renames_legacy_plan():
    db = SimpleNamespace(scalar=AsyncMock(return_value=None))
    result = asyncio.run(get_subscription(_user(), db))

    assert result["status"] == "demo"
    assert result["plan"] == "plus"
    assert result["billing_cycle"] == "monthly"
    assert result["cancel_at_period_end"] is False


def test_plan_selection_rejects_payment_details_and_annual_billing():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        DemoSubscriptionSelection(
            plan="basic",
            billing_cycle="monthly",
            card_number="4111111111111111",
        )
    with pytest.raises(ValidationError):
        DemoSubscriptionSelection(plan="plus", billing_cycle="annual")


def test_save_uses_org_scope_and_never_activates_a_paid_status():
    price = SimpleNamespace(monthly_price_inr=Decimal("4999.00"))
    record = _subscription(plan="plus", organization_id="org-id")
    db = SimpleNamespace(
        execute=AsyncMock(),
        commit=AsyncMock(),
        scalar=AsyncMock(side_effect=[price, None, record]),
    )
    result = asyncio.run(
        save_demo_subscription(
            DemoSubscriptionSelection(plan="plus", billing_cycle="monthly"),
            user=_user(organization_id="org-id"),
            db=db,
        )
    )

    statement = db.execute.await_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))
    assert "ON CONFLICT (scope_key) DO UPDATE" in compiled
    assert result["status"] == "demo"
    assert result["plan"] == "plus"
    assert result["billing_cycle"] == "monthly"
    assert result["current_price_inr"] == 4999.0
    db.commit.assert_awaited_once()


def test_active_subscription_cannot_be_replaced_by_demo_selection():
    price = SimpleNamespace(monthly_price_inr=Decimal("999.00"))
    active = _subscription(plan="basic", status="active")
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[price, active]))

    with pytest.raises(HTTPException) as error:
        asyncio.run(save_demo_subscription(
            DemoSubscriptionSelection(plan="basic", billing_cycle="monthly"),
            user=_user(),
            db=db,
        ))

    assert error.value.status_code == 409


def test_cancel_only_marks_saved_demo_selection():
    record = _subscription()
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=record),
        commit=AsyncMock(),
    )
    result = asyncio.run(cancel_demo_subscription(user=_user(), db=db))

    assert result["status"] == "demo"
    assert result["cancel_at_period_end"] is True
    db.commit.assert_awaited_once()


def test_price_update_notifies_only_affected_company_owner_and_admin(monkeypatch):
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", "owner@example.test")
    now = datetime.now(timezone.utc)
    subscription = _subscription(
        id="company-subscription",
        plan="plus",
        status="active",
        organization_id="org-id",
        current_price_inr=Decimal("4999.00"),
        current_period_end=now + timedelta(days=9),
    )
    legacy_company_subscription = _subscription(
        id="legacy-company-subscription",
        owner_user_id="legacy-company-owner",
        plan="plus",
        status="active",
        organization_id=None,
        current_price_inr=Decimal("4999.00"),
        current_period_end=now + timedelta(days=6),
    )
    owner = SimpleNamespace(id="company-owner", role="organization_owner", organization_id="org-id")
    admin = SimpleNamespace(id="company-admin", role="organization_admin", organization_id="org-id")
    legacy_owner = SimpleNamespace(id="legacy-company-owner", role="cargo_owner", organization_id=None)
    unrelated = SimpleNamespace(id="other-admin", role="organization_admin", organization_id="other-org")
    price = SimpleNamespace(monthly_price_inr=Decimal("4999.00"), updated_by_user_id=None, updated_at=None)
    added = []
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=price),
        scalars=AsyncMock(side_effect=[
            _rows([subscription, legacy_company_subscription]),
            _rows([owner, admin, legacy_owner, unrelated]),
        ]),
        add=added.append,
        commit=AsyncMock(),
    )

    result = asyncio.run(update_plan_price(
        "company",
        "plus",
        PlanPriceUpdate(monthly_price_inr=Decimal("5500.00")),
        user=_user(role="platform_owner"),
        db=db,
    ))

    notifications = [item for item in added if isinstance(item, InPortalNotification)]
    deliveries = [item for item in added if isinstance(item, SubscriptionPriceChangeNotification)]
    assert result["notified_recipients"] == 3
    assert {item.recipient_user_id for item in notifications} == {
        "company-owner", "company-admin", "legacy-company-owner"
    }
    assert len({item.recipient_user_id for item in deliveries}) == 3
    assert all("Plus Company monthly price changes from INR 4,999.00 to INR 5,500.00" in item.message for item in notifications)
    effective_dates = {item.recipient_user_id: item.payload["effective_at"] for item in notifications}
    assert effective_dates["company-owner"] == subscription.current_period_end.isoformat()
    assert effective_dates["company-admin"] == subscription.current_period_end.isoformat()
    assert effective_dates["legacy-company-owner"] == legacy_company_subscription.current_period_end.isoformat()
    assert subscription.pending_price_inr == Decimal("5500.00")
    assert subscription.pending_price_effective_at == subscription.current_period_end
    db.commit.assert_awaited_once()


def test_price_update_notifies_only_the_affected_client(monkeypatch):
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", "owner@example.test")
    now = datetime.now(timezone.utc)
    subscription = _subscription(
        id="client-subscription",
        plan="basic",
        status="active",
        owner_user_id="client-id",
        organization_id=None,
        current_price_inr=Decimal("999.00"),
        current_period_end=now + timedelta(days=4),
    )
    client = SimpleNamespace(id="client-id", role="client", organization_id=None)
    price = SimpleNamespace(monthly_price_inr=Decimal("999.00"), updated_by_user_id=None, updated_at=None)
    added = []
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=price),
        scalars=AsyncMock(side_effect=[_rows([subscription]), _rows([client])]),
        add=added.append,
        commit=AsyncMock(),
    )

    result = asyncio.run(update_plan_price(
        "client",
        "basic",
        PlanPriceUpdate(monthly_price_inr=Decimal("1000.00")),
        user=_user(role="platform_owner"),
        db=db,
    ))

    notifications = [item for item in added if isinstance(item, InPortalNotification)]
    assert result["notified_recipients"] == 1
    assert len(notifications) == 1
    assert notifications[0].recipient_user_id == "client-id"
    assert "Basic Client monthly price changes from INR 999.00 to INR 1,000.00" in notifications[0].message


def test_price_update_rejects_active_subscriptions_without_a_future_cycle(monkeypatch):
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", "owner@example.test")
    subscription = _subscription(status="active", current_period_end=datetime.now(timezone.utc) - timedelta(days=1))
    price = SimpleNamespace(monthly_price_inr=Decimal("999.00"))
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=price),
        scalars=AsyncMock(return_value=_rows([subscription])),
        rollback=AsyncMock(),
        commit=AsyncMock(),
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(update_plan_price(
            "client",
            "basic",
            PlanPriceUpdate(monthly_price_inr=Decimal("1000.00")),
            user=_user(role="platform_owner"),
            db=db,
        ))

    assert error.value.status_code == 409
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()


def test_same_price_is_a_no_op_without_duplicate_notifications(monkeypatch):
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", "owner@example.test")
    price = SimpleNamespace(monthly_price_inr=Decimal("999.00"))
    db = SimpleNamespace(scalar=AsyncMock(return_value=price), scalars=AsyncMock())

    result = asyncio.run(update_plan_price(
        "client",
        "basic",
        PlanPriceUpdate(monthly_price_inr=Decimal("999.00")),
        user=_user(role="platform_owner"),
        db=db,
    ))

    assert result["changed"] is False
    assert result["notified_recipients"] == 0
    db.scalars.assert_not_awaited()


def test_non_owner_cannot_edit_prices_before_database_access():
    db = SimpleNamespace(scalar=AsyncMock())
    with pytest.raises(HTTPException) as error:
        asyncio.run(update_plan_price(
            "company",
            "basic",
            PlanPriceUpdate(monthly_price_inr=Decimal("1200.00")),
            user=_user(role="organization_owner"),
            db=db,
        ))

    assert error.value.status_code == 403
    db.scalar.assert_not_awaited()


def test_billing_routes_reject_unsupported_roles_before_database_access():
    db = SimpleNamespace(scalar=AsyncMock())
    with pytest.raises(HTTPException) as error:
        asyncio.run(get_subscription(_user(role="organization_staff"), db))

    assert error.value.status_code == 403
    db.scalar.assert_not_awaited()
