"""Tenant-scoped profiles, driver reports, strikes, blacklists and permanent bans."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.authentication.dependencies import current_user
from app.config import settings
from app.db import get_db
from app.domain.plans import canonical_plan
from app.models import (
    BanIdentity,
    BlacklistEvent,
    ClientReportChallenge,
    DriverReport,
    DriverStrike,
    FleetDriver,
    InPortalNotification,
    ManualCargo,
    Organization,
    PermanentBan,
    PlatformAuditLog,
    Shipment,
    StrikeChallenge,
    User,
)
from app.services.integrations.identity import identity_fingerprint
from app.services.integrations.sms import SMSNotConfigured, SMSProviderError, send_sms

router = APIRouter(tags=["enforcement and profiles"])
COMPANY_ROLES = {
    "organization_owner",
    "organization_admin",
    "organization_manager",
    "organization_staff",
    "cargo_owner",
}
COMPANY_ADMIN_ROLES = {"organization_admin"}
COMPANY_OWNER_ROLES = {"organization_owner"}
COMPANY_VIEW_ROLES = COMPANY_ADMIN_ROLES | COMPANY_OWNER_ROLES
ACTIVE_SHIPMENT_STATUSES = {
    "accepted",
    "heading_to_pickup",
    "loaded",
    "in_transit",
    "delivered",
}


def _platform_owner(user: User) -> bool:
    email = settings.PLATFORM_OWNER_EMAIL.strip().lower()
    return bool(email and user.role == "platform_owner" and user.email.lower() == email)


def _company_org(user: User) -> str:
    if user.role not in COMPANY_ROLES or not user.organization_id:
        raise HTTPException(403, "Company account access required.")
    return user.organization_id


def _assigned_driver_ids(user: User):
    driver_users = select(User.id).where(
        User.organization_id == user.organization_id,
        User.role == "driver",
        User.assigned_admin_user_id == user.id,
    )
    return select(FleetDriver.id).join(
        User,
        (User.organization_id == FleetDriver.organization_id)
        & (func.lower(User.email) == func.lower(FleetDriver.email)),
    ).where(User.id.in_(driver_users))


def _clean_company_profile(profile: dict | None) -> dict:
    private_keys = {"gstin", "cin", "pan", "aadhaar", "aadhaar_number", "pan_number"}
    return {
        key: value
        for key, value in (profile or {}).items()
        if key.casefold() not in private_keys and not key.casefold().endswith("_fingerprint")
    }


def _user_profile(user: User, viewer: User, strikes: int | None = None) -> dict:
    result = {
        "id": user.id,
        "name": user.name,
        "role": user.role,
        "organization_id": user.organization_id,
        "organization_name": user.organization_name,
        "blacklisted": user.blacklisted,
        "banned": user.banned,
        "created_at": user.created_at.isoformat(),
    }
    if user.id == viewer.id:
        result.update(
            email=user.email,
            phone=user.phone,
            phone_verified=user.phone_verified,
            tier=canonical_plan(user.tier),
        )
    if strikes is not None:
        result["active_strikes"] = strikes
    return result


async def _driver_for_user(user: User, db: AsyncSession) -> FleetDriver:
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "Driver account required.")
    driver = await db.scalar(
        select(FleetDriver).where(
            FleetDriver.email == user.email.lower(),
            FleetDriver.organization_id == user.organization_id,
        )
    )
    if not driver:
        raise HTTPException(404, "No company driver profile is linked to this account.")
    return driver


async def _notify(
    db: AsyncSession,
    recipient_id: str,
    organization_id: str | None,
    kind: str,
    title: str,
    message: str,
    payload: dict,
) -> None:
    db.add(
        InPortalNotification(
            recipient_user_id=recipient_id,
            organization_id=organization_id,
            kind=kind,
            title=title,
            message=message,
            payload=payload,
        )
    )


async def _audit(
    db: AsyncSession,
    actor: User,
    action: str,
    entity_type: str,
    entity_id: str,
    organization_id: str | None,
    details: dict | None = None,
) -> None:
    db.add(
        PlatformAuditLog(
            actor_user_id=actor.id,
            organization_id=organization_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
    )


def _fingerprint(kind: str, value: str) -> str:
    try:
        return identity_fingerprint(kind, value)
    except ValueError as exc:
        raise HTTPException(503, "Identity-based ban protections are not configured.") from exc


async def _store_ban_identities(
    db: AsyncSession,
    target_type: str,
    target_id: str,
    identities: list[tuple[str, str]],
    precomputed: list[dict[str, str]] | None = None,
) -> list[str]:
    stored: list[str] = []
    seen: set[str] = set()
    rows = [(kind, _fingerprint(kind, value)) for kind, value in identities if value]
    rows.extend(
        (item["type"], item["fingerprint"])
        for item in (precomputed or [])
        if isinstance(item.get("type"), str)
        and isinstance(item.get("fingerprint"), str)
    )
    for kind, fingerprint in rows:
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        stored.append(f"{kind}:{fingerprint}")
        exists = await db.scalar(
            select(BanIdentity.id).where(BanIdentity.fingerprint == fingerprint)
        )
        if not exists:
            db.add(
                BanIdentity(
                    identity_type=kind,
                    fingerprint=fingerprint,
                    target_type=target_type,
                    target_id=target_id,
                )
            )
    return stored


async def _send_ban_sms(db: AsyncSession, ban: PermanentBan, phone: str | None) -> None:
    if not phone or ban.target_type != "driver":
        ban.sms_status = "not_applicable"
        await db.commit()
        return
    if not settings.BAN_SMS_ENABLED:
        ban.sms_status = "disabled"
        await db.commit()
        return
    if settings.effective_sms_provider != "textbee":
        ban.sms_status = "not_configured"
        ban.sms_error = "TextBee is not the selected SMS provider."
        await db.commit()
        return
    try:
        await send_sms(phone, "Your driver account has been permanently banned. Contact your company administrator.")
    except (SMSNotConfigured, SMSProviderError) as exc:
        ban.sms_status = "failed"
        ban.sms_error = str(exc)
    else:
        ban.sms_status = "accepted"
        ban.sms_error = None
    await db.commit()


async def _ban_driver(
    db: AsyncSession,
    actor: User,
    driver: FleetDriver,
    reason: str,
) -> PermanentBan:
    existing = await db.scalar(
        select(PermanentBan.id).where(
            PermanentBan.target_type == "driver",
            PermanentBan.target_id == driver.id,
        )
    )
    if existing or driver.banned:
        raise HTTPException(409, "This driver is already permanently banned.")
    driver.banned = True
    driver.banned_at = datetime.now(timezone.utc)
    driver.ban_reason = reason
    account = await db.scalar(
        select(User).where(
            User.organization_id == driver.organization_id,
            func.lower(User.email) == driver.email.lower(),
        ).with_for_update()
    )
    identities: list[tuple[str, str]] = [("driver_account_id", driver.id)]
    precomputed: list[dict[str, str]] = []
    if driver.license_fingerprint:
        precomputed.append({"type": "license", "fingerprint": driver.license_fingerprint})
    if account:
        account.banned = True
        account.banned_at = driver.banned_at
        account.ban_reason = reason
        identities.extend([("account_id", account.id), ("email", account.email)])
        if account.phone:
            identities.append(("phone", account.phone))
        precomputed.extend(account.identity_fingerprints or [])
    fingerprints = await _store_ban_identities(db, "driver", driver.id, identities, precomputed)
    ban = PermanentBan(
        target_type="driver",
        target_id=driver.id,
        organization_id=driver.organization_id,
        reason=reason,
        actor_user_id=actor.id,
        identity_fingerprints=fingerprints,
        sms_status="pending" if account and account.phone else "not_applicable",
    )
    db.add(ban)
    await _audit(db, actor, "driver_permanently_banned", "driver", driver.id, driver.organization_id)
    if account:
        await _notify(
            db,
            account.id,
            driver.organization_id,
            "permanent_ban",
            "Permanent driver ban",
            "Your driver account has been permanently banned.",
            {"reason": reason},
        )
    await db.flush()
    return ban


async def _apply_report_strike(
    db: AsyncSession,
    actor: User,
    report: DriverReport,
    driver: FleetDriver,
    reason: str,
    now: datetime,
) -> tuple[DriverStrike, int, PermanentBan | None, User | None]:
    strike = await db.scalar(
        select(DriverStrike).where(DriverStrike.report_id == report.id).with_for_update()
    )
    if strike:
        strike.active = True
        strike.reason = reason
        strike.created_by_user_id = actor.id
        strike.created_at = now
        strike.challenge_expires_at = now + timedelta(hours=24)
        strike.removed_by_user_id = None
        strike.removed_at = None
        strike.removal_reason = None
    else:
        strike = DriverStrike(
            driver_id=driver.id,
            organization_id=driver.organization_id,
            report_id=report.id,
            reason=reason,
            created_by_user_id=actor.id,
            created_at=now,
            challenge_expires_at=now + timedelta(hours=24),
        )
        db.add(strike)
    await db.flush()
    active_count = await db.scalar(
        select(func.count(DriverStrike.id)).where(
            DriverStrike.driver_id == driver.id,
            DriverStrike.active.is_(True),
        )
    ) or 0
    driver_user = await db.scalar(select(User).where(
        User.organization_id == driver.organization_id,
        func.lower(User.email) == driver.email.lower(),
    ))
    if driver_user:
        await _notify(
            db,
            driver_user.id,
            driver.organization_id,
            "driver_strike",
            "A driver strike was recorded",
            f"A company review recorded a strike: {reason}",
            {"strike_id": strike.id, "report_id": report.id, "active_strikes": active_count},
        )
    ban = None
    if active_count >= 5 and not driver.banned:
        ban = await _ban_driver(
            db,
            actor,
            driver,
            "Permanent ban triggered by five active driver strikes.",
        )
    return strike, active_count, ban, driver_user


class ReasonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=5, max_length=2000)

    @field_validator("reason")
    @classmethod
    def require_nonblank_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("A reason of at least five non-space characters is required.")
        return value


class ReportInput(ReasonInput):
    shipment_id: UUID


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["accept", "reject"]
    note: str = Field(min_length=3, max_length=2000)

    @field_validator("note")
    @classmethod
    def require_written_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("A written review reason of at least three non-space characters is required.")
        return value


class ChallengeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notification_id: UUID
    explanation: str = Field(min_length=10, max_length=4000)

    @field_validator("explanation")
    @classmethod
    def require_written_explanation(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("A written explanation of at least ten non-space characters is required.")
        return value


class ClientReportChallengeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    explanation: str = Field(min_length=10, max_length=4000)

    @field_validator("explanation")
    @classmethod
    def require_written_explanation(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("A written explanation of at least ten non-space characters is required.")
        return value


class ChallengeReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["accept", "reject"]
    note: str = Field(min_length=3, max_length=2000)

    @field_validator("note")
    @classmethod
    def require_review_note(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("A review note of at least three non-space characters is required.")
        return value


class OwnerReportReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["strike", "no_strike"]
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("note")
    @classmethod
    def normalize_written_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if normalized and len(normalized) < 3:
            raise ValueError("A written review reason must contain at least three non-space characters.")
        return normalized or None


class OwnerChallengeReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["accept", "reject"]
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("note")
    @classmethod
    def normalize_review_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if normalized and len(normalized) < 3:
            raise ValueError("A review note must contain at least three non-space characters.")
        return normalized or None


class BlacklistInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["blacklist", "reinstate"]
    reason: str | None = Field(default=None, max_length=2000)


class BanInput(ReasonInput):
    pass


@router.get("/profiles/me")
async def my_profile(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    strikes = None
    if user.role == "driver":
        driver = await _driver_for_user(user, db)
        strikes = await db.scalar(
            select(func.count(DriverStrike.id)).where(
                DriverStrike.driver_id == driver.id,
                DriverStrike.active.is_(True),
            )
        ) or 0
    result = _user_profile(user, user, strikes)
    if user.role == "organization_admin":
        identity_types = {
            item.get("type") for item in (user.identity_fingerprints or [])
            if isinstance(item, dict)
        }
        result["identity_reuse_protected"] = {"aadhaar", "pan"}.issubset(identity_types)
    if user.role == "driver":
        driver = await _driver_for_user(user, db)
        result["blacklisted"] = driver.blacklisted
        result["banned"] = driver.banned
    return result


@router.get("/profiles")
async def accessible_profiles(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if _platform_owner(user):
        users = (await db.scalars(select(User).order_by(User.created_at.desc()))).all()
    elif user.role in COMPANY_OWNER_ROLES:
        org_id = _company_org(user)
        users = (await db.scalars(select(User).where(User.organization_id == org_id).order_by(User.name))).all()
    elif user.role in COMPANY_ADMIN_ROLES:
        org_id = _company_org(user)
        assigned_users = (await db.scalars(select(User).where(
            User.organization_id == org_id,
            User.role == "driver",
            User.assigned_admin_user_id == user.id,
        ).order_by(User.name))).all()
        users = [user, *assigned_users]
    else:
        users = [user]
    result = []
    for target in users:
        count = None
        if target.role == "driver" and (
            _platform_owner(user)
            or user.organization_id == target.organization_id and user.role in COMPANY_VIEW_ROLES
            or user.id == target.id
        ):
            driver = await db.scalar(
                select(FleetDriver).where(
                    FleetDriver.organization_id == target.organization_id,
                    func.lower(FleetDriver.email) == target.email.lower(),
                )
            )
            if driver:
                count = await db.scalar(
                    select(func.count(DriverStrike.id)).where(
                        DriverStrike.driver_id == driver.id,
                        DriverStrike.active.is_(True),
                    )
                ) or 0
        result.append(_user_profile(target, user, count))
        if target.role == "driver" and target.organization_id:
            profile = await db.scalar(select(FleetDriver).where(
                FleetDriver.organization_id == target.organization_id,
                func.lower(FleetDriver.email) == target.email.lower(),
            ))
            if profile:
                result[-1]["driver_id"] = profile.id
                result[-1]["blacklisted"] = profile.blacklisted or target.blacklisted
                result[-1]["banned"] = profile.banned or target.banned
    return result


@router.get("/profiles/{user_id}")
async def get_profile(user_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    try:
        UUID(user_id)
    except ValueError as exc:
        raise HTTPException(404, "Profile not found.") from exc
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Profile not found.")
    allowed = _platform_owner(user) or user.id == target.id
    driver: FleetDriver | None = None
    if target.role == "driver" and target.organization_id:
        driver = await db.scalar(
            select(FleetDriver).where(
                FleetDriver.organization_id == target.organization_id,
                func.lower(FleetDriver.email) == target.email.lower(),
            )
        )
    if user.role in COMPANY_OWNER_ROLES and user.organization_id == target.organization_id:
        allowed = True
    if user.role in COMPANY_ADMIN_ROLES and target.role == "driver" and user.organization_id == target.organization_id:
        allowed = target.assigned_admin_user_id == user.id
    if user.role == "client" and not allowed and driver:
        cargo_ids = set((await db.scalars(
            select(ManualCargo.id).where(ManualCargo.owner_id == user.id)
        )).all())
        shipments = (await db.scalars(select(Shipment).where(
            Shipment.status.in_(ACTIVE_SHIPMENT_STATUSES)
        ))).all()
        allowed = any(
            shipment.assigned_driver_id == driver.id
            and bool(cargo_ids.intersection(shipment.candidate.get("member_ids") or [shipment.candidate_id]))
            for shipment in shipments
        )
    if user.role == "client" and not allowed and target.role in COMPANY_ROLES:
        cargo_ids = set((await db.scalars(
            select(ManualCargo.id).where(ManualCargo.owner_id == user.id)
        )).all())
        shipments = (await db.scalars(select(Shipment).where(
            Shipment.user_id == target.id,
            Shipment.status.in_(ACTIVE_SHIPMENT_STATUSES),
        ))).all()
        allowed = any(
            cargo_ids.intersection(shipment.candidate.get("member_ids") or [shipment.candidate_id])
            for shipment in shipments
        )
    if not allowed:
        raise HTTPException(404, "Profile not found.")
    count = None
    if driver and (
        user.id == target.id
        or _platform_owner(user)
        or user.role in COMPANY_VIEW_ROLES and user.organization_id == target.organization_id
    ):
        count = await db.scalar(
            select(func.count(DriverStrike.id)).where(
                DriverStrike.driver_id == driver.id,
                DriverStrike.active.is_(True),
            )
        ) or 0
    result = _user_profile(target, user, count)
    if driver:
        result["driver_id"] = driver.id
        result["blacklisted"] = driver.blacklisted or target.blacklisted
        result["banned"] = driver.banned or target.banned
    if user.id == target.id and driver:
        result["license"] = None
        result["verification_status"] = driver.verification_status
    return result


@router.get("/profiles/drivers/{driver_id}")
async def get_driver_profile(driver_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    try:
        UUID(driver_id)
    except ValueError as exc:
        raise HTTPException(404, "Driver profile not found.") from exc
    driver = await db.get(FleetDriver, driver_id)
    if not driver:
        raise HTTPException(404, "Driver profile not found.")
    allowed = _platform_owner(user) or (
        user.role == "organization_owner" and user.organization_id == driver.organization_id
    )
    if user.role == "organization_admin" and user.organization_id == driver.organization_id:
        allowed = await db.scalar(select(User.id).where(
            User.organization_id == driver.organization_id,
            User.role == "driver",
            User.assigned_admin_user_id == user.id,
            func.lower(User.email) == driver.email.lower(),
        )) is not None
    if user.role == "client" and not allowed:
        cargo_ids = set((await db.scalars(
            select(ManualCargo.id).where(ManualCargo.owner_id == user.id)
        )).all())
        shipments = (await db.scalars(select(Shipment).where(
            Shipment.assigned_driver_id == driver.id,
            Shipment.status.in_(ACTIVE_SHIPMENT_STATUSES),
        ))).all()
        allowed = any(
            cargo_ids.intersection(shipment.candidate.get("member_ids") or [shipment.candidate_id])
            for shipment in shipments
        )
    if user.role == "driver" and user.organization_id == driver.organization_id:
        allowed = await db.scalar(select(User.id).where(
            User.id == user.id,
            func.lower(User.email) == driver.email.lower(),
        )) is not None
    if not allowed:
        raise HTTPException(404, "Driver profile not found.")
    active_strikes = None
    if user.role == "driver" or _platform_owner(user) or user.role in COMPANY_VIEW_ROLES and user.organization_id == driver.organization_id:
        active_strikes = await db.scalar(select(func.count(DriverStrike.id)).where(
            DriverStrike.driver_id == driver.id,
            DriverStrike.active.is_(True),
        )) or 0
    return {
        "id": driver.id,
        "name": driver.name,
        "role": "driver",
        "organization_id": driver.organization_id,
        "verification_status": driver.verification_status,
        "blacklisted": driver.blacklisted,
        "banned": driver.banned,
        "active_strikes": active_strikes,
        "created_at": driver.created_at.isoformat(),
    }


@router.get("/profiles/companies/{organization_id}")
async def get_company_profile(
    organization_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        UUID(organization_id)
    except ValueError as exc:
        raise HTTPException(404, "Company profile not found.") from exc
    organization = await db.get(Organization, organization_id)
    if not organization:
        raise HTTPException(404, "Company profile not found.")
    allowed = _platform_owner(user) or user.organization_id == organization.id
    if user.role == "client" and not allowed:
        cargo_ids = set((await db.scalars(
            select(ManualCargo.id).where(ManualCargo.owner_id == user.id)
        )).all())
        accepted = (await db.scalars(
            select(Shipment).join(User, Shipment.user_id == User.id).where(
                User.organization_id == organization.id,
                Shipment.status.in_(ACTIVE_SHIPMENT_STATUSES),
            )
        )).all()
        allowed = any(
            cargo_ids.intersection(shipment.candidate.get("member_ids") or [shipment.candidate_id])
            for shipment in accepted
        )
    if not allowed:
        raise HTTPException(404, "Company profile not found.")
    return {
        "id": organization.id,
        "name": organization.name,
        "status": organization.status,
        "created_at": organization.created_at.isoformat(),
        "profile": _clean_company_profile(organization.profile),
    }


@router.get("/profiles/company")
async def own_company_profile(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if _platform_owner(user):
        raise HTTPException(400, "Use the platform company profile list.")
    organization_id = _company_org(user)
    organization = await db.get(Organization, organization_id)
    if not organization:
        raise HTTPException(404, "Company profile not found.")
    return {
        "id": organization.id,
        "name": organization.name,
        "status": organization.status,
        "banned": organization.banned,
        "created_at": organization.created_at.isoformat(),
        "profile": _clean_company_profile(organization.profile),
    }


@router.get("/reportable-shipments")
async def reportable_shipments(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(403, "Client account required.")
    cargo_ids = set((await db.scalars(
        select(ManualCargo.id).where(ManualCargo.owner_id == user.id)
    )).all())
    shipments = (await db.scalars(select(Shipment).where(
        Shipment.status.in_(ACTIVE_SHIPMENT_STATUSES),
        Shipment.assigned_driver_id.is_not(None),
    ).order_by(Shipment.created_at.desc()))).all()
    result = []
    for shipment in shipments:
        members = shipment.candidate.get("member_ids") or [shipment.candidate_id]
        if not cargo_ids.intersection(members):
            continue
        driver = await db.get(FleetDriver, shipment.assigned_driver_id)
        if not driver:
            continue
        if await db.scalar(select(DriverReport.id).where(
            DriverReport.client_user_id == user.id,
            DriverReport.shipment_id == shipment.id,
        )):
            continue
        result.append({
            "shipment_id": shipment.id,
            "shipment_status": shipment.status,
            "driver_id": driver.id,
            "driver_name": driver.name,
            "company_id": driver.organization_id,
            "driver_user_id": await db.scalar(select(User.id).where(
                User.organization_id == driver.organization_id,
                func.lower(User.email) == driver.email.lower(),
            )),
            "company_owner_user_id": shipment.user_id,
        })
    return result


@router.get("/client/accepted-companies")
async def accepted_companies(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(403, "Client account required.")
    cargo_ids = set((await db.scalars(
        select(ManualCargo.id).where(ManualCargo.owner_id == user.id)
    )).all())
    shipments = (await db.scalars(select(Shipment).where(
        Shipment.status.in_(ACTIVE_SHIPMENT_STATUSES)
    ).order_by(Shipment.created_at.desc()))).all()
    company_ids = set()
    for shipment in shipments:
        if not cargo_ids.intersection(shipment.candidate.get("member_ids") or [shipment.candidate_id]):
            continue
        owner = await db.get(User, shipment.user_id)
        if owner and owner.organization_id:
            company_ids.add(owner.organization_id)
    companies = (await db.scalars(
        select(Organization).where(Organization.id.in_(company_ids)).order_by(Organization.name)
    )).all() if company_ids else []
    return [{
        "id": item.id,
        "name": item.name,
        "status": item.status,
    } for item in companies]


@router.post("/reports", status_code=201)
async def submit_driver_report(
    payload: ReportInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(403, "Only clients can report a driver.")
    shipment = await db.scalar(select(Shipment).where(
        Shipment.id == str(payload.shipment_id),
        Shipment.status.in_(ACTIVE_SHIPMENT_STATUSES),
        Shipment.assigned_driver_id.is_not(None),
    ).with_for_update())
    if not shipment:
        raise HTTPException(404, "Accepted shipment with an assigned driver not found.")
    cargo_ids = set((await db.scalars(
        select(ManualCargo.id).where(ManualCargo.owner_id == user.id)
    )).all())
    members = shipment.candidate.get("member_ids") or [shipment.candidate_id]
    if not cargo_ids.intersection(members):
        raise HTTPException(404, "Accepted shipment not found for this client.")
    driver = await db.get(FleetDriver, shipment.assigned_driver_id)
    owner = await db.get(User, shipment.user_id)
    if not driver or not owner or (owner.organization_id or owner.id) != driver.organization_id:
        raise HTTPException(409, "Shipment driver assignment could not be verified.")
    if driver.banned:
        raise HTTPException(409, "This driver is permanently banned.")
    existing = await db.scalar(select(DriverReport.id).where(
        DriverReport.client_user_id == user.id,
        DriverReport.shipment_id == shipment.id,
    ))
    if existing:
        raise HTTPException(409, "You have already submitted a report for this shipment.")
    report = DriverReport(
        shipment_id=shipment.id,
        client_user_id=user.id,
        driver_id=driver.id,
        organization_id=driver.organization_id,
        reason=payload.reason.strip(),
    )
    db.add(report)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "You have already submitted a report for this shipment.") from exc
    driver_user = await db.scalar(select(User).where(
        User.organization_id == driver.organization_id,
        func.lower(User.email) == driver.email.lower(),
    ))
    reviewers: dict[str, User] = {}
    if driver_user and driver_user.assigned_admin_user_id:
        assigned_admin = await db.scalar(select(User).where(
            User.id == driver_user.assigned_admin_user_id,
            User.organization_id == driver.organization_id,
            User.role == "organization_admin",
            User.banned.is_(False),
            User.blacklisted.is_(False),
        ))
        if assigned_admin:
            reviewers[assigned_admin.id] = assigned_admin
    elif not driver_user or not driver_user.assigned_admin_user_id:
        unassigned_admins = (await db.scalars(select(User).where(
            User.organization_id == driver.organization_id,
            User.role == "organization_admin",
            User.banned.is_(False),
            User.blacklisted.is_(False),
        ))).all()
        reviewers.update({item.id: item for item in unassigned_admins})
    organization = await db.get(Organization, driver.organization_id)
    if organization:
        company_owner = await db.get(User, organization.owner_user_id)
        if company_owner and not company_owner.banned and not company_owner.blacklisted:
            reviewers[company_owner.id] = company_owner
    for reviewer in reviewers.values():
        await _notify(
            db, reviewer.id, driver.organization_id, "driver_report",
            "Driver report awaiting review",
            "A client submitted a report about a driver in your company.",
            {"report_id": report.id},
        )
    await _audit(db, user, "driver_report_submitted", "driver_report", report.id, driver.organization_id)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "You have already submitted a report for this shipment.") from exc
    return {"id": report.id, "status": report.status, "created_at": report.created_at.isoformat()}


@router.get("/reports")
async def list_driver_reports(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    statement = select(DriverReport).order_by(DriverReport.created_at.desc())
    if _platform_owner(user):
        pass
    elif user.role == "client":
        statement = statement.where(DriverReport.client_user_id == user.id)
    elif user.role == "organization_admin" and user.organization_id:
        statement = statement.where(
            DriverReport.organization_id == user.organization_id,
            DriverReport.driver_id.in_(_assigned_driver_ids(user)),
        )
    elif user.role == "organization_owner" and user.organization_id:
        statement = statement.where(DriverReport.organization_id == user.organization_id)
    else:
        raise HTTPException(403, "Driver report access required.")
    reports = (await db.scalars(statement.limit(200))).all()
    report_ids = [item.id for item in reports]
    driver_ids = list({item.driver_id for item in reports})
    drivers = (await db.scalars(select(FleetDriver).where(FleetDriver.id.in_(driver_ids)))).all() if driver_ids else []
    drivers_by_id = {item.id: item for item in drivers}
    client_challenges = {}
    if report_ids and user.role in {"client", "organization_owner"}:
        challenges = (await db.scalars(select(ClientReportChallenge).where(
            ClientReportChallenge.report_id.in_(report_ids),
        ))).all()
        client_challenges = {item.report_id: item for item in challenges}
    result = []
    for report in reports:
        visible_reason = user.role != "client" or report.client_user_id == user.id
        challenge = client_challenges.get(report.id)
        result.append({
            "id": report.id,
            "shipment_id": report.shipment_id,
            "driver_id": report.driver_id,
            "driver_name": drivers_by_id[report.driver_id].name if report.driver_id in drivers_by_id else None,
            "organization_id": report.organization_id,
            "reason": report.reason if visible_reason else None,
            "status": report.status,
            "review_note": report.review_note,
            "resolver_role": report.resolver_role,
            "created_at": report.created_at.isoformat(),
            "reviewed_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
            "client_challenge": {
                "id": challenge.id,
                "explanation": challenge.explanation,
                "status": challenge.status,
                "review_note": challenge.review_note,
                "created_at": challenge.created_at.isoformat(),
                "reviewed_at": challenge.reviewed_at.isoformat() if challenge.reviewed_at else None,
            } if challenge else None,
        })
    return result


@router.post("/reports/{report_id}/review")
async def review_driver_report(
    report_id: str,
    payload: ReviewInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "organization_admin":
        raise HTTPException(403, "Only a company administrator can review driver reports.")
    try:
        UUID(report_id)
    except ValueError as exc:
        raise HTTPException(404, "Driver report not found.") from exc
    report = await db.scalar(select(DriverReport).where(
        DriverReport.id == report_id
    ).with_for_update())
    if not report:
        raise HTTPException(404, "Driver report not found.")
    if user.organization_id != report.organization_id:
        raise HTTPException(403, "Only the relevant company administrator can review this report.")
    if report.status != "pending":
        raise HTTPException(409, "This report has already been reviewed.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.id == report.driver_id,
        FleetDriver.organization_id == report.organization_id,
    ).with_for_update())
    if not driver:
        raise HTTPException(404, "Reported driver was not found in your company.")
    driver_user = await db.scalar(select(User).where(
        User.organization_id == driver.organization_id,
        func.lower(User.email) == driver.email.lower(),
    ))
    if not driver_user or driver_user.assigned_admin_user_id != user.id:
        raise HTTPException(404, "Driver report not found.")
    now = datetime.now(timezone.utc)
    report.status = "resolved_admin_strike" if payload.decision == "accept" else "resolved_admin_no_strike"
    report.resolver_role = "organization_admin"
    report.reviewed_by_user_id = user.id
    report.reviewed_at = now
    report.review_note = payload.note
    ban: PermanentBan | None = None
    active_count: int | None = None
    if payload.decision == "accept":
        strike, active_count, ban, driver_user = await _apply_report_strike(
            db, user, report, driver, payload.note, now
        )
    await _notify(
        db, report.client_user_id, report.organization_id, "driver_report_review",
        "Driver report reviewed",
        f"Your driver report was {report.status}.",
        {"report_id": report.id, "shipment_id": report.shipment_id, "status": report.status},
    )
    organization = await db.get(Organization, report.organization_id)
    if organization:
        await _notify(
            db, organization.owner_user_id, organization.id, "driver_report_reviewed",
            "Company Admin reviewed a Driver report",
            "A Driver report was resolved by a Company Admin and is available for Company Owner review.",
            {"report_id": report.id, "status": report.status},
        )
    await _audit(
        db, user, f"driver_report_{report.status}", "driver_report", report.id,
        report.organization_id, {"note": report.review_note},
    )
    await db.commit()
    if ban:
        await _send_ban_sms(db, ban, driver_user.phone if driver_user else None)
    return {
        "id": report.id,
        "status": report.status,
        "strike_count": active_count,
        "permanently_banned": bool(ban),
        "sms_status": ban.sms_status if ban else None,
    }


@router.post("/reports/{report_id}/challenge", status_code=201)
async def challenge_no_strike_report(
    report_id: str,
    payload: ClientReportChallengeInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(403, "Only the reporting client can challenge a no-strike decision.")
    try:
        UUID(report_id)
    except ValueError as exc:
        raise HTTPException(404, "Driver report not found.") from exc
    report = await db.scalar(select(DriverReport).where(
        DriverReport.id == report_id,
        DriverReport.client_user_id == user.id,
    ).with_for_update())
    if not report:
        raise HTTPException(404, "Driver report not found.")
    if report.status != "resolved_admin_no_strike" or report.resolver_role != "organization_admin":
        raise HTTPException(409, "Only an Admin's no-strike decision can be challenged.")
    if await db.scalar(select(ClientReportChallenge.id).where(
        ClientReportChallenge.report_id == report.id,
    )):
        raise HTTPException(409, "This report already has a client challenge.")
    challenge = ClientReportChallenge(
        report_id=report.id,
        client_user_id=user.id,
        explanation=payload.explanation,
    )
    db.add(challenge)
    report.status = "owner_review_pending"
    report.resolver_role = None
    organization = await db.get(Organization, report.organization_id)
    if not organization:
        raise HTTPException(409, "The report's company no longer exists.")
    await _notify(
        db,
        organization.owner_user_id,
        organization.id,
        "client_report_challenge",
        "Client challenged a no-strike decision",
        "A client submitted a written challenge for Company Owner review.",
        {"report_id": report.id, "challenge_id": challenge.id},
    )
    await _audit(
        db,
        user,
        "client_report_challenge_submitted",
        "client_report_challenge",
        challenge.id,
        organization.id,
        {"report_id": report.id},
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "This report already has a client challenge.") from exc
    return {"id": challenge.id, "report_id": report.id, "status": challenge.status}


@router.post("/company/owner/reports/{report_id}/review")
async def owner_review_driver_report(
    report_id: str,
    payload: OwnerReportReviewInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "organization_owner" or not user.organization_id:
        raise HTTPException(403, "Company-owner access required.")
    organization = await db.scalar(select(Organization).where(
        Organization.id == user.organization_id,
        Organization.owner_user_id == user.id,
    ))
    if not organization:
        raise HTTPException(403, "Company-owner access required.")
    if payload.decision == "no_strike" and not payload.note:
        raise HTTPException(422, "A written reason is required when the Company Owner decides on no strike.")
    try:
        UUID(report_id)
    except ValueError as exc:
        raise HTTPException(404, "Driver report not found.") from exc
    report = await db.scalar(select(DriverReport).where(
        DriverReport.id == report_id,
        DriverReport.organization_id == organization.id,
    ).with_for_update())
    if not report:
        raise HTTPException(404, "Driver report not found.")
    if report.status.startswith("resolved_owner_"):
        raise HTTPException(409, "This report has already been resolved by the Company Owner.")
    if report.status not in {
        "pending",
        "resolved_admin_strike",
        "resolved_admin_no_strike",
        "owner_review_pending",
    }:
        raise HTTPException(409, "This report cannot be reviewed in its current state.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.id == report.driver_id,
        FleetDriver.organization_id == organization.id,
    ).with_for_update())
    if not driver:
        raise HTTPException(404, "Reported driver was not found in your company.")
    now = datetime.now(timezone.utc)
    ban: PermanentBan | None = None
    active_count: int | None = None
    driver_user: User | None = None
    existing_strike = await db.scalar(select(DriverStrike).where(
        DriverStrike.report_id == report.id,
    ).with_for_update())
    if payload.decision == "strike":
        _strike, active_count, ban, driver_user = await _apply_report_strike(
            db, user, report, driver, payload.note or report.reason, now
        )
    else:
        if existing_strike and existing_strike.active:
            existing_strike.active = False
            existing_strike.removed_by_user_id = user.id
            existing_strike.removed_at = now
            existing_strike.removal_reason = payload.note
        if existing_strike:
            active_count = await db.scalar(select(func.count(DriverStrike.id)).where(
                DriverStrike.driver_id == driver.id,
                DriverStrike.active.is_(True),
            )) or 0
        driver_user = await db.scalar(select(User).where(
            User.organization_id == driver.organization_id,
            func.lower(User.email) == driver.email.lower(),
        ))
        if existing_strike and driver_user:
            await _notify(
                db,
                driver_user.id,
                driver.organization_id,
                "driver_strike_removed",
                "A driver strike was removed",
                "The Company Owner removed a strike after reviewing the report.",
                {"strike_id": existing_strike.id, "report_id": report.id, "reason": payload.note},
            )
    report.status = "resolved_owner_strike" if payload.decision == "strike" else "resolved_owner_no_strike"
    report.resolver_role = "organization_owner"
    report.reviewed_by_user_id = user.id
    report.reviewed_at = now
    report.review_note = payload.note
    challenge = await db.scalar(select(ClientReportChallenge).where(
        ClientReportChallenge.report_id == report.id,
    ).with_for_update())
    if challenge and challenge.status == "pending":
        challenge.status = "accepted" if payload.decision == "strike" else "rejected"
        challenge.reviewed_by_user_id = user.id
        challenge.reviewed_at = now
        challenge.review_note = payload.note
    await _notify(
        db,
        report.client_user_id,
        organization.id,
        "driver_report_review",
        "Company Owner reviewed the driver report",
        f"The report was resolved by the Company Owner: {report.status}.",
        {"report_id": report.id, "status": report.status, "decision": payload.decision},
    )
    await _audit(
        db,
        user,
        f"driver_report_{report.status}",
        "driver_report",
        report.id,
        organization.id,
        {"note": payload.note},
    )
    await db.commit()
    if ban:
        await _send_ban_sms(db, ban, driver_user.phone if driver_user else None)
    return {
        "id": report.id,
        "status": report.status,
        "strike_count": active_count,
        "permanently_banned": bool(ban),
        "sms_status": ban.sms_status if ban else None,
    }


@router.get("/strikes")
async def list_strikes(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    statement = select(DriverStrike).order_by(DriverStrike.created_at.desc())
    if user.role == "driver":
        driver = await _driver_for_user(user, db)
        statement = statement.where(DriverStrike.driver_id == driver.id)
    elif _platform_owner(user):
        pass
    elif user.role == "organization_admin" and user.organization_id:
        statement = statement.where(
            DriverStrike.organization_id == user.organization_id,
            DriverStrike.driver_id.in_(_assigned_driver_ids(user)),
        )
    elif user.role == "organization_owner" and user.organization_id:
        statement = statement.where(DriverStrike.organization_id == user.organization_id)
    else:
        raise HTTPException(403, "Driver strike access required.")
    rows = (await db.scalars(statement.limit(300))).all()
    return [{
        "id": strike.id,
        "driver_id": strike.driver_id,
        "reason": strike.reason,
        "active": strike.active,
        "report_id": strike.report_id,
        "challenge_expires_at": strike.challenge_expires_at.isoformat() if strike.challenge_expires_at else None,
        "created_at": strike.created_at.isoformat(),
        "removed_at": strike.removed_at.isoformat() if strike.removed_at else None,
        "removal_reason": strike.removal_reason,
    } for strike in rows]


@router.get("/strikes/{strike_id}")
async def get_strike(
    strike_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        UUID(strike_id)
    except ValueError as exc:
        raise HTTPException(404, "Strike not found.") from exc
    statement = select(DriverStrike).where(DriverStrike.id == strike_id)
    if user.role == "driver":
        driver = await _driver_for_user(user, db)
        statement = statement.where(DriverStrike.driver_id == driver.id)
    elif user.role == "organization_admin" and user.organization_id:
        statement = statement.where(
            DriverStrike.organization_id == user.organization_id,
            DriverStrike.driver_id.in_(_assigned_driver_ids(user)),
        )
    elif user.role == "organization_owner" and user.organization_id:
        statement = statement.where(DriverStrike.organization_id == user.organization_id)
    elif not _platform_owner(user):
        raise HTTPException(404, "Strike not found.")
    strike = await db.scalar(statement)
    if not strike:
        raise HTTPException(404, "Strike not found.")
    if user.role == "organization_admin":
        driver = await db.get(FleetDriver, strike.driver_id)
        if not driver:
            raise HTTPException(404, "Strike not found.")
        driver_user = await db.scalar(select(User).where(
            User.organization_id == user.organization_id,
            func.lower(User.email) == driver.email.lower(),
        ))
        if not driver_user or driver_user.assigned_admin_user_id != user.id:
            raise HTTPException(404, "Strike not found.")
    report = await db.get(DriverReport, strike.report_id) if strike.report_id else None
    shipment = await db.get(Shipment, report.shipment_id) if report else None
    return {
        "id": strike.id,
        "driver_id": strike.driver_id,
        "organization_id": strike.organization_id,
        "report_id": strike.report_id,
        "reason": strike.reason,
        "client_reason": report.reason if report else None,
        "active": strike.active,
        "created_at": strike.created_at.isoformat(),
        "challenge_expires_at": strike.challenge_expires_at.isoformat() if strike.challenge_expires_at else None,
        "shipment": {
            "id": shipment.id,
            "status": shipment.status,
            "route_name": shipment.route_name,
            "cargo": shipment.candidate.get("title"),
        } if shipment else None,
    }


@router.post("/strikes/{strike_id}/challenge", status_code=201)
async def challenge_strike(
    strike_id: str,
    payload: ChallengeInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "driver":
        raise HTTPException(403, "Only the driver can challenge a strike.")
    try:
        UUID(strike_id)
    except ValueError as exc:
        raise HTTPException(404, "Active strike not found.") from exc
    driver = await _driver_for_user(user, db)
    strike = await db.scalar(select(DriverStrike).where(
        DriverStrike.id == strike_id,
        DriverStrike.driver_id == driver.id,
        DriverStrike.active.is_(True),
    ).with_for_update())
    if not strike:
        raise HTTPException(404, "Active strike not found.")
    now = datetime.now(timezone.utc)
    if not strike.challenge_expires_at or strike.challenge_expires_at <= now:
        raise HTTPException(409, "The 24-hour challenge window for this strike has expired.")
    notification = await db.scalar(select(InPortalNotification).where(
        InPortalNotification.id == str(payload.notification_id),
        InPortalNotification.recipient_user_id == user.id,
        InPortalNotification.kind == "driver_strike",
    ))
    if not notification or (notification.payload or {}).get("strike_id") != strike.id:
        raise HTTPException(404, "The strike notification was not found.")
    existing = await db.scalar(select(StrikeChallenge.id).where(
        StrikeChallenge.strike_id == strike.id,
    ))
    if existing:
        raise HTTPException(409, "A challenge for this strike has already been submitted.")
    challenge = StrikeChallenge(
        strike_id=strike.id,
        driver_user_id=user.id,
        explanation=payload.explanation.strip(),
    )
    db.add(challenge)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "A challenge for this strike is already awaiting review.") from exc
    driver_user = await db.get(User, user.id)
    reviewers: dict[str, User] = {}
    if driver_user and driver_user.assigned_admin_user_id:
        assigned_admin = await db.scalar(select(User).where(
            User.id == driver_user.assigned_admin_user_id,
            User.organization_id == driver.organization_id,
            User.role == "organization_admin",
            User.banned.is_(False),
            User.blacklisted.is_(False),
        ))
        if assigned_admin:
            reviewers[assigned_admin.id] = assigned_admin
    organization = await db.get(Organization, driver.organization_id)
    if organization:
        owner = await db.get(User, organization.owner_user_id)
        if owner and not owner.banned and not owner.blacklisted:
            reviewers[owner.id] = owner
    for reviewer in reviewers.values():
        await _notify(
            db, reviewer.id, driver.organization_id, "strike_challenge",
            "Driver strike challenge awaiting review",
            "A driver submitted a written challenge to an active strike.",
            {"challenge_id": challenge.id, "strike_id": strike.id},
        )
    await _audit(db, user, "strike_challenge_submitted", "strike_challenge", challenge.id, driver.organization_id)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "A challenge for this strike is already awaiting review.") from exc
    return {"id": challenge.id, "status": challenge.status}


@router.get("/challenges")
async def list_challenges(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    statement = select(StrikeChallenge).order_by(StrikeChallenge.created_at.desc())
    if user.role == "driver":
        statement = statement.where(StrikeChallenge.driver_user_id == user.id)
    elif _platform_owner(user):
        pass
    elif user.role == "organization_admin" and user.organization_id:
        statement = statement.join(
            DriverStrike, StrikeChallenge.strike_id == DriverStrike.id
        ).where(
            DriverStrike.organization_id == user.organization_id,
            DriverStrike.driver_id.in_(_assigned_driver_ids(user)),
        )
    elif user.role == "organization_owner" and user.organization_id:
        statement = statement.join(
            DriverStrike, StrikeChallenge.strike_id == DriverStrike.id
        ).where(DriverStrike.organization_id == user.organization_id)
    else:
        raise HTTPException(403, "Strike challenge access required.")
    rows = (await db.scalars(statement.limit(200))).all()
    strike_ids = list({row.strike_id for row in rows})
    strikes = (await db.scalars(select(DriverStrike).where(
        DriverStrike.id.in_(strike_ids),
    ))).all() if strike_ids else []
    strikes_by_id = {item.id: item for item in strikes}
    driver_ids = list({item.driver_id for item in strikes})
    drivers = (await db.scalars(select(FleetDriver).where(
        FleetDriver.id.in_(driver_ids),
    ))).all() if driver_ids else []
    drivers_by_id = {item.id: item for item in drivers}
    return [{
        "id": row.id,
        "strike_id": row.strike_id,
        "driver_id": strikes_by_id[row.strike_id].driver_id if row.strike_id in strikes_by_id else None,
        "driver_name": (
            drivers_by_id[strikes_by_id[row.strike_id].driver_id].name
            if row.strike_id in strikes_by_id
            and strikes_by_id[row.strike_id].driver_id in drivers_by_id
            else None
        ),
        "strike_reason": strikes_by_id[row.strike_id].reason if row.strike_id in strikes_by_id else "",
        "strike_active": strikes_by_id[row.strike_id].active if row.strike_id in strikes_by_id else False,
        "explanation": row.explanation,
        "status": row.status,
        "effective_status": (
            "accepted" if row.owner_decision == "accept"
            else "rejected" if row.owner_decision == "reject"
            else row.status
        ),
        "review_note": row.review_note,
        "owner_decision": row.owner_decision,
        "owner_review_note": row.owner_review_note,
        "owner_reviewed_at": row.owner_reviewed_at.isoformat() if row.owner_reviewed_at else None,
        "created_at": row.created_at.isoformat(),
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
    } for row in rows]


@router.post("/challenges/{challenge_id}/review")
async def review_challenge(
    challenge_id: str,
    payload: ChallengeReviewInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "organization_admin" or not user.organization_id:
        raise HTTPException(403, "Company Admin account required.")
    try:
        UUID(challenge_id)
    except ValueError as exc:
        raise HTTPException(404, "Strike challenge not found.") from exc
    challenge = await db.scalar(select(StrikeChallenge).where(
        StrikeChallenge.id == challenge_id
    ).with_for_update())
    if not challenge:
        raise HTTPException(404, "Strike challenge not found.")
    strike = await db.scalar(select(DriverStrike).where(
        DriverStrike.id == challenge.strike_id,
        DriverStrike.organization_id == user.organization_id,
    ).with_for_update())
    if not strike:
        raise HTTPException(404, "Strike challenge not found in your company.")
    driver = await db.get(FleetDriver, strike.driver_id)
    if not driver:
        raise HTTPException(404, "Strike challenge not found in your company.")
    driver_user = await db.scalar(select(User).where(
        User.organization_id == user.organization_id,
        User.role == "driver",
        func.lower(User.email) == driver.email.lower(),
    ))
    if not driver_user or driver_user.assigned_admin_user_id != user.id:
        raise HTTPException(404, "Strike challenge not found in your company.")
    if challenge.status != "pending" or challenge.owner_decision is not None:
        raise HTTPException(409, "This challenge has already been reviewed.")
    now = datetime.now(timezone.utc)
    challenge.status = "accepted" if payload.decision == "accept" else "rejected"
    challenge.reviewed_by_user_id = user.id
    challenge.reviewed_at = now
    challenge.review_note = payload.note.strip()
    if payload.decision == "accept" and strike.active:
        strike.active = False
        strike.removed_by_user_id = user.id
        strike.removed_at = now
        strike.removal_reason = challenge.review_note
    organization = await db.get(Organization, user.organization_id)
    if organization:
        await _notify(
            db, organization.owner_user_id, organization.id, "strike_challenge_admin_reviewed",
            "Company Admin reviewed a Driver strike challenge",
            "A strike challenge was resolved by a Company Admin and is available for Company Owner review.",
            {"challenge_id": challenge.id, "strike_id": strike.id, "status": challenge.status},
        )
    await _notify(
        db, challenge.driver_user_id, strike.organization_id, "strike_challenge_review",
        "Strike challenge reviewed",
        f"Your strike challenge was {'accepted and the strike removed' if payload.decision == 'accept' else 'rejected; the strike remains active'} by the "
        f"{'Company Owner' if user.role == 'organization_owner' else 'Company Admin'}.",
        {"challenge_id": challenge.id, "strike_id": strike.id, "status": challenge.status},
    )
    await _audit(db, user, f"strike_challenge_{challenge.status}", "strike_challenge", challenge.id,
                 strike.organization_id, {"note": challenge.review_note})
    await db.commit()
    return {"id": challenge.id, "status": challenge.status, "strike_active": strike.active}


@router.post("/company/owner/challenges/{challenge_id}/review")
async def owner_review_strike_challenge(
    challenge_id: str,
    payload: OwnerChallengeReviewInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "organization_owner" or not user.organization_id:
        raise HTTPException(403, "Company-owner access required.")
    organization = await db.scalar(select(Organization).where(
        Organization.id == user.organization_id,
        Organization.owner_user_id == user.id,
    ))
    if not organization:
        raise HTTPException(403, "Company-owner access required.")
    if payload.decision == "accept" and not payload.note:
        raise HTTPException(422, "A written reason is required when the Owner removes the strike.")
    try:
        UUID(challenge_id)
    except ValueError as exc:
        raise HTTPException(404, "Strike challenge not found.") from exc
    challenge = await db.scalar(select(StrikeChallenge).where(
        StrikeChallenge.id == challenge_id,
    ).with_for_update())
    if not challenge:
        raise HTTPException(404, "Strike challenge not found.")
    strike = await db.scalar(select(DriverStrike).where(
        DriverStrike.id == challenge.strike_id,
        DriverStrike.organization_id == organization.id,
    ).with_for_update())
    if not strike:
        raise HTTPException(404, "Strike challenge not found in your company.")
    if challenge.owner_decision is not None:
        raise HTTPException(409, "The Company Owner has already issued a final decision.")
    if challenge.status not in {"pending", "accepted", "rejected"}:
        raise HTTPException(409, "This challenge cannot be reviewed in its current state.")

    now = datetime.now(timezone.utc)
    if payload.decision == "accept" and strike.active:
        strike.active = False
        strike.removed_by_user_id = user.id
        strike.removed_at = now
        strike.removal_reason = payload.note
    elif payload.decision == "reject" and not strike.active:
        strike.active = True
        strike.removed_by_user_id = None
        strike.removed_at = None
        strike.removal_reason = None

    challenge.owner_decision = payload.decision
    challenge.owner_review_note = payload.note
    challenge.owner_reviewed_by_user_id = user.id
    challenge.owner_reviewed_at = now
    if strike.report_id:
        report = await db.get(DriverReport, strike.report_id)
        if report:
            report.status = "resolved_owner_no_strike" if payload.decision == "accept" else "resolved_owner_strike"
            report.resolver_role = "organization_owner"
            report.reviewed_by_user_id = user.id
            report.reviewed_at = now
            report.review_note = payload.note
    await _notify(
        db,
        challenge.driver_user_id,
        organization.id,
        "strike_challenge_owner_review",
        "Company Owner issued a final strike-challenge decision",
        "The Company Owner accepted the challenge and removed the strike."
        if payload.decision == "accept"
        else "The Company Owner rejected the challenge; the strike remains active.",
        {"challenge_id": challenge.id, "strike_id": strike.id, "decision": payload.decision},
    )
    await _audit(
        db,
        user,
        "strike_challenge_owner_intervention",
        "strike_challenge",
        challenge.id,
        organization.id,
        {"decision": payload.decision, "note": payload.note},
    )
    await db.commit()
    return {
        "id": challenge.id,
        "admin_status": challenge.status,
        "owner_decision": challenge.owner_decision,
        "strike_active": strike.active,
    }


@router.post("/strikes/{strike_id}/remove")
async def remove_strike(
    strike_id: str,
    payload: ReasonInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role not in {"organization_admin", "organization_owner"}:
        raise HTTPException(403, "Company administrator access required.")
    try:
        UUID(strike_id)
    except ValueError as exc:
        raise HTTPException(404, "Strike not found in your company.") from exc
    strike = await db.scalar(select(DriverStrike).where(
        DriverStrike.id == strike_id,
        DriverStrike.organization_id == user.organization_id,
    ).with_for_update())
    if not strike:
        raise HTTPException(404, "Strike not found in your company.")
    if user.role == "organization_owner":
        organization = await db.scalar(select(Organization).where(
            Organization.id == user.organization_id,
            Organization.owner_user_id == user.id,
        ))
        if not organization:
            raise HTTPException(404, "Strike not found in your company.")
    else:
        driver = await db.get(FleetDriver, strike.driver_id)
        if not driver:
            raise HTTPException(404, "Strike not found in your company.")
        driver_user = await db.scalar(select(User).where(
            User.organization_id == user.organization_id,
            func.lower(User.email) == driver.email.lower(),
        ))
        if not driver_user or driver_user.assigned_admin_user_id != user.id:
            raise HTTPException(404, "Strike not found in your company.")
    if not strike.active:
        raise HTTPException(409, "This strike has already been removed.")
    strike.active = False
    strike.removed_by_user_id = user.id
    strike.removed_at = datetime.now(timezone.utc)
    strike.removal_reason = payload.reason.strip()
    if user.role == "organization_owner" and strike.report_id:
        report = await db.get(DriverReport, strike.report_id)
        if report:
            report.status = "resolved_owner_no_strike"
            report.resolver_role = "organization_owner"
            report.reviewed_by_user_id = user.id
            report.reviewed_at = strike.removed_at
            report.review_note = payload.reason.strip()
    driver = await db.get(FleetDriver, strike.driver_id)
    if driver:
        driver_user = await db.scalar(select(User).where(
            User.organization_id == driver.organization_id,
            func.lower(User.email) == driver.email.lower(),
        ))
        if driver_user:
            await _notify(
                db, driver_user.id, strike.organization_id, "driver_strike_removed",
                "A driver strike was removed",
                f"The {'Company Owner' if user.role == 'organization_owner' else 'Company Admin'} removed an active strike.",
                {"strike_id": strike.id, "reason": strike.removal_reason},
            )
    await _audit(db, user, "driver_strike_removed", "driver_strike", strike.id,
                 strike.organization_id, {"reason": strike.removal_reason})
    await db.commit()
    return {"id": strike.id, "active": False}


@router.post("/blacklists/{target_type}/{target_id}")
async def change_blacklist(
    target_type: Literal["company", "admin", "driver", "client"],
    target_id: str,
    payload: BlacklistInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        UUID(target_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid target ID.") from exc
    is_owner = _platform_owner(user)
    if target_type in {"company", "client"} and not is_owner:
        raise HTTPException(403, "Only the Platform Owner can blacklist companies and clients.")
    if target_type != "company":
        if is_owner:
            pass
        elif user.role == "organization_owner" and target_type in {"admin", "driver"}:
            pass
        elif user.role == "organization_admin" and target_type == "driver":
            pass
        else:
            raise HTTPException(403, "You are not allowed to change this blacklist.")

    org_id: str | None = None
    target: Organization | User | FleetDriver
    driver_user: User | None = None
    if target_type == "company":
        target = await db.scalar(select(Organization).where(
            Organization.id == target_id
        ).with_for_update())
        if not target:
            raise HTTPException(404, "Company not found.")
        org_id = target.id
        current = target.status == "blacklisted"
    elif target_type == "admin":
        target = await db.scalar(select(User).where(User.id == target_id).with_for_update())
        if not target or target.role not in {"organization_admin", "organization_manager", "organization_staff"}:
            raise HTTPException(404, "Company administrator not found.")
        org_id = target.organization_id
        if not is_owner and org_id != user.organization_id:
            raise HTTPException(404, "Company administrator not found.")
        current = target.blacklisted
    elif target_type == "client":
        target = await db.scalar(select(User).where(
            User.id == target_id,
            User.role == "client",
        ).with_for_update())
        if not target:
            raise HTTPException(404, "Client not found.")
        current = target.blacklisted
    else:
        target = await db.scalar(select(FleetDriver).where(
            FleetDriver.id == target_id
        ).with_for_update())
        if not target:
            raise HTTPException(404, "Driver not found.")
        org_id = target.organization_id
        if not is_owner and org_id != user.organization_id:
            raise HTTPException(404, "Driver not found.")
        driver_user = await db.scalar(select(User).where(
            User.organization_id == org_id,
            func.lower(User.email) == target.email.lower(),
        ).with_for_update())
        if (
            user.role == "organization_admin"
            and (not driver_user or driver_user.assigned_admin_user_id != user.id)
        ):
            raise HTTPException(404, "Driver not found.")
        current = target.blacklisted or bool(driver_user and driver_user.blacklisted)

    if payload.action == "blacklist":
        if current:
            raise HTTPException(409, "This entity is already blacklisted.")
        if target.banned:
            raise HTTPException(409, "A permanent ban cannot be changed through the blacklist workflow.")
        if target_type == "company":
            target.blacklist_previous_status = target.status
            target.status = "blacklisted"
        elif target_type == "driver":
            target.blacklisted = True
            target.blacklist_reason = payload.reason.strip() if payload.reason else "Blacklisted by an authorized company administrator."
            if driver_user:
                driver_user.blacklisted = True
                driver_user.blacklist_reason = target.blacklist_reason
        else:
            target.blacklisted = True
            target.blacklist_reason = payload.reason.strip() if payload.reason else "Blacklisted by an authorized administrator."
        action = "blacklisted"
    else:
        if not current:
            raise HTTPException(409, "This entity is not blacklisted.")
        if target_type == "company":
            if target.banned:
                raise HTTPException(409, "A permanent ban cannot be reversed.")
            target.status = target.blacklist_previous_status or "active"
            target.blacklist_previous_status = None
        elif target_type == "driver":
            if target.banned:
                raise HTTPException(409, "A permanent ban cannot be reversed.")
            if driver_user and driver_user.banned:
                raise HTTPException(409, "A permanent ban cannot be reversed.")
            target.blacklisted = False
            target.blacklist_reason = None
            if driver_user:
                driver_user.blacklisted = False
                driver_user.blacklist_reason = None
        else:
            if target.banned:
                raise HTTPException(409, "A permanent ban cannot be reversed.")
            target.blacklisted = False
            target.blacklist_reason = None
        action = "reinstated"

    db.add(BlacklistEvent(
        target_type=target_type,
        target_id=target.id,
        organization_id=org_id,
        action=action,
        reason=payload.reason.strip() if payload.reason else None,
        actor_user_id=user.id,
    ))
    await _audit(db, user, f"{target_type}_{action}", target_type, target.id, org_id,
                 {"reason": payload.reason.strip() if payload.reason else None})
    await db.commit()
    return {"target_type": target_type, "target_id": target.id, "blacklisted": action == "blacklisted"}


@router.get("/blacklists")
async def list_blacklist_history(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    statement = select(BlacklistEvent).order_by(BlacklistEvent.created_at.desc())
    if _platform_owner(user):
        pass
    elif user.role in COMPANY_VIEW_ROLES and user.organization_id:
        statement = statement.where(BlacklistEvent.organization_id == user.organization_id)
    else:
        raise HTTPException(403, "Blacklist history access required.")
    rows = (await db.scalars(statement.limit(300))).all()
    return [{
        "id": row.id,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "action": row.action,
        "reason": row.reason,
        "created_at": row.created_at.isoformat(),
    } for row in rows]


@router.post("/bans/{target_type}/{target_id}")
async def permanently_ban(
    target_type: Literal["company", "admin", "driver", "client", "user"],
    target_id: str,
    payload: BanInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        UUID(target_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid target ID.") from exc
    is_owner = _platform_owner(user)
    if target_type in {"company", "client"} and not is_owner:
        raise HTTPException(403, "Only the Platform Owner can ban companies and clients.")
    if not is_owner:
        if user.role == "organization_owner" and target_type in {"admin", "driver"}:
            pass
        elif user.role == "organization_admin" and target_type == "driver":
            pass
        else:
            raise HTTPException(403, "You are not allowed to permanently ban this entity.")

    reason = payload.reason.strip()
    if target_type == "company":
        organization = await db.scalar(select(Organization).where(
            Organization.id == target_id
        ).with_for_update())
        if not organization:
            raise HTTPException(404, "Company not found.")
        if organization.banned:
            raise HTTPException(409, "This company is already permanently banned.")
        owner = await db.get(User, organization.owner_user_id)
        identities: list[tuple[str, str]] = [("company_account_id", organization.id)]
        if owner:
            identities.extend([("email", owner.email), ("account_id", owner.id)])
            if owner.phone:
                identities.append(("phone", owner.phone))
        profile = organization.profile or {}
        for field in ("gstin", "cin"):
            value = profile.get(field)
            if isinstance(value, str) and value.strip():
                identities.append((field, value))
        fingerprints = await _store_ban_identities(db, "company", organization.id, identities)
        organization.banned = True
        organization.banned_at = datetime.now(timezone.utc)
        organization.ban_reason = reason
        organization.status = "banned"
        ban = PermanentBan(
            target_type="company", target_id=organization.id, organization_id=organization.id,
            reason=reason, actor_user_id=user.id, identity_fingerprints=fingerprints,
        )
        db.add(ban)
        await _audit(db, user, "company_permanently_banned", "company", organization.id, organization.id)
        phone = None
    elif target_type == "driver":
        try:
            UUID(target_id)
        except ValueError as exc:
            raise HTTPException(400, "Invalid driver ID.") from exc
        driver = await db.scalar(select(FleetDriver).where(
            FleetDriver.id == target_id
        ).with_for_update())
        if not driver:
            raise HTTPException(404, "Driver not found.")
        if not is_owner and driver.organization_id != user.organization_id:
            raise HTTPException(404, "Driver not found.")
        if user.role == "organization_admin":
            driver_user = await db.scalar(select(User).where(
                User.organization_id == driver.organization_id,
                func.lower(User.email) == driver.email.lower(),
            ))
            if not driver_user or driver_user.assigned_admin_user_id != user.id:
                raise HTTPException(404, "Driver not found.")
        ban = await _ban_driver(db, user, driver, reason)
        driver_user = await db.scalar(select(User).where(
            User.organization_id == driver.organization_id,
            func.lower(User.email) == driver.email.lower(),
        ))
        phone = driver_user.phone if driver_user else None
    else:
        target = await db.scalar(select(User).where(User.id == target_id).with_for_update())
        expected_roles = (
            {"client"} if target_type == "client"
            else {"organization_admin", "organization_manager", "organization_staff"}
            if target_type == "admin"
            else {target.role} if target and target_type == "user" else set()
        )
        if not target or target.role not in expected_roles:
            raise HTTPException(404, "Account not found.")
        if target_type == "user" and target.role == "driver":
            raise HTTPException(400, "Use the driver ban workflow for driver accounts.")
        if not is_owner and target.organization_id != user.organization_id:
            raise HTTPException(404, "Account not found.")
        if target.banned:
            raise HTTPException(409, "This account is already permanently banned.")
        target.banned = True
        target.banned_at = datetime.now(timezone.utc)
        target.ban_reason = reason
        identities: list[tuple[str, str]] = [("account_id", target.id), ("email", target.email)]
        if target.phone:
            identities.append(("phone", target.phone))
        fingerprints = await _store_ban_identities(
            db, target_type, target.id, identities, target.identity_fingerprints or []
        )
        ban = PermanentBan(
            target_type=target_type,
            target_id=target.id,
            organization_id=target.organization_id,
            reason=reason,
            actor_user_id=user.id,
            identity_fingerprints=fingerprints,
            sms_status="not_applicable",
        )
        db.add(ban)
        await _audit(db, user, f"{target_type}_permanently_banned", target_type, target.id, target.organization_id)
        phone = None
    await db.commit()
    if target_type == "driver":
        await _send_ban_sms(db, ban, phone)
    return {
        "id": ban.id,
        "target_type": ban.target_type,
        "target_id": ban.target_id,
        "banned": True,
        "sms_status": ban.sms_status,
    }


@router.get("/bans")
async def list_bans(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    statement = select(PermanentBan).order_by(PermanentBan.created_at.desc())
    if _platform_owner(user):
        pass
    elif user.role in COMPANY_VIEW_ROLES and user.organization_id:
        statement = statement.where(PermanentBan.organization_id == user.organization_id)
    else:
        raise HTTPException(403, "Ban history access required.")
    rows = (await db.scalars(statement.limit(300))).all()
    return [{
        "id": row.id,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "organization_id": row.organization_id,
        "reason": row.reason,
        "sms_status": row.sms_status,
        "created_at": row.created_at.isoformat(),
    } for row in rows]
