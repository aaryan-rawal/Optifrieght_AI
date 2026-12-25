"""Server-backed demo plan selection; this module never processes payments."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.authentication.dependencies import current_user
from app.db import get_db
from app.api.workflows import require_platform_owner
from app.domain.plans import LEGACY_PLAN_CODES, PLAN_CODES, PLAN_LABELS, canonical_plan
from app.models import (
    DemoSubscription,
    InPortalNotification,
    SubscriptionPlanPrice,
    SubscriptionPriceChange,
    SubscriptionPriceChangeNotification,
    User,
)

router = APIRouter(prefix="/billing", tags=["demo billing"])
BILLING_ROLES = {
    "client",
    "cargo_owner",
    "driver",
    "organization_owner",
    "organization_admin",
    "organization_manager",
    "platform_owner",
    "platform_admin",
    "admin",
}
DEMO_PERIOD_DAYS = 14


def _account_type(user: User) -> Literal["company", "client"]:
    return "company" if user.organization_id or user.role == "cargo_owner" else "client"


def _price_json(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _format_price(value: Decimal | None) -> str:
    return f"INR {value:,.2f}" if value is not None else "Not configured"


class DemoSubscriptionSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: Literal["basic", "plus", "pro", "ultra"]
    billing_cycle: Literal["monthly"]


class PlanPriceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monthly_price_inr: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)


def _scope_key(user: User) -> str:
    return f"org:{user.organization_id}" if user.organization_id else f"user:{user.id}"


def _authorize_billing(user: User) -> None:
    if user.role not in BILLING_ROLES:
        raise HTTPException(403, "Subscription settings are not available to this account.")


def _subscription_json(subscription: DemoSubscription) -> dict:
    return {
        "id": subscription.id,
        "plan": canonical_plan(subscription.plan),
        "status": subscription.status,
        "billing_cycle": "monthly",
        "current_period_start": subscription.current_period_start.isoformat(),
        "current_period_end": subscription.current_period_end.isoformat(),
        "cancel_at_period_end": subscription.cancel_at_period_end,
        "current_price_inr": _price_json(subscription.current_price_inr),
        "pending_price_inr": _price_json(subscription.pending_price_inr),
        "pending_price_effective_at": (
            subscription.pending_price_effective_at.isoformat()
            if subscription.pending_price_effective_at else None
        ),
    }


def _default_subscription(user: User) -> dict:
    now = datetime.now(timezone.utc)
    plan = canonical_plan(user.tier)
    return {
        "id": f"demo-{user.id}",
        "plan": plan,
        "status": "demo",
        "billing_cycle": "monthly",
        "current_period_start": now.isoformat(),
        "current_period_end": (now + timedelta(days=DEMO_PERIOD_DAYS)).isoformat(),
        "cancel_at_period_end": False,
        "current_price_inr": None,
        "pending_price_inr": None,
        "pending_price_effective_at": None,
    }


@router.get("/subscription")
async def get_subscription(
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    _authorize_billing(user)
    subscription = await db.scalar(
        select(DemoSubscription).where(DemoSubscription.scope_key == _scope_key(user))
    )
    return _subscription_json(subscription) if subscription else _default_subscription(user)


@router.post("/subscription")
async def save_demo_subscription(
    payload: DemoSubscriptionSelection,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    _authorize_billing(user)
    account_type = _account_type(user)
    price = await db.scalar(
        select(SubscriptionPlanPrice).where(
            SubscriptionPlanPrice.account_type == account_type,
            SubscriptionPlanPrice.plan == payload.plan,
        )
    )
    if price is None or price.monthly_price_inr is None:
        raise HTTPException(409, "This plan price is not configured for your account type.")
    existing = await db.scalar(
        select(DemoSubscription)
        .where(DemoSubscription.scope_key == _scope_key(user))
        .with_for_update()
    )
    if existing and existing.status == "active":
        raise HTTPException(409, "An active subscription cannot be changed through demo plan selection.")
    now = datetime.now(timezone.utc)
    values = {
        "id": str(uuid4()),
        "scope_key": _scope_key(user),
        "owner_user_id": user.id,
        "organization_id": user.organization_id,
        "plan": payload.plan,
        "status": "demo",
        "billing_cycle": "monthly",
        "current_period_start": now,
        "current_period_end": now + timedelta(days=DEMO_PERIOD_DAYS),
        "cancel_at_period_end": False,
        "current_price_inr": price.monthly_price_inr,
        "pending_price_inr": None,
        "pending_price_effective_at": None,
        "created_at": now,
        "updated_at": now,
    }
    statement = insert(DemoSubscription).values(**values)
    statement = statement.on_conflict_do_update(
        index_elements=[DemoSubscription.scope_key],
        set_={
            "owner_user_id": user.id,
            "organization_id": user.organization_id,
            "plan": payload.plan,
            "status": "demo",
            "billing_cycle": "monthly",
            "current_period_start": now,
            "current_period_end": now + timedelta(days=DEMO_PERIOD_DAYS),
            "cancel_at_period_end": False,
            "current_price_inr": price.monthly_price_inr,
            "pending_price_inr": None,
            "pending_price_effective_at": None,
            "updated_at": now,
        },
    )
    await db.execute(statement)
    await db.commit()
    subscription = await db.scalar(
        select(DemoSubscription).where(DemoSubscription.scope_key == _scope_key(user))
    )
    if not subscription:
        raise HTTPException(500, "Demo subscription selection could not be saved.")
    return _subscription_json(subscription)


@router.get("/plan-prices")
async def get_plan_prices(
    account_type: Literal["company", "client"] | None = Query(default=None),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    _authorize_billing(user)
    if user.role == "platform_owner":
        require_platform_owner(user)
        if account_type is None:
            raise HTTPException(422, "Select a subscription account type.")
    else:
        own_type = _account_type(user)
        if account_type is not None and account_type != own_type:
            raise HTTPException(403, "Plan prices are scoped to your account type.")
        account_type = own_type
    rows = (await db.scalars(
        select(SubscriptionPlanPrice)
        .where(SubscriptionPlanPrice.account_type == account_type)
        .order_by(SubscriptionPlanPrice.plan)
    )).all()
    by_plan = {row.plan: row for row in rows}
    return {
        "account_type": account_type,
        "billing_cycle": "monthly",
        "plans": [{
            "plan": plan,
            "name": PLAN_LABELS[plan],
            "monthly_price_inr": _price_json(by_plan[plan].monthly_price_inr) if plan in by_plan else None,
        } for plan in PLAN_CODES],
    }


@router.put("/plan-prices/{account_type}/{plan}")
async def update_plan_price(
    account_type: Literal["company", "client"],
    plan: Literal["basic", "plus", "pro", "ultra"],
    payload: PlanPriceUpdate,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    require_platform_owner(user)
    price = await db.scalar(
        select(SubscriptionPlanPrice)
        .where(
            SubscriptionPlanPrice.account_type == account_type,
            SubscriptionPlanPrice.plan == plan,
        )
        .with_for_update()
    )
    if price is None:
        raise HTTPException(404, "Plan price was not found.")
    previous_price = price.monthly_price_inr
    if previous_price == payload.monthly_price_inr:
        return {
            "changed": False,
            "account_type": account_type,
            "plan": plan,
            "monthly_price_inr": _price_json(previous_price),
            "notified_recipients": 0,
        }

    now = datetime.now(timezone.utc)
    event_id = str(uuid4())
    event = SubscriptionPriceChange(
        id=event_id,
        account_type=account_type,
        plan=plan,
        previous_price_inr=previous_price,
        new_price_inr=payload.monthly_price_inr,
        changed_by_user_id=user.id,
        created_at=now,
    )
    price.monthly_price_inr = payload.monthly_price_inr
    price.updated_by_user_id = user.id
    price.updated_at = now

    plan_aliases = [legacy for legacy, canonical in LEGACY_PLAN_CODES.items() if canonical == plan]
    subscription_query = select(DemoSubscription).where(
        DemoSubscription.status == "active",
        DemoSubscription.plan.in_([plan, *plan_aliases]),
    )
    if account_type == "company":
        subscription_query = (
            subscription_query.join(User, User.id == DemoSubscription.owner_user_id)
            .where(or_(
                DemoSubscription.organization_id.is_not(None),
                and_(
                    DemoSubscription.organization_id.is_(None),
                    User.role == "cargo_owner",
                ),
            ))
        )
    else:
        subscription_query = (
            subscription_query.join(User, User.id == DemoSubscription.owner_user_id)
            .where(DemoSubscription.organization_id.is_(None), User.role == "client")
        )
    subscriptions = (await db.scalars(subscription_query.with_for_update())).all()
    if any(item.current_period_end <= now for item in subscriptions):
        await db.rollback()
        raise HTTPException(409, "An affected active subscription has no future billing boundary; the price was not changed.")
    subscription_users = {item.owner_user_id for item in subscriptions}
    company_ids = {item.organization_id for item in subscriptions if item.organization_id}
    legacy_company_user_ids = {
        item.owner_user_id for item in subscriptions if item.organization_id is None
    }
    recipients_by_id: dict[str, User] = {}
    if account_type == "company" and (company_ids or legacy_company_user_ids):
        company_users = (await db.scalars(
            select(User).where(
                or_(
                    and_(
                        User.organization_id.in_(company_ids),
                        User.role.in_(["organization_owner", "organization_admin", "cargo_owner"]),
                    ),
                    and_(
                        User.id.in_(legacy_company_user_ids),
                        User.role == "cargo_owner",
                    ),
                )
            )
        )).all()
        recipients_by_id = {recipient.id: recipient for recipient in company_users}
    elif account_type == "client" and subscription_users:
        client_users = (await db.scalars(
            select(User).where(
                User.id.in_(subscription_users),
                User.role == "client",
            )
        )).all()
        recipients_by_id = {recipient.id: recipient for recipient in client_users}

    db.add(event)
    notification_count = 0
    visited_recipients: set[str] = set()
    for subscription in subscriptions:
        effective_at = subscription.current_period_end
        subscription.current_price_inr = (
            previous_price if subscription.current_price_inr is None else subscription.current_price_inr
        )
        subscription.pending_price_inr = payload.monthly_price_inr
        subscription.pending_price_effective_at = effective_at
        if account_type == "company":
            recipient_ids = [
                recipient.id for recipient in recipients_by_id.values()
                if recipient.organization_id == subscription.organization_id
            ]
        else:
            recipient_ids = [subscription.owner_user_id] if subscription.owner_user_id in recipients_by_id else []
        for recipient_id in recipient_ids:
            if recipient_id in visited_recipients:
                continue
            visited_recipients.add(recipient_id)
            notification_id = str(uuid4())
            effective_date = effective_at.date().isoformat()
            message = (
                f"{PLAN_LABELS[plan]} {account_type.title()} monthly price changes from "
                f"{_format_price(previous_price)} to {_format_price(payload.monthly_price_inr)}, "
                f"effective {effective_date} at your next billing cycle."
            )
            db.add(InPortalNotification(
                id=notification_id,
                recipient_user_id=recipient_id,
                organization_id=subscription.organization_id,
                kind="subscription_price_changed",
                title="Subscription price update",
                message=message,
                payload={
                    "event_id": event_id,
                    "account_type": account_type,
                    "plan": plan,
                    "plan_name": PLAN_LABELS[plan],
                    "previous_price_inr": str(previous_price) if previous_price is not None else None,
                    "new_price_inr": str(payload.monthly_price_inr),
                    "effective_at": effective_at.isoformat(),
                },
                created_at=now,
            ))
            db.add(SubscriptionPriceChangeNotification(
                id=str(uuid4()),
                event_id=event_id,
                recipient_user_id=recipient_id,
                subscription_id=subscription.id,
                notification_id=notification_id,
                effective_at=effective_at,
                created_at=now,
            ))
            notification_count += 1
    await db.commit()
    return {
        "changed": True,
        "event_id": event_id,
        "account_type": account_type,
        "plan": plan,
        "previous_price_inr": _price_json(previous_price),
        "monthly_price_inr": _price_json(payload.monthly_price_inr),
        "notified_recipients": notification_count,
    }


@router.get("/plan-price-changes")
async def list_plan_price_changes(
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    require_platform_owner(user)
    rows = (await db.scalars(
        select(SubscriptionPriceChange).order_by(
            SubscriptionPriceChange.created_at.desc()
        ).limit(100)
    )).all()
    return [{
        "id": row.id,
        "account_type": row.account_type,
        "plan": row.plan,
        "previous_price_inr": _price_json(row.previous_price_inr),
        "new_price_inr": _price_json(row.new_price_inr),
        "changed_at": row.created_at.isoformat(),
    } for row in rows]


@router.post("/subscription/cancel")
async def cancel_demo_subscription(
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    _authorize_billing(user)
    subscription = await db.scalar(
        select(DemoSubscription)
        .where(DemoSubscription.scope_key == _scope_key(user))
        .with_for_update()
    )
    if not subscription:
        raise HTTPException(404, "No saved demo plan selection exists.")
    if subscription.status != "demo":
        raise HTTPException(409, "Paid subscription cancellation is not available in the demo billing workflow.")
    subscription.cancel_at_period_end = True
    subscription.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return _subscription_json(subscription)
