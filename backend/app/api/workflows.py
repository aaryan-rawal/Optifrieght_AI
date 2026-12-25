"""Tenant-scoped company, approval, driver-request and in-portal notification workflows."""
import base64
import binascii
from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from sqlalchemy import select, func, or_, cast, String
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.authentication.dependencies import company_profile_complete, current_user
from app.config import settings
from app.db import get_db
from app.models import (User, Organization, ManualCargo, DriverCargoRequest,
                        InPortalNotification, PlatformAuditLog, BlacklistEvent, BanIdentity,
                        DemoSubscription, CompanyOwnerRequest, FleetDriver, Shipment,
                        DeliveryProof, DriverReport, DriverStrike, StrikeChallenge,
                        ClientReportChallenge, FleetContainer, MatchRun)
from app.domain.plans import LEGACY_PLAN_CODES
from app.services.integrations.identity import identity_fingerprint
from app.domain.rules import IST, OFF_ROUTE_CAP_KM, trip_caps

router = APIRouter(tags=["portal workflows"])

def is_platform_owner(user: User) -> bool:
    owner_email = settings.PLATFORM_OWNER_EMAIL.strip().lower()
    return bool(owner_email and user.role == "platform_owner" and user.email.lower() == owner_email)


def require_platform_owner(user: User) -> None:
    if not is_platform_owner(user):
        raise HTTPException(403, "Platform-owner access required.")

def is_company_admin(user: User) -> bool:
    return user.role in {"organization_owner", "organization_admin", "organization_manager", "organization_staff", "cargo_owner"}

def require_org(user: User) -> str:
    if not is_company_admin(user) or not user.organization_id:
        raise HTTPException(403, "Approved company administrator access required.")
    return user.organization_id

async def notify(db: AsyncSession, recipient: str, org_id: str | None, kind: str, title: str, message: str, payload: dict | None = None):
    db.add(InPortalNotification(recipient_user_id=recipient, organization_id=org_id, kind=kind,
        title=title, message=message, payload=payload or {}))

async def audit(db: AsyncSession, actor: User, action: str, entity_type: str, entity_id: str, org_id: str | None = None, details: dict | None = None):
    db.add(PlatformAuditLog(actor_user_id=actor.id, organization_id=org_id, action=action,
        entity_type=entity_type, entity_id=entity_id, details=details or {}))

class CompanyProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    legal_name: str = Field(min_length=2, max_length=200)
    registered_address: str = Field(min_length=5, max_length=1000)
    contact_email: str = Field(min_length=5, max_length=320)
    contact_phone: str = Field(min_length=8, max_length=24)
    gstin: str | None = Field(default=None, max_length=15)
    cin: str | None = Field(default=None, max_length=21)
    website: str | None = Field(default=None, max_length=300)


class OwnerPortalProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    logo_data_url: str | None = Field(default=None, max_length=700_000)
    headquarters_address: str | None = Field(default=None, max_length=1000)
    branch_office_address: str | None = Field(default=None, max_length=1000)
    branch_office_same_as_headquarters: bool | None = None

    @field_validator("logo_data_url")
    @classmethod
    def validate_logo(cls, value: str | None) -> str | None:
        return _validate_jpeg_data_url(value)

    @field_validator("headquarters_address", "branch_office_address")
    @classmethod
    def normalize_address(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def require_profile_change(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one profile field to update.")
        return self


class CompanyAdminProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=2, max_length=160)
    email: EmailStr | None = None
    current_address: str = Field(min_length=5, max_length=1000)
    permanent_address: str | None = Field(default=None, max_length=1000)
    permanent_same_as_current: bool = False

    @field_validator("name", "email", "current_address", "permanent_address")
    @classmethod
    def normalize_profile_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def require_permanent_address(self):
        if not self.permanent_same_as_current and not (self.permanent_address or "").strip():
            raise ValueError("Enter a permanent address or mark it the same as your current address.")
        return self


class DriverProfileSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    admin_user_id: UUID | None = None


class DriverCargoRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    match_run_id: UUID

def public_company_profile(profile: dict | None) -> dict:
    private = {"gstin", "cin", "pan", "aadhaar", "aadhaar_number", "pan_number"}
    return {key: value for key, value in (profile or {}).items() if key.casefold() not in private}

class CompanyReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern="^(approve|reject|blacklist|restore)$")
    note: str | None = Field(default=None, max_length=1000)

class CargoDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern="^(approve|reject)$")
    note: str | None = Field(default=None, max_length=1000)

class ClientReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern="^(approve|deny)$")
    note: str | None = Field(default=None, max_length=1000)

def _validate_jpeg_data_url(value: str | None) -> str | None:
    if value is None:
        return None
    header, separator, encoded = value.partition(",")
    if not separator or header != "data:image/jpeg;base64":
        raise ValueError("Company logos must be JPEG images.")
    try:
        image = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("The uploaded JPEG image is invalid.") from exc
    if len(image) > 512 * 1024 or not image.startswith(b"\xff\xd8\xff"):
        raise ValueError("Company logos must be valid JPEG images no larger than 512 KB.")
    return value


class CompanyBrandingRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    website_name: str | None = Field(default=None, min_length=1, max_length=80)
    website_logo_data_url: str | None = Field(default=None, max_length=700_000)

    @field_validator("website_name")
    @classmethod
    def normalize_website_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("website_logo_data_url")
    @classmethod
    def validate_website_logo(cls, value: str | None) -> str | None:
        return _validate_jpeg_data_url(value)

    @model_validator(mode="after")
    def require_a_branding_field(self):
        if self.website_name is None and self.website_logo_data_url is None:
            raise ValueError("Provide a website name, a JPEG logo, or both.")
        return self


class CompanyDetailChangeRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company_name: str | None = Field(default=None, min_length=2, max_length=200)
    registered_email: str | None = Field(default=None, min_length=5, max_length=320)
    registered_phone: str | None = Field(default=None, min_length=8, max_length=24)
    company_logo_data_url: str | None = Field(default=None, max_length=700_000)

    @field_validator("company_name", "registered_email", "registered_phone")
    @classmethod
    def normalize_identity_fields(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("registered_email")
    @classmethod
    def validate_registered_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        local, separator, domain = value.rpartition("@")
        if not separator or not local or "." not in domain or any(char.isspace() for char in value):
            raise ValueError("Enter a valid contact email address.")
        return value

    @field_validator("company_logo_data_url")
    @classmethod
    def validate_company_logo(cls, value: str | None) -> str | None:
        return _validate_jpeg_data_url(value)

    @model_validator(mode="after")
    def require_a_detail_field(self):
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("Provide at least one company detail to change.")
        return self


class CompanyRequestDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=1, max_length=80)
    decision: str = Field(pattern="^(accept|deny)$")
    note: str | None = Field(default=None, max_length=1000)


@router.get("/companies")
async def list_companies(
    search: str = Query("", max_length=200),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Organization, User).join(User, User.id == Organization.owner_user_id)
    if not is_platform_owner(user):
        org_id = require_org(user)
        stmt = stmt.where(Organization.id == org_id)
    term = search.strip()
    if term:
        pattern = f"%{term}%"
        stmt = stmt.where(or_(
            Organization.name.ilike(pattern),
            User.name.ilike(pattern),
            User.email.ilike(pattern),
            cast(Organization.id, String).ilike(pattern),
        ))
    rows = (await db.execute(stmt.order_by(Organization.created_at.desc()))).all()
    return [{
        "id": x.id,
        "name": x.name,
        "status": x.status,
        "approval_status": x.approval_status,
        "blacklisted": x.status == "blacklisted",
        "banned": x.banned,
        "created_at": x.created_at.isoformat(),
        "logo_url": (x.profile or {}).get("logo_url") or (x.profile or {}).get("logo_data_url"),
        "profile": public_company_profile(x.profile),
        "owner_name": owner.name,
        "owner_email": owner.email,
    } for x, owner in rows]


@router.get("/company/branding")
async def company_branding(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role not in {
        "organization_owner", "organization_admin", "organization_manager",
        "organization_staff", "driver",
    } or not user.organization_id:
        raise HTTPException(403, "Company account access required.")
    organization = await db.get(Organization, user.organization_id)
    if not organization:
        raise HTTPException(404, "Company not found.")
    profile = organization.profile or {}
    return {
        "organization_id": organization.id,
        "website_name": profile.get("website_name"),
        "website_logo_data_url": profile.get("website_logo_data_url"),
    }


@router.get("/platform/dashboard")
async def platform_dashboard(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    require_platform_owner(user)
    now = datetime.now(timezone.utc)
    companies_count = await db.scalar(
        select(func.count(Organization.id)).where(Organization.approval_status != "denied")
    ) or 0
    clients_count = await db.scalar(
        select(func.count(User.id)).where(
            User.role == "client",
            User.approval_status != "denied",
        )
    ) or 0
    subscriptions = (await db.execute(
        select(DemoSubscription.plan, DemoSubscription.organization_id, User.role)
        .join(User, User.id == DemoSubscription.owner_user_id)
        .where(
            DemoSubscription.status == "active",
            DemoSubscription.current_period_end > now,
        )
    )).all()
    plans = ("basic", "plus", "pro", "ultra")
    matrix = {plan: {"company": 0, "client": 0} for plan in plans}
    for plan, organization_id, role in subscriptions:
        normalized_plan = str(plan).casefold()
        normalized_plan = LEGACY_PLAN_CODES.get(normalized_plan, normalized_plan)
        account_type = (
            "company" if organization_id or role == "cargo_owner"
            else "client" if role == "client"
            else None
        )
        if normalized_plan in matrix and account_type:
            matrix[normalized_plan][account_type] += 1

    pending_companies = (await db.scalars(
        select(Organization)
        .where(Organization.approval_status == "pending")
        .order_by(Organization.created_at.desc())
    )).all()
    pending_clients = (await db.scalars(
        select(User)
        .where(User.role == "client", User.approval_status == "pending")
        .order_by(User.created_at.desc())
    )).all()
    owner_requests = (await db.execute(
        select(CompanyOwnerRequest, Organization.name)
        .join(Organization, Organization.id == CompanyOwnerRequest.organization_id)
        .where(CompanyOwnerRequest.status == "pending")
        .order_by(CompanyOwnerRequest.created_at.desc())
    )).all()

    def request_items(kind: str) -> list[dict]:
        category_title = "Company branding request" if kind == "branding" else "Company detail-change request"
        suffix = "branding" if kind == "branding" else "details"
        return [{
            "id": request.id,
            "title": category_title,
            "message": f"{company_name}: {request.details.get('description', 'Request submitted for review.')}",
            "created_at": request.created_at.isoformat(),
            "href": f"/owner/companies/{request.organization_id}?request={request.id}&section={suffix}",
        } for request, company_name in owner_requests if request.kind == kind]

    company_items = [{
        "id": item.id,
        "title": "New company registration",
        "message": f"{item.name} is awaiting Platform Owner approval.",
        "created_at": item.created_at.isoformat(),
        "href": f"/owner/companies/{item.id}",
    } for item in pending_companies]
    client_items = [{
        "id": item.id,
        "title": "New client registration",
        "message": f"{item.name} is awaiting Platform Owner approval.",
        "created_at": item.created_at.isoformat(),
        "href": f"/owner/clients/{item.id}",
    } for item in pending_clients]
    notifications = {
        "company_registration": {"count": len(company_items), "items": company_items},
        "client_registration": {"count": len(client_items), "items": client_items},
        "company_branding": {"count": len(request_items("branding")), "items": request_items("branding")},
        "company_detail_change": {"count": len(request_items("detail_change")), "items": request_items("detail_change")},
    }
    return {
        "counts": {
            "companies": companies_count,
            "clients": clients_count,
            "active_subscriptions": len(subscriptions),
        },
        "subscriptions": {
            "plans": list(plans),
            "accounts": ["company", "client"],
            "matrix": matrix,
        },
        "notifications": notifications,
    }


@router.get("/platform/clients")
async def platform_clients(
    search: str = Query("", max_length=200),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    require_platform_owner(user)
    stmt = select(User).where(User.role == "client")
    term = search.strip()
    if term:
        pattern = f"%{term}%"
        stmt = stmt.where(or_(
            User.name.ilike(pattern),
            User.email.ilike(pattern),
            User.phone.ilike(pattern),
            cast(User.id, String).ilike(pattern),
        ))
    rows = (await db.scalars(stmt.order_by(User.created_at.desc()))).all()
    return [{
        "id": item.id,
        "name": item.name,
        "email": item.email,
        "phone": item.phone,
        "phone_verified": item.phone_verified,
        "approval_status": item.approval_status,
        "organization_name": item.organization_name,
        "blacklisted": item.blacklisted,
        "blacklist_reason": item.blacklist_reason,
        "banned": item.banned,
        "ban_reason": item.ban_reason,
        "created_at": item.created_at.isoformat(),
    } for item in rows]


@router.put("/platform/clients/{client_id}/review")
async def review_client(
    client_id: str,
    payload: ClientReview,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    require_platform_owner(user)
    try:
        UUID(client_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid client ID.") from exc
    client = await db.scalar(
        select(User).where(User.id == client_id, User.role == "client").with_for_update()
    )
    if not client:
        raise HTTPException(404, "Client not found.")
    if client.approval_status != "pending":
        raise HTTPException(409, "This client registration has already been decided.")
    client.approval_status = "approved" if payload.decision == "approve" else "denied"
    await notify(
        db,
        client.id,
        None,
        "client_status",
        "Client registration reviewed",
        f"Your client registration was {client.approval_status}.",
        {"status": client.approval_status},
    )
    await audit(
        db,
        user,
        payload.decision,
        "client_registration",
        client.id,
        details={"note": payload.note, "status": client.approval_status},
    )
    await db.commit()
    return {"id": client.id, "approval_status": client.approval_status}


def _owner_subscription(subscription: DemoSubscription | None, now: datetime) -> dict | None:
    if not subscription:
        return None
    status = subscription.status
    if status == "active" and subscription.current_period_end <= now:
        status = "expired"
    return {
        "plan": subscription.plan,
        "status": status,
        "current_period_start": subscription.current_period_start.isoformat(),
        "current_period_end": subscription.current_period_end.isoformat(),
    }


async def _owner_company(organization_id: str, user: User, db: AsyncSession) -> Organization:
    require_platform_owner(user)
    try:
        UUID(organization_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid company ID.") from exc
    organization = await db.get(Organization, organization_id)
    if not organization:
        raise HTTPException(404, "Company not found.")
    return organization


async def _owner_client(client_id: str, user: User, db: AsyncSession) -> User:
    require_platform_owner(user)
    try:
        UUID(client_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid client ID.") from exc
    client = await db.scalar(select(User).where(User.id == client_id, User.role == "client"))
    if not client:
        raise HTTPException(404, "Client not found.")
    return client


def _owner_user_json(target: User, company_name: str | None = None) -> dict:
    return {
        "id": target.id,
        "name": target.name,
        "email": target.email,
        "phone": target.phone,
        "phone_verified": target.phone_verified,
        "role": target.role,
        "organization_id": target.organization_id,
        "organization_name": company_name or target.organization_name,
        "approval_status": target.approval_status,
        "blacklisted": target.blacklisted,
        "blacklist_reason": target.blacklist_reason,
        "banned": target.banned,
        "ban_reason": target.ban_reason,
        "created_at": target.created_at.isoformat(),
    }


@router.get("/platform/companies/{organization_id}")
async def platform_company_detail(
    organization_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _owner_company(organization_id, user, db)
    owner = await db.get(User, organization.owner_user_id)
    if not owner:
        raise HTTPException(404, "Company owner profile not found.")
    profile = organization.profile or {}
    effective_branch = (
        profile.get("headquarters_address")
        if profile.get("branch_office_same_as_headquarters") is True
        else profile.get("branch_office_address")
    )
    completed_fields = sum((
        bool(organization.name.strip()),
        isinstance(profile.get("logo_data_url"), str)
        and profile["logo_data_url"].startswith("data:image/jpeg;base64,"),
        isinstance(profile.get("headquarters_address"), str)
        and bool(profile["headquarters_address"].strip()),
        isinstance(effective_branch, str) and bool(effective_branch.strip()),
    ))
    subscription = await db.scalar(
        select(DemoSubscription)
        .where(DemoSubscription.organization_id == organization.id)
        .order_by(DemoSubscription.updated_at.desc())
        .limit(1)
    )
    admin_count = await db.scalar(select(func.count(User.id)).where(
        User.organization_id == organization.id,
        User.role.in_(["organization_admin", "organization_manager", "organization_staff"]),
    )) or 0
    driver_count = await db.scalar(select(func.count(FleetDriver.id)).where(
        FleetDriver.organization_id == organization.id,
    )) or 0
    blacklist_event = None
    if organization.status == "blacklisted":
        blacklist_event = await db.scalar(select(BlacklistEvent).where(
            BlacklistEvent.target_type == "company",
            BlacklistEvent.target_id == organization.id,
            BlacklistEvent.action == "blacklisted",
        ).order_by(BlacklistEvent.created_at.desc()).limit(1))
    requests = (await db.scalars(select(CompanyOwnerRequest).where(
        CompanyOwnerRequest.organization_id == organization.id,
    ).order_by(CompanyOwnerRequest.created_at.desc()))).all()
    now = datetime.now(timezone.utc)
    company_profile = {
        "company_name": organization.name,
        "headquarters_address": profile.get("headquarters_address"),
        "branch_office_address": profile.get("branch_office_address"),
        "branch_office_same_as_headquarters": profile.get("branch_office_same_as_headquarters", False),
        "legal_name": profile.get("legal_name"),
        "registered_address": profile.get("registered_address"),
        "branch_addresses": profile.get("branch_addresses") or profile.get("branch_office_address"),
        "contact_email": profile.get("contact_email"),
        "contact_phone": profile.get("contact_phone"),
        "website": profile.get("website"),
        "logo_url": profile.get("logo_data_url") or profile.get("logo_url"),
    }
    return {
        "id": organization.id,
        "name": organization.name,
        "status": organization.status,
        "approval_status": organization.approval_status,
        "created_at": organization.created_at.isoformat(),
        "owner": _owner_user_json(owner, organization.name),
        "profile": company_profile,
        "profile_completion_percent": round(completed_fields * 100 / 4),
        "profile_submitted": profile.get("profile_submitted") is True,
        "profile_complete": company_profile_complete(organization),
        "admin_count": admin_count,
        "driver_count": driver_count,
        "subscription": _owner_subscription(subscription, now),
        "blacklisted": organization.status == "blacklisted",
        "blacklist_reason": blacklist_event.reason if blacklist_event else None,
        "banned": organization.banned,
        "ban_reason": organization.ban_reason,
        "requests": [{
            "id": item.id,
            "kind": item.kind,
            "status": item.status,
            "details": item.details or {},
            "created_at": item.created_at.isoformat(),
            "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
        } for item in requests],
    }


def _search_matches(term: str, *values: object) -> bool:
    if not term:
        return True
    needle = term.casefold()
    return any(needle in str(value).casefold() for value in values if value is not None)


@router.get("/platform/companies/{organization_id}/admins")
async def platform_company_admins(
    organization_id: str,
    search: str = Query("", max_length=200),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _owner_company(organization_id, user, db)
    rows = (await db.scalars(select(User).where(
        User.organization_id == organization.id,
        User.role.in_(["organization_admin", "organization_manager", "organization_staff"]),
    ).order_by(User.name))).all()
    return [
        _owner_user_json(item, organization.name)
        for item in rows
        if _search_matches(search.strip(), item.id, item.name, item.email, item.phone, item.role)
    ]


@router.get("/platform/companies/{organization_id}/admins/{admin_id}")
async def platform_company_admin_detail(
    organization_id: str,
    admin_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _owner_company(organization_id, user, db)
    try:
        UUID(admin_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid administrator ID.") from exc
    admin = await db.scalar(select(User).where(
        User.id == admin_id,
        User.organization_id == organization.id,
        User.role.in_(["organization_admin", "organization_manager", "organization_staff"]),
    ))
    if not admin:
        raise HTTPException(404, "Company administrator not found.")
    return {**_owner_user_json(admin, organization.name), "address": None}


@router.get("/platform/companies/{organization_id}/drivers")
async def platform_company_drivers(
    organization_id: str,
    search: str = Query("", max_length=200),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _owner_company(organization_id, user, db)
    drivers = (await db.scalars(select(FleetDriver).where(
        FleetDriver.organization_id == organization.id,
    ).order_by(FleetDriver.name))).all()
    users = (await db.scalars(select(User).where(
        User.organization_id == organization.id,
        User.role == "driver",
    ))).all()
    users_by_email = {item.email.casefold(): item for item in users}
    result = []
    for driver in drivers:
        driver_user = users_by_email.get(driver.email.casefold())
        if not _search_matches(
            search.strip(), driver.id, driver.name, driver.email,
            driver_user.id if driver_user else None,
        ):
            continue
        result.append({
            "id": driver.id,
            "user_id": driver_user.id if driver_user else None,
            "name": driver.name,
            "email": driver.email,
            "phone": driver_user.phone if driver_user else None,
            "phone_verified": driver_user.phone_verified if driver_user else False,
            "address": driver.address,
            "verification_status": driver.verification_status,
            "organization_id": organization.id,
            "organization_name": organization.name,
            "blacklisted": driver.blacklisted or bool(driver_user and driver_user.blacklisted),
            "blacklist_reason": driver.blacklist_reason or (driver_user.blacklist_reason if driver_user else None),
            "banned": driver.banned or bool(driver_user and driver_user.banned),
            "ban_reason": driver.ban_reason or (driver_user.ban_reason if driver_user else None),
            "created_at": driver.created_at.isoformat(),
        })
    return result


@router.get("/platform/companies/{organization_id}/drivers/{driver_id}")
async def platform_company_driver_detail(
    organization_id: str,
    driver_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _owner_company(organization_id, user, db)
    try:
        UUID(driver_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid driver ID.") from exc
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.id == driver_id,
        FleetDriver.organization_id == organization.id,
    ))
    if not driver:
        raise HTTPException(404, "Driver not found.")
    driver_user = await db.scalar(select(User).where(
        User.organization_id == organization.id,
        User.role == "driver",
        func.lower(User.email) == driver.email.lower(),
    ))
    return {
        "id": driver.id,
        "user_id": driver_user.id if driver_user else None,
        "name": driver.name,
        "email": driver.email,
        "phone": driver_user.phone if driver_user else None,
        "phone_verified": driver_user.phone_verified if driver_user else False,
        "address": driver.address,
        "date_of_birth": driver.date_of_birth,
        "verification_status": driver.verification_status,
        "organization_id": organization.id,
        "organization_name": organization.name,
        "blacklisted": driver.blacklisted or bool(driver_user and driver_user.blacklisted),
        "blacklist_reason": driver.blacklist_reason or (driver_user.blacklist_reason if driver_user else None),
        "banned": driver.banned or bool(driver_user and driver_user.banned),
        "ban_reason": driver.ban_reason or (driver_user.ban_reason if driver_user else None),
        "created_at": driver.created_at.isoformat(),
    }


@router.get("/platform/clients/{client_id}")
async def platform_client_detail(
    client_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    client = await _owner_client(client_id, user, db)
    subscription = await db.scalar(
        select(DemoSubscription)
        .where(DemoSubscription.owner_user_id == client.id)
        .order_by(DemoSubscription.updated_at.desc())
        .limit(1)
    )
    return {
        **_owner_user_json(client),
        "address": None,
        "company_name": client.organization_name,
        "company_address": None,
        "logo_url": None,
        "subscription": _owner_subscription(subscription, datetime.now(timezone.utc)),
    }


def _shipment_member_ids(shipment: Shipment) -> list[str]:
    members = (shipment.candidate or {}).get("member_ids")
    if isinstance(members, list) and members:
        return [item for item in members if isinstance(item, str)]
    return [shipment.candidate_id]


def _cargo_json(cargo: ManualCargo) -> dict:
    return {
        "id": cargo.id,
        "title": cargo.title,
        "category": cargo.category,
        "weight_kg": cargo.weight_kg,
        "rate_inr": cargo.rate_inr,
        "pickup": cargo.pickup,
        "drop": cargo.drop,
        "pickup_window_start": cargo.pickup_window_start,
        "pickup_window_end": cargo.pickup_window_end,
        "hazardous": cargo.hazardous,
        "hazardous_details": cargo.hazardous_details,
        "package_count": cargo.package_count,
        "cargo_dimensions": cargo.cargo_dimensions,
        "volume_m3": cargo.volume_m3,
        "required_vehicle_type": cargo.required_vehicle_type,
        "special_handling": cargo.special_handling,
        "created_at": cargo.created_at.isoformat(),
    }


def _shipment_matches_search(shipment: Shipment, cargo_items: list[ManualCargo], term: str) -> bool:
    cargo_values = []
    for cargo in cargo_items:
        cargo_values.extend((
            cargo.title, cargo.category, cargo.pickup, cargo.drop,
        ))
    return _search_matches(
        term, shipment.id, shipment.status, shipment.route_name, *cargo_values,
    )


def _owner_shipment_summary(shipment: Shipment, cargo_items: list[ManualCargo]) -> dict:
    return {
        "id": shipment.id,
        "status": shipment.status,
        "created_at": shipment.created_at.isoformat(),
        "route_name": shipment.route_name,
        "cargo_title": ", ".join(item.title for item in cargo_items),
        "cargo_category": ", ".join(dict.fromkeys(item.category for item in cargo_items)),
    }


async def _client_shipment_rows(
    client: User,
    phase: str,
    search: str,
    db: AsyncSession,
) -> tuple[list[Shipment], dict[str, ManualCargo]]:
    cargo_rows = (await db.scalars(
        select(ManualCargo).where(ManualCargo.owner_id == client.id)
    )).all()
    cargo_by_id = {item.id: item for item in cargo_rows}
    cargo_ids = list(cargo_by_id)
    if not cargo_ids:
        return [], cargo_by_id
    membership_conditions = [Shipment.candidate_id.in_(cargo_ids)]
    membership_conditions.extend(
        Shipment.candidate.contains({"member_ids": [cargo_id]})
        for cargo_id in cargo_ids
    )
    statement = select(Shipment).where(or_(*membership_conditions))
    if phase == "past":
        statement = statement.where(Shipment.status.in_(["delivered", "cancelled"]))
    else:
        statement = statement.where(Shipment.status.notin_(["delivered", "cancelled"]))
    rows = (await db.scalars(statement.order_by(Shipment.created_at.desc()))).all()
    term = search.strip()
    return [
        shipment for shipment in rows
        if _shipment_matches_search(
            shipment,
            [cargo_by_id[item] for item in _shipment_member_ids(shipment) if item in cargo_by_id],
            term,
        )
    ], cargo_by_id


@router.get("/client/shipments")
async def client_shipments(
    phase: str = Query("current", pattern="^(current|past)$"),
    search: str = Query("", max_length=200),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(403, "Client account required.")
    rows, cargo_by_id = await _client_shipment_rows(user, phase, search, db)
    return [
        _owner_shipment_summary(
            shipment,
            [cargo_by_id[item] for item in _shipment_member_ids(shipment) if item in cargo_by_id],
        )
        for shipment in rows
    ]


@router.get("/client/shipments/{shipment_id}")
async def client_shipment_detail(
    shipment_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(403, "Client account required.")
    try:
        UUID(shipment_id)
    except ValueError as exc:
        raise HTTPException(404, "Shipment not found.") from exc
    shipment = await db.get(Shipment, shipment_id)
    if not shipment:
        raise HTTPException(404, "Shipment not found.")
    member_ids = _shipment_member_ids(shipment)
    cargo_items = (await db.scalars(select(ManualCargo).where(
        ManualCargo.owner_id == user.id,
        ManualCargo.id.in_(member_ids),
    ).order_by(ManualCargo.created_at))).all()
    if not cargo_items:
        raise HTTPException(404, "Shipment not found for this client.")
    accepted_by = await db.get(User, shipment.user_id)
    organization = (
        await db.get(Organization, accepted_by.organization_id)
        if accepted_by and accepted_by.organization_id else None
    )
    driver = (
        await db.get(FleetDriver, shipment.assigned_driver_id)
        if shipment.assigned_driver_id else None
    )
    candidate = shipment.candidate or {}
    return {
        **_owner_shipment_summary(shipment, cargo_items),
        "status_history": shipment.status_history or [],
        "origin": shipment.origin,
        "destination": shipment.destination,
        "route_polyline": shipment.route_polyline,
        "demo_tracking": candidate.get("demo_tracking"),
        "accepted_company": organization.name if organization else (
            accepted_by.organization_name if accepted_by else None
        ),
        "assigned_driver": {"id": driver.id, "name": driver.name} if driver else None,
        "cargo_details": [_cargo_json(item) for item in cargo_items],
    }


@router.get("/platform/clients/{client_id}/shipments")
async def platform_client_shipments(
    client_id: str,
    phase: str = Query("current", pattern="^(current|past)$"),
    search: str = Query("", max_length=200),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    client = await _owner_client(client_id, user, db)
    cargo_rows = (await db.scalars(
        select(ManualCargo).where(ManualCargo.owner_id == client.id)
    )).all()
    cargo_by_id = {item.id: item for item in cargo_rows}
    cargo_ids = list(cargo_by_id)
    if not cargo_ids:
        return []
    membership_conditions = [Shipment.candidate_id.in_(cargo_ids)]
    membership_conditions.extend(
        Shipment.candidate.contains({"member_ids": [cargo_id]})
        for cargo_id in cargo_ids
    )
    statement = select(Shipment).where(or_(*membership_conditions))
    if phase == "past":
        statement = statement.where(Shipment.status.in_(["delivered", "cancelled"]))
    else:
        statement = statement.where(Shipment.status.notin_(["delivered", "cancelled"]))
    rows = (await db.scalars(statement.order_by(Shipment.created_at.desc()))).all()
    term = search.strip()
    return [
        _owner_shipment_summary(
            shipment,
            [cargo_by_id[item] for item in _shipment_member_ids(shipment) if item in cargo_by_id],
        )
        for shipment in rows
        if _shipment_matches_search(
            shipment,
            [cargo_by_id[item] for item in _shipment_member_ids(shipment) if item in cargo_by_id],
            term,
        )
    ]


@router.get("/platform/clients/{client_id}/shipments/{shipment_id}")
async def platform_client_shipment_detail(
    client_id: str,
    shipment_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    client = await _owner_client(client_id, user, db)
    try:
        UUID(shipment_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid shipment ID.") from exc
    shipment = await db.get(Shipment, shipment_id)
    if not shipment:
        raise HTTPException(404, "Shipment not found.")
    member_ids = _shipment_member_ids(shipment)
    cargo_items = (await db.scalars(select(ManualCargo).where(
        ManualCargo.owner_id == client.id,
        ManualCargo.id.in_(member_ids),
    ).order_by(ManualCargo.created_at))).all()
    if not cargo_items:
        raise HTTPException(404, "Shipment not found for this client.")

    accepted_by = await db.get(User, shipment.user_id)
    accepted_organization = (
        await db.get(Organization, accepted_by.organization_id)
        if accepted_by and accepted_by.organization_id else None
    )
    driver = (
        await db.get(FleetDriver, shipment.assigned_driver_id)
        if shipment.assigned_driver_id else None
    )
    assigned_admin = (
        await db.get(User, shipment.assigned_by_user_id)
        if shipment.assigned_by_user_id else None
    )
    proof = await db.scalar(select(DeliveryProof).where(
        DeliveryProof.shipment_id == shipment.id,
        DeliveryProof.status == "verified",
    ).order_by(DeliveryProof.reviewed_at.desc()).limit(1))
    completed_driver = await db.get(FleetDriver, proof.driver_id) if proof else None
    completed_admin = (
        await db.get(User, proof.reviewed_by_user_id)
        if proof and proof.reviewed_by_user_id else None
    )
    history = shipment.status_history or []
    started = next((item.get("at") for item in history if item.get("status") == "in_transit"), None)
    delivered = next((item.get("at") for item in reversed(history) if item.get("status") == "delivered"), None)
    company_name = (
        accepted_organization.name if accepted_organization
        else accepted_by.organization_name if accepted_by and accepted_by.organization_name
        else accepted_by.name if accepted_by else None
    )
    return {
        "id": shipment.id,
        "created_at": shipment.created_at.isoformat(),
        "status": shipment.status,
        "status_history": history,
        "route_name": shipment.route_name,
        "cargo_title": ", ".join(item.title for item in cargo_items),
        "cargo_category": ", ".join(dict.fromkeys(item.category for item in cargo_items)),
        "origin": shipment.origin,
        "destination": shipment.destination,
        "posted_by": {"id": client.id, "name": client.name, "email": client.email},
        "cargo_details": [_cargo_json(item) for item in cargo_items],
        "accepted_company": {
            "id": accepted_organization.id if accepted_organization else None,
            "name": company_name,
        } if accepted_by else None,
        "assigned_admin": {
            "id": assigned_admin.id,
            "name": assigned_admin.name,
            "email": assigned_admin.email,
        } if assigned_admin else None,
        "assigned_at": shipment.assigned_at.isoformat() if shipment.assigned_at else None,
        "assigned_driver": {
            "id": driver.id,
            "name": driver.name,
            "email": driver.email,
        } if driver else None,
        "started_at": started,
        "delivered_at": delivered,
        "completed_by_driver": {
            "id": completed_driver.id,
            "name": completed_driver.name,
        } if completed_driver else None,
        "completed_by_admin": {
            "id": completed_admin.id,
            "name": completed_admin.name,
        } if completed_admin else None,
    }


@router.put("/platform/company-requests/{request_id}/decision")
async def decide_company_request_field(
    request_id: str,
    payload: CompanyRequestDecision,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    require_platform_owner(user)
    try:
        UUID(request_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid company request ID.") from exc
    request = await db.scalar(select(CompanyOwnerRequest).where(
        CompanyOwnerRequest.id == request_id,
    ).with_for_update())
    if not request:
        raise HTTPException(404, "Company request not found.")
    organization = await db.scalar(select(Organization).where(
        Organization.id == request.organization_id,
    ).with_for_update())
    if not organization:
        raise HTTPException(404, "Company not found.")
    if organization.banned:
        raise HTTPException(409, "A permanently banned company request cannot be changed.")
    fields = (request.details or {}).get("fields")
    if not isinstance(fields, dict):
        raise HTTPException(409, "This legacy request has no field-level proposals. Ask the company to submit it again.")
    proposal = fields.get(payload.field)
    if not isinstance(proposal, dict):
        raise HTTPException(404, "Requested field not found.")
    if proposal.get("status") != "pending":
        raise HTTPException(409, "This field has already been decided.")

    profile = dict(organization.profile or {})
    current_values = {
        "branding": {
            "website_name": profile.get("website_name"),
            "website_logo_data_url": profile.get("website_logo_data_url"),
        },
        "detail_change": {
            "company_name": organization.name,
            "registered_email": profile.get("contact_email"),
            "registered_phone": profile.get("contact_phone"),
            "company_logo_data_url": profile.get("logo_data_url") or profile.get("logo_url"),
        },
    }
    if request.kind not in current_values or payload.field not in current_values[request.kind]:
        raise HTTPException(409, "This field is not allowed for the request type.")
    if current_values[request.kind][payload.field] != proposal.get("old_value"):
        raise HTTPException(409, "The current value changed after this request was submitted. Ask the company to submit an updated request.")

    now = datetime.now(timezone.utc)
    approved = payload.decision == "accept"
    if approved:
        proposed = proposal.get("proposed_value")
        if not isinstance(proposed, str):
            raise HTTPException(409, "The proposed value is invalid.")
        if request.kind == "branding":
            profile_key = {
                "website_name": "website_name",
                "website_logo_data_url": "website_logo_data_url",
            }[payload.field]
            profile[profile_key] = proposed
        elif payload.field == "company_name":
            organization.name = proposed
            profile["legal_name"] = proposed
            members = (await db.scalars(select(User).where(
                User.organization_id == organization.id,
            ))).all()
            for member in members:
                member.organization_name = proposed
        elif payload.field == "registered_email":
            profile["contact_email"] = proposed
        elif payload.field == "registered_phone":
            profile["contact_phone"] = proposed
        elif payload.field == "company_logo_data_url":
            profile["logo_data_url"] = proposed
            profile.pop("logo_url", None)
    if approved and request.kind in {"branding", "detail_change"}:
        organization.profile = profile

    updated_proposal = {
        **proposal,
        "status": "approved" if approved else "denied",
        "decision": payload.decision,
        "decision_by_user_id": user.id,
        "decided_at": now.isoformat(),
        "note": payload.note.strip() if payload.note else None,
    }
    updated_fields = {**fields, payload.field: updated_proposal}
    details = {**(request.details or {}), "fields": updated_fields}
    request.details = details
    statuses = [item.get("status") for item in updated_fields.values() if isinstance(item, dict)]
    if statuses and all(status != "pending" for status in statuses):
        if all(status == "approved" for status in statuses):
            request.status = "approved"
        elif all(status == "denied" for status in statuses):
            request.status = "rejected"
        else:
            request.status = "changes_requested"
        request.reviewed_by_user_id = user.id
        request.reviewed_at = now

    await notify(
        db,
        organization.owner_user_id,
        organization.id,
        "company_request_decision",
        "Company request reviewed",
        f"Your {request.kind.replace('_', ' ')} request for {payload.field.replace('_', ' ')} was {'accepted' if approved else 'denied'}.",
        {"request_id": request.id, "field": payload.field, "decision": payload.decision},
    )
    await audit(
        db,
        user,
        f"company_request_field_{payload.decision}",
        "company_owner_request",
        request.id,
        organization.id,
        {"field": payload.field, "decision": payload.decision},
    )
    await db.commit()
    return {
        "id": request.id,
        "field": payload.field,
        "status": updated_proposal["status"],
        "request_status": request.status,
    }


async def submit_company_request(
    kind: str,
    payload: CompanyBrandingRequestInput | CompanyDetailChangeRequestInput,
    user: User,
    db: AsyncSession,
) -> dict:
    if user.role != "organization_owner" or not user.organization_id:
        raise HTTPException(403, "Company-owner access required.")
    organization = await db.scalar(
        select(Organization).where(Organization.id == user.organization_id).with_for_update()
    )
    if not organization or organization.owner_user_id != user.id:
        raise HTTPException(403, "Company-owner access required.")
    if organization.status not in {"pending_profile_review", "active"}:
        raise HTTPException(409, "Company requests are unavailable in the current registration status.")

    profile = organization.profile or {}
    if kind == "branding":
        current = {
            "website_name": profile.get("website_name"),
            "website_logo_data_url": profile.get("website_logo_data_url"),
        }
        labels = {
            "website_name": "website name",
            "website_logo_data_url": "website logo",
        }
    else:
        current = {
            "company_name": organization.name,
            "registered_email": profile.get("contact_email"),
            "registered_phone": profile.get("contact_phone"),
            "company_logo_data_url": profile.get("logo_data_url") or profile.get("logo_url"),
        }
        labels = {
            "company_name": "company name",
            "registered_email": "registered email",
            "registered_phone": "registered phone",
            "company_logo_data_url": "company logo",
        }
    proposed_fields = {
        name: value
        for name, value in payload.model_dump(exclude_none=True).items()
        if isinstance(value, str) and value.strip()
    }
    if not proposed_fields:
        raise HTTPException(422, "Provide at least one requested field.")
    unchanged = [name for name, value in proposed_fields.items() if current[name] == value]
    if unchanged:
        raise HTTPException(422, "Each requested field must differ from its current value.")

    pending_requests = (await db.scalars(select(CompanyOwnerRequest).where(
        CompanyOwnerRequest.organization_id == organization.id,
        CompanyOwnerRequest.kind == kind,
        CompanyOwnerRequest.status == "pending",
    ).with_for_update())).all()
    pending_fields = set()
    for pending_request in pending_requests:
        pending_details = pending_request.details or {}
        pending_proposals = pending_details.get("fields")
        if isinstance(pending_proposals, dict):
            pending_fields.update(pending_proposals)
    conflicts = pending_fields.intersection(proposed_fields)
    if conflicts:
        raise HTTPException(409, "A request for one or more of these fields is already awaiting review.")

    fields = {
        name: {
            "old_value": current[name],
            "proposed_value": value,
            "status": "pending",
        }
        for name, value in proposed_fields.items()
    }
    summary = "Requested " + ", ".join(labels[name] for name in proposed_fields) + "."
    request = CompanyOwnerRequest(
        organization_id=organization.id,
        submitted_by_user_id=user.id,
        kind=kind,
        details={"description": summary, "fields": fields},
    )
    db.add(request)
    await db.flush()
    notification_kind = "company_branding_request" if kind == "branding" else "company_detail_change_request"
    title = "Company branding request" if kind == "branding" else "Company detail-change request"
    message = f"{organization.name}: {summary}"
    for owner_email in settings.platform_owner_email_list:
        platform_user = await db.scalar(select(User).where(User.email == owner_email))
        if platform_user:
            await notify(
                db,
                platform_user.id,
                organization.id,
                notification_kind,
                title,
                message,
                {"request_id": request.id, "organization_id": organization.id},
            )
    await audit(
        db,
        user,
        f"company_{kind}_request",
        "company_owner_request",
        request.id,
        organization.id,
    )
    await db.commit()
    return {
        "id": request.id,
        "kind": request.kind,
        "status": request.status,
        "created_at": request.created_at.isoformat(),
    }


@router.post("/company/requests/branding", status_code=201)
async def submit_company_branding_request(
    payload: CompanyBrandingRequestInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await submit_company_request("branding", payload, user, db)


@router.post("/company/requests/details", status_code=201)
async def submit_company_detail_change_request(
    payload: CompanyDetailChangeRequestInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await submit_company_request("detail_change", payload, user, db)


def _admin_profile_complete(user: User) -> bool:
    profile = user.profile or {}
    return all(
        isinstance(profile.get(field), str) and bool(profile[field].strip())
        for field in ("current_address", "permanent_address")
    )


async def _active_subscription(db: AsyncSession, organization_id: str) -> DemoSubscription | None:
    return await db.scalar(select(DemoSubscription).where(
        DemoSubscription.organization_id == organization_id,
        DemoSubscription.status == "active",
        DemoSubscription.current_period_end > datetime.now(timezone.utc),
    ).order_by(DemoSubscription.updated_at.desc()).limit(1))


async def _company_owner(user: User, db: AsyncSession) -> Organization:
    if user.role != "organization_owner" or not user.organization_id:
        raise HTTPException(403, "Company-owner access required.")
    organization = await db.scalar(select(Organization).where(
        Organization.id == user.organization_id,
        Organization.owner_user_id == user.id,
    ))
    if not organization:
        raise HTTPException(403, "Company-owner access required.")
    return organization


async def _company_owner_operational(user: User, db: AsyncSession) -> Organization:
    organization = await _company_owner(user, db)
    if (
        organization.approval_status != "approved"
        or organization.status != "active"
        or organization.banned
        or user.banned
        or user.blacklisted
        or not company_profile_complete(organization)
        or not await _active_subscription(db, organization.id)
    ):
        raise HTTPException(
            403,
            "Company operations require Platform Owner approval, a complete profile, and an active subscription.",
        )
    return organization


async def _company_admin_operational(user: User, db: AsyncSession) -> Organization:
    if user.role != "organization_admin" or not user.organization_id:
        raise HTTPException(403, "Company Admin account required.")
    organization = await db.get(Organization, user.organization_id)
    if (
        not organization
        or organization.approval_status != "approved"
        or organization.status != "active"
        or organization.banned
        or user.approval_status != "approved"
        or user.banned
        or user.blacklisted
        or not company_profile_complete(organization)
        or not await _active_subscription(db, organization.id)
        or not _admin_profile_complete(user)
    ):
        raise HTTPException(
            403,
            "Company Admin operations require an approved company, completed profiles, and an active subscription.",
        )
    return organization


@router.get("/company/access")
async def company_portal_access(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role not in {"organization_owner", "organization_admin", "driver"} or not user.organization_id:
        raise HTTPException(403, "Company portal access required.")
    organization = await db.get(Organization, user.organization_id)
    if not organization:
        raise HTTPException(404, "Company profile not found.")
    subscription = await _active_subscription(db, organization.id)
    if user.role == "organization_owner":
        profile_complete = company_profile_complete(organization)
        assigned_admin_id = None
    elif user.role == "organization_admin":
        profile_complete = _admin_profile_complete(user)
        assigned_admin_id = None
    else:
        driver = await db.scalar(select(FleetDriver).where(
            FleetDriver.organization_id == organization.id,
            func.lower(FleetDriver.email) == user.email.lower(),
        ))
        assigned_admin = await db.scalar(select(User).where(
            User.id == user.assigned_admin_user_id,
            User.organization_id == organization.id,
            User.role == "organization_admin",
            User.banned.is_(False),
            User.blacklisted.is_(False),
        )) if user.assigned_admin_user_id else None
        profile_complete = bool(
            driver
            and user.phone_verified
            and user.profile_completed_at
            and assigned_admin
            and _admin_profile_complete(assigned_admin)
        )
        assigned_admin_id = assigned_admin.id if assigned_admin else None
    company_approved = organization.approval_status == "approved"
    operational_access = bool(
        company_approved
        and organization.status == "active"
        and profile_complete
        and subscription
    )
    return {
        "role": user.role,
        "organization_id": organization.id,
        "company_name": organization.name,
        "company_status": organization.status,
        "company_approved": company_approved,
        "profile_complete": profile_complete,
        "subscription_active": subscription is not None,
        "operational_access": operational_access,
        "assigned_admin_user_id": assigned_admin_id,
    }


@router.get("/company/owner/profile")
async def get_company_owner_profile(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    organization = await _company_owner(user, db)
    profile = organization.profile or {}
    return {
        "id": organization.id,
        "name": organization.name,
        "owner_email": user.email,
        "owner_phone": user.phone,
        "approval_status": organization.approval_status,
        "status": organization.status,
        "profile": {
            "logo_data_url": profile.get("logo_data_url"),
            "headquarters_address": profile.get("headquarters_address"),
            "branch_office_address": profile.get("branch_office_address"),
            "branch_office_same_as_headquarters": profile.get("branch_office_same_as_headquarters", False),
        },
        "profile_complete": company_profile_complete(organization),
    }


@router.put("/company/owner/profile")
async def update_company_owner_profile(
    payload: OwnerPortalProfileInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _company_owner(user, db)
    if organization.approval_status != "approved" or organization.status not in {"pending_profile_review", "active"}:
        raise HTTPException(409, "Company profile cannot be completed before Platform Owner approval.")
    profile = dict(organization.profile or {})
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        profile[field] = value
    if profile.get("branch_office_same_as_headquarters") is True:
        profile["branch_office_address"] = profile.get("headquarters_address")
    complete = (
        isinstance(organization.name, str)
        and bool(organization.name.strip())
        and isinstance(profile.get("logo_data_url"), str)
        and profile["logo_data_url"].startswith("data:image/jpeg;base64,")
        and isinstance(profile.get("headquarters_address"), str)
        and bool(profile["headquarters_address"].strip())
        and isinstance(profile.get("branch_office_address"), str)
        and bool(profile["branch_office_address"].strip())
    )
    profile["profile_submitted"] = complete
    organization.profile = profile
    subscription = await _active_subscription(db, organization.id)
    organization.status = "active" if complete and subscription else "pending_profile_review"
    await audit(
        db,
        user,
        "company_owner_profile_updated",
        "organization",
        organization.id,
        organization.id,
        {"profile_complete": complete},
    )
    await db.commit()
    return await get_company_owner_profile(user, db)


@router.get("/companies/available")
async def available_companies(db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rows = (await db.scalars(
        select(Organization).where(
            Organization.status == "active",
            Organization.approval_status == "approved",
            cast(Organization.id, String).in_(select(DemoSubscription.organization_id).where(
                DemoSubscription.status == "active",
                DemoSubscription.current_period_end > now,
            )),
        ).order_by(Organization.name)
    )).all()
    return [{"id": x.id, "name": x.name} for x in rows]


@router.get("/companies/{organization_id}/admins")
async def available_company_admins(organization_id: str, db: AsyncSession = Depends(get_db)):
    try:
        UUID(organization_id)
    except ValueError as exc:
        raise HTTPException(404, "Company not found.") from exc
    organization = await db.get(Organization, organization_id)
    if (
        not organization
        or organization.status != "active"
        or organization.approval_status != "approved"
        or not await _active_subscription(db, organization.id)
    ):
        raise HTTPException(404, "Company not found.")
    admins = (await db.scalars(select(User).where(
        User.organization_id == organization.id,
        User.role == "organization_admin",
        User.approval_status == "approved",
        User.banned.is_(False),
        User.blacklisted.is_(False),
    ).order_by(User.created_at, User.id))).all()
    result = []
    for admin in admins:
        if not _admin_profile_complete(admin):
            continue
        assigned_count = await db.scalar(select(func.count(User.id)).where(
            User.organization_id == organization.id,
            User.role == "driver",
            User.assigned_admin_user_id == admin.id,
        )) or 0
        if assigned_count < 200:
            result.append({"id": admin.id, "name": admin.name, "assigned_driver_count": assigned_count})
    return result


@router.get("/company/admin/profile")
async def get_company_admin_profile(user: User = Depends(current_user)):
    if user.role != "organization_admin":
        raise HTTPException(403, "Company Admin account required.")
    profile = user.profile or {}
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "phone_verified": user.phone_verified,
        "current_address": profile.get("current_address"),
        "permanent_address": profile.get("permanent_address"),
        "permanent_same_as_current": profile.get("permanent_same_as_current", False),
        "profile_complete": _admin_profile_complete(user),
    }


@router.put("/company/admin/profile")
async def update_company_admin_profile(
    payload: CompanyAdminProfileInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "organization_admin" or not user.organization_id:
        raise HTTPException(403, "Company Admin account required.")
    if payload.email is not None:
        email = str(payload.email).strip().lower()
        other_user = await db.scalar(select(User.id).where(
            func.lower(User.email) == email,
            User.id != user.id,
        ))
        if other_user:
            raise HTTPException(409, "That email address is already in use.")
        user.email = email
    if payload.name is not None:
        user.name = payload.name
    profile = dict(user.profile or {})
    profile["current_address"] = payload.current_address
    profile["permanent_address"] = (
        payload.current_address if payload.permanent_same_as_current else payload.permanent_address
    )
    profile["permanent_same_as_current"] = payload.permanent_same_as_current
    user.profile = profile
    await audit(
        db,
        user,
        "company_admin_profile_updated",
        "company_admin",
        user.id,
        user.organization_id,
        {"profile_complete": _admin_profile_complete(user)},
    )
    await db.commit()
    return await get_company_admin_profile(user)


async def _eligible_admins_for_driver(
    organization: Organization,
    db: AsyncSession,
) -> list[tuple[User, int]]:
    admins = (await db.scalars(select(User).where(
        User.organization_id == organization.id,
        User.role == "organization_admin",
        User.approval_status == "approved",
        User.banned.is_(False),
        User.blacklisted.is_(False),
    ).order_by(User.created_at, User.id).with_for_update())).all()
    eligible: list[tuple[User, int]] = []
    for admin in admins:
        if not _admin_profile_complete(admin):
            continue
        assigned_count = await db.scalar(select(func.count(User.id)).where(
            User.organization_id == organization.id,
            User.role == "driver",
            User.assigned_admin_user_id == admin.id,
        )) or 0
        if assigned_count < 200:
            eligible.append((admin, assigned_count))
    return eligible


@router.get("/driver/profile")
async def get_driver_portal_profile(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "Driver account required.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.organization_id == user.organization_id,
        func.lower(FleetDriver.email) == user.email.lower(),
    ))
    if not driver:
        raise HTTPException(404, "Driver profile not found.")
    assigned_admin = await db.get(User, user.assigned_admin_user_id) if user.assigned_admin_user_id else None
    profile = user.profile or {}
    active_strikes = await db.scalar(select(func.count(DriverStrike.id)).where(
        DriverStrike.driver_id == driver.id,
        DriverStrike.active.is_(True),
    )) or 0
    return {
        "id": driver.id,
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "phone_verified": user.phone_verified,
        "license_number": driver.license_number,
        "date_of_birth": driver.date_of_birth,
        "address": driver.address,
        "organization_id": user.organization_id,
        "organization_name": user.organization_name,
        "selected_admin_user_id": profile.get("selected_admin_user_id"),
        "assigned_admin_user_id": assigned_admin.id if assigned_admin else None,
        "assigned_admin_name": assigned_admin.name if assigned_admin else None,
        "profile_complete": bool(user.profile_completed_at and assigned_admin),
        "profile_completed_at": user.profile_completed_at.isoformat() if user.profile_completed_at else None,
        "active_strikes": active_strikes,
        "blacklisted": driver.blacklisted or user.blacklisted,
        "banned": driver.banned or user.banned,
    }


@router.put("/driver/profile")
async def select_driver_admin(
    payload: DriverProfileSelection,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "Driver account required.")
    if user.profile_completed_at:
        raise HTTPException(409, "Admin assignment is fixed after profile completion.")
    organization = await db.get(Organization, user.organization_id)
    if not organization:
        raise HTTPException(404, "Company profile not found.")
    profile = dict(user.profile or {})
    if payload.admin_user_id is None:
        profile.pop("selected_admin_user_id", None)
    else:
        admins = await _eligible_admins_for_driver(organization, db)
        if not any(admin.id == str(payload.admin_user_id) for admin, _count in admins):
            raise HTTPException(409, "That Company Admin is not eligible or has reached the 200-driver limit.")
        profile["selected_admin_user_id"] = str(payload.admin_user_id)
    user.profile = profile
    await db.commit()
    return await get_driver_portal_profile(user, db)


@router.post("/driver/profile/complete")
async def complete_driver_profile(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "Driver account required.")
    if user.profile_completed_at and user.assigned_admin_user_id:
        return await get_driver_portal_profile(user, db)
    organization = await db.scalar(select(Organization).where(
        Organization.id == user.organization_id,
    ).with_for_update())
    if not organization or organization.status != "active" or organization.approval_status != "approved":
        raise HTTPException(403, "Company operations are not active.")
    if not await _active_subscription(db, organization.id):
        raise HTTPException(403, "An active company subscription is required to complete Driver assignment.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.organization_id == organization.id,
        func.lower(FleetDriver.email) == user.email.lower(),
    ).with_for_update())
    if not driver:
        raise HTTPException(404, "Driver profile not found.")
    if not user.phone_verified or not driver.license_fingerprint:
        raise HTTPException(409, "Complete the existing verified phone and driving-licence registration requirements first.")
    selected_admin_id = (user.profile or {}).get("selected_admin_user_id")
    eligible_admins = await _eligible_admins_for_driver(organization, db)
    if selected_admin_id:
        selected = next(
            ((admin, count) for admin, count in eligible_admins if admin.id == selected_admin_id),
            None,
        )
        if selected is None:
            raise HTTPException(409, "The selected Company Admin is no longer eligible or has reached the 200-driver limit.")
        assigned_admin = selected[0]
    else:
        if not eligible_admins:
            raise HTTPException(409, "No Company Admin has capacity for another Driver (200 Drivers per Admin). Contact the Company Owner.")
        assigned_admin = min(eligible_admins, key=lambda item: (item[1], item[0].created_at, item[0].id))[0]
    now = datetime.now(timezone.utc)
    user.assigned_admin_user_id = assigned_admin.id
    user.profile_completed_at = now
    user.profile = {**(user.profile or {}), "profile_completed": True}
    await notify(
        db,
        assigned_admin.id,
        organization.id,
        "driver_assigned",
        "New Driver assigned to your team",
        f"{user.name} completed profile setup and was assigned to you.",
        {"driver_user_id": user.id, "driver_id": driver.id},
    )
    await notify(
        db,
        organization.owner_user_id,
        organization.id,
        "driver_assigned",
        "Driver assigned to a Company Admin",
        f"{user.name} was assigned to {assigned_admin.name}.",
        {"driver_user_id": user.id, "driver_id": driver.id, "admin_user_id": assigned_admin.id},
    )
    await audit(
        db,
        user,
        "driver_profile_completed",
        "driver",
        driver.id,
        organization.id,
        {"assigned_admin_user_id": assigned_admin.id},
    )
    await db.commit()
    return await get_driver_portal_profile(user, db)


async def _company_team_member(
    db: AsyncSession,
    organization: Organization,
    kind: str,
    member_id: str,
    assigned_admin_id: str | None = None,
) -> dict:
    if kind == "admins":
        member = await db.scalar(select(User).where(
            User.id == member_id,
            User.organization_id == organization.id,
            User.role == "organization_admin",
        ))
        if not member:
            raise HTTPException(404, "Company Admin not found.")
        if assigned_admin_id is not None and member.id != assigned_admin_id:
            raise HTTPException(404, "Company Admin not found.")
        assigned_drivers = await db.scalar(select(func.count(User.id)).where(
            User.organization_id == organization.id,
            User.role == "driver",
            User.assigned_admin_user_id == member.id,
        )) or 0
        profile = member.profile or {}
        return {
            "id": member.id,
            "name": member.name,
            "email": member.email,
            "phone": member.phone,
            "phone_verified": member.phone_verified,
            "role": member.role,
            "organization_id": organization.id,
            "organization_name": organization.name,
            "approval_status": member.approval_status,
            "current_address": profile.get("current_address"),
            "permanent_address": profile.get("permanent_address"),
            "permanent_same_as_current": profile.get("permanent_same_as_current", False),
            "profile_complete": _admin_profile_complete(member),
            "assigned_driver_count": assigned_drivers,
            "blacklisted": member.blacklisted,
            "blacklist_reason": member.blacklist_reason,
            "banned": member.banned,
            "ban_reason": member.ban_reason,
            "created_at": member.created_at.isoformat(),
        }

    if kind != "drivers":
        raise HTTPException(404, "Company team section not found.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.id == member_id,
        FleetDriver.organization_id == organization.id,
    ))
    if not driver:
        raise HTTPException(404, "Driver not found.")
    account = await db.scalar(select(User).where(
        User.organization_id == organization.id,
        User.role == "driver",
        func.lower(User.email) == driver.email.lower(),
    ))
    if not account or (assigned_admin_id is not None and account.assigned_admin_user_id != assigned_admin_id):
        raise HTTPException(404, "Driver not found in your assigned team.")
    assigned_admin = await db.scalar(select(User).where(
        User.id == account.assigned_admin_user_id,
        User.organization_id == organization.id,
        User.role == "organization_admin",
    )) if account.assigned_admin_user_id else None
    containers = (await db.scalars(select(FleetContainer).where(
        FleetContainer.organization_id == organization.id,
        FleetContainer.driver_id == driver.id,
    ).order_by(FleetContainer.registration_number))).all()
    active_strikes = await db.scalar(select(func.count(DriverStrike.id)).where(
        DriverStrike.driver_id == driver.id,
        DriverStrike.active.is_(True),
    )) or 0
    return {
        "id": driver.id,
        "user_id": account.id,
        "name": driver.name,
        "email": account.email,
        "phone": account.phone,
        "phone_verified": account.phone_verified,
        "license_number": driver.license_number,
        "date_of_birth": driver.date_of_birth,
        "address": driver.address,
        "verification_status": driver.verification_status,
        "organization_id": organization.id,
        "organization_name": organization.name,
        "assigned_admin_user_id": assigned_admin.id if assigned_admin else None,
        "assigned_admin_name": assigned_admin.name if assigned_admin else None,
        "trucks": [{
            "id": item.id,
            "registration_number": item.registration_number,
            "truck": item.truck,
        } for item in containers],
        "active_strikes": active_strikes,
        "profile_complete": account.profile_completed_at is not None and assigned_admin is not None,
        "blacklisted": driver.blacklisted or account.blacklisted,
        "blacklist_reason": driver.blacklist_reason or account.blacklist_reason,
        "banned": driver.banned or account.banned,
        "ban_reason": driver.ban_reason or account.ban_reason,
        "created_at": driver.created_at.isoformat(),
    }


async def _company_team_list(
    db: AsyncSession,
    organization: Organization,
    kind: str,
    search: str,
    limit: int,
    offset: int,
    assigned_admin_id: str | None = None,
) -> dict:
    term = search.strip()
    if kind == "admins":
        query = select(User).where(
            User.organization_id == organization.id,
            User.role == "organization_admin",
        ).order_by(User.name, User.created_at)
        members = (await db.scalars(query)).all()
        if term:
            members = [member for member in members if _search_matches(
                term, member.id, member.name, member.email, member.phone, member.role
            )]
        total = len(members)
        page = members[offset:offset + limit]
        driver_counts = {}
        if page:
            rows = (await db.execute(select(
                User.assigned_admin_user_id,
                func.count(User.id),
            ).where(
                User.organization_id == organization.id,
                User.role == "driver",
                User.assigned_admin_user_id.in_([member.id for member in page]),
            ).group_by(User.assigned_admin_user_id))).all()
            driver_counts = {admin_id: count for admin_id, count in rows}
        items = [{
            "id": member.id,
            "name": member.name,
            "email": member.email,
            "phone": member.phone,
            "phone_verified": member.phone_verified,
            "role": member.role,
            "organization_id": organization.id,
            "organization_name": organization.name,
            "approval_status": member.approval_status,
            "profile_complete": _admin_profile_complete(member),
            "assigned_driver_count": driver_counts.get(member.id, 0),
            "blacklisted": member.blacklisted,
            "banned": member.banned,
            "created_at": member.created_at.isoformat(),
        } for member in page]
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    if kind != "drivers":
        raise HTTPException(404, "Company team section not found.")
    query = select(FleetDriver, User).join(
        User,
        (cast(User.organization_id, String) == FleetDriver.organization_id)
        & (func.lower(User.email) == func.lower(FleetDriver.email))
        & (User.role == "driver"),
    ).where(
        FleetDriver.organization_id == organization.id,
    )
    if assigned_admin_id:
        query = query.where(User.assigned_admin_user_id == assigned_admin_id)
    rows = (await db.execute(query.order_by(FleetDriver.name, FleetDriver.created_at))).all()
    admins = (await db.scalars(select(User).where(
        User.organization_id == organization.id,
        User.role == "organization_admin",
    ))).all()
    admins_by_id = {item.id: item for item in admins}
    filtered = []
    for driver, account in rows:
        if term and not _search_matches(
            term,
            driver.id,
            account.id,
            driver.name,
            driver.email,
            account.phone,
            driver.license_number,
            account.role,
        ):
            continue
        filtered.append((driver, account))
    total = len(filtered)
    page = filtered[offset:offset + limit]
    strike_counts = {}
    if page:
        strike_rows = (await db.execute(select(
            DriverStrike.driver_id,
            func.count(DriverStrike.id),
        ).where(
            DriverStrike.driver_id.in_([driver.id for driver, _account in page]),
            DriverStrike.active.is_(True),
        ).group_by(DriverStrike.driver_id))).all()
        strike_counts = {driver_id: count for driver_id, count in strike_rows}
    items = []
    for driver, account in page:
        assigned_admin = admins_by_id.get(account.assigned_admin_user_id)
        items.append({
            "id": driver.id,
            "user_id": account.id,
            "name": driver.name,
            "email": account.email,
            "phone": account.phone,
            "phone_verified": account.phone_verified,
            "license_number": driver.license_number,
            "verification_status": driver.verification_status,
            "organization_id": organization.id,
            "organization_name": organization.name,
            "assigned_admin_user_id": assigned_admin.id if assigned_admin else None,
            "assigned_admin_name": assigned_admin.name if assigned_admin else None,
            "active_strikes": strike_counts.get(driver.id, 0),
            "profile_complete": account.profile_completed_at is not None and assigned_admin is not None,
            "blacklisted": driver.blacklisted or account.blacklisted,
            "banned": driver.banned or account.banned,
            "created_at": driver.created_at.isoformat(),
        })
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/company/owner/team/{kind}")
async def company_owner_team(
    kind: str,
    search: str = Query("", max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _company_owner_operational(user, db)
    return await _company_team_list(db, organization, kind, search, limit, offset)


@router.get("/company/owner/team/{kind}/{member_id}")
async def company_owner_team_member(
    kind: str,
    member_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _company_owner_operational(user, db)
    try:
        UUID(member_id)
    except ValueError as exc:
        raise HTTPException(404, "Company team member not found.") from exc
    return await _company_team_member(db, organization, kind, member_id)


@router.get("/company/admin/drivers")
async def company_admin_drivers(
    search: str = Query("", max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _company_admin_operational(user, db)
    return await _company_team_list(
        db, organization, "drivers", search, limit, offset, user.id
    )


@router.get("/company/admin/drivers/{driver_id}")
async def company_admin_driver(
    driver_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _company_admin_operational(user, db)
    try:
        UUID(driver_id)
    except ValueError as exc:
        raise HTTPException(404, "Driver not found.") from exc
    return await _company_team_member(db, organization, "drivers", driver_id, user.id)


def _company_shipments_query(organization_id: str):
    return select(Shipment).join(User, Shipment.user_id == User.id).where(
        User.organization_id == organization_id,
    )


async def _company_shipment_summary(shipment: Shipment, db: AsyncSession) -> dict:
    candidate = shipment.candidate or {}
    driver = await db.get(FleetDriver, shipment.assigned_driver_id) if shipment.assigned_driver_id else None
    driver_user = await db.scalar(select(User).where(
        User.organization_id == (driver.organization_id if driver else None),
        func.lower(User.email) == (driver.email.lower() if driver else ""),
    )) if driver else None
    assigned_by = await db.get(User, shipment.assigned_by_user_id) if shipment.assigned_by_user_id else None
    assigned_admin = (
        await db.get(User, driver_user.assigned_admin_user_id)
        if driver_user and driver_user.assigned_admin_user_id else None
    )
    accepted_by = await db.get(User, shipment.user_id)
    organization = (
        await db.get(Organization, accepted_by.organization_id)
        if accepted_by and accepted_by.organization_id else None
    )
    cargo_ids = []
    for cargo_id in _shipment_member_ids(shipment):
        try:
            UUID(cargo_id)
        except ValueError:
            continue
        cargo_ids.append(cargo_id)
    cargo_items = (await db.scalars(select(ManualCargo).where(
        ManualCargo.id.in_(cargo_ids),
    ))).all() if cargo_ids else []
    client_ids = list(dict.fromkeys(item.owner_id for item in cargo_items))
    client_users = (await db.scalars(select(User).where(User.id.in_(client_ids)))).all() if client_ids else []
    clients_by_id = {item.id: item for item in client_users}
    client_names = list(dict.fromkeys(
        clients_by_id[item.owner_id].name
        for item in cargo_items if item.owner_id in clients_by_id
    ))
    history = shipment.status_history or []
    started_at = next((
        item.get("at") for item in history
        if isinstance(item, dict) and item.get("status") in {"heading_to_pickup", "loaded", "in_transit"}
    ), None)
    if not started_at and shipment.assigned_at:
        started_at = shipment.assigned_at.isoformat()
    completed_at = next((
        item.get("at") for item in reversed(history)
        if isinstance(item, dict) and item.get("status") == "delivered"
    ), None)
    proof = await db.scalar(select(DeliveryProof).where(
        DeliveryProof.shipment_id == shipment.id,
    ).order_by(DeliveryProof.submitted_at.desc()).limit(1))
    return {
        "id": shipment.id,
        "status": shipment.status,
        "status_history": history,
        "created_at": shipment.created_at.isoformat(),
        "started_at": started_at,
        "completed_at": completed_at,
        "route_id": shipment.route_id,
        "route_name": shipment.route_name,
        "route_version": shipment.route_version,
        "origin": shipment.origin,
        "destination": shipment.destination,
        "route_polyline": shipment.route_polyline,
        "demo_tracking": candidate.get("demo_tracking"),
        "cargo_title": candidate.get("title") or candidate.get("name") or "Cargo details unavailable",
        "cargo_category": candidate.get("category"),
        "candidate": candidate,
        "company_name": organization.name if organization else (accepted_by.organization_name if accepted_by else None),
        "client_names": client_names,
        "assigned_driver_id": shipment.assigned_driver_id,
        "assigned_driver_name": driver.name if driver else None,
        "assigned_driver_user_id": driver_user.id if driver_user else None,
        "assigned_admin_user_id": driver_user.assigned_admin_user_id if driver_user else None,
        "assigned_admin_name": assigned_admin.name if assigned_admin else None,
        "fleet_container_id": shipment.fleet_container_id,
        "assigned_by_user_id": shipment.assigned_by_user_id,
        "assigned_by_name": assigned_by.name if assigned_by else None,
        "assigned_at": shipment.assigned_at.isoformat() if shipment.assigned_at else None,
        "delivery_proof": {
            "id": proof.id,
            "status": proof.status,
            "submitted_at": proof.submitted_at.isoformat(),
            "reviewed_at": proof.reviewed_at.isoformat() if proof.reviewed_at else None,
            "review_note": proof.review_note,
        } if proof else None,
    }


@router.get("/company/owner/dashboard")
async def company_owner_dashboard(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    organization = await _company_owner_operational(user, db)
    shipments = (await db.scalars(
        _company_shipments_query(organization.id).order_by(Shipment.created_at.desc())
    )).all()
    live_statuses = {"accepted", "heading_to_pickup", "loaded", "in_transit"}
    pending_statuses = {"pending", "owner_review_pending", "cancelled"}
    admin_resolved = {"resolved_admin_strike", "resolved_admin_no_strike"}
    owner_resolved = {"resolved_owner_strike", "resolved_owner_no_strike"}
    live_deliveries = sum(
        item.status in live_statuses and bool(item.assigned_driver_id) for item in shipments
    )
    completed_deliveries = sum(item.status == "delivered" for item in shipments)
    pending_cancelled_deliveries = sum(
        item.status in pending_statuses
        or (item.status == "accepted" and not item.assigned_driver_id)
        for item in shipments
    )
    counts = {
        "total_deliveries": len(shipments),
        "live_deliveries": live_deliveries,
        "completed_deliveries": completed_deliveries,
        "pending_cancelled_deliveries": pending_cancelled_deliveries,
        "drivers": await db.scalar(select(func.count(User.id)).where(
            User.organization_id == organization.id,
            User.role == "driver",
        )) or 0,
        "admins": await db.scalar(select(func.count(User.id)).where(
            User.organization_id == organization.id,
            User.role == "organization_admin",
        )) or 0,
    }
    reports = {
        "live": await db.scalar(select(func.count(DriverReport.id)).where(
            DriverReport.organization_id == organization.id,
            DriverReport.status.in_(live_statuses),
        )) or 0,
        "resolved_by_admin": await db.scalar(select(func.count(DriverReport.id)).where(
            DriverReport.organization_id == organization.id,
            DriverReport.status.in_(admin_resolved),
        )) or 0,
        "resolved_by_owner": await db.scalar(select(func.count(DriverReport.id)).where(
            DriverReport.organization_id == organization.id,
            DriverReport.status.in_(owner_resolved),
        )) or 0,
    }
    notification_rows = (await db.scalars(select(InPortalNotification).where(
        InPortalNotification.recipient_user_id == user.id,
    ).order_by(InPortalNotification.created_at.desc()).limit(10))).all()
    return {
        "counts": counts,
        "reports": reports,
        "notifications": [{
            "id": item.id,
            "kind": item.kind,
            "title": item.title,
            "message": item.message,
            "payload": item.payload,
            "created_at": item.created_at.isoformat(),
            "read_at": item.read_at.isoformat() if item.read_at else None,
        } for item in notification_rows],
    }


@router.get("/company/owner/deliveries")
async def company_owner_deliveries(
    phase: str = Query("live", pattern="^(live|completed|pending_cancelled)$"),
    search: str = Query("", max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _company_owner_operational(user, db)
    query = _company_shipments_query(organization.id)
    rows = (await db.scalars(query.order_by(Shipment.created_at.desc()))).all()
    term = search.strip()
    result = []
    for shipment in rows:
        is_live = shipment.status in {"accepted", "heading_to_pickup", "loaded", "in_transit"} and bool(shipment.assigned_driver_id)
        is_completed = shipment.status == "delivered"
        is_pending_cancelled = shipment.status in {"pending", "owner_review_pending", "cancelled"} or (
            shipment.status == "accepted" and not shipment.assigned_driver_id
        )
        if not (
            (phase == "live" and is_live)
            or (phase == "completed" and is_completed)
            or (phase == "pending_cancelled" and is_pending_cancelled)
        ):
            continue
        candidate = shipment.candidate or {}
        summary = await _company_shipment_summary(shipment, db)
        if term and not _search_matches(
            term,
            shipment.id,
            shipment.status,
            shipment.route_name,
            candidate.get("title"),
            candidate.get("category"),
            summary["company_name"],
            *summary["client_names"],
            summary["assigned_driver_name"],
            summary["assigned_admin_name"],
        ):
            continue
        result.append(summary)
    return {"items": result[offset:offset + limit], "total": len(result), "limit": limit, "offset": offset}


@router.get("/company/owner/deliveries/{shipment_id}")
async def company_owner_delivery(
    shipment_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    organization = await _company_owner_operational(user, db)
    try:
        UUID(shipment_id)
    except ValueError as exc:
        raise HTTPException(404, "Delivery not found.") from exc
    shipment = await db.scalar(_company_shipments_query(organization.id).where(Shipment.id == shipment_id))
    if not shipment:
        raise HTTPException(404, "Delivery not found.")
    return await _company_shipment_summary(shipment, db)


@router.get("/company/admin/deliveries/{shipment_id}")
async def company_admin_delivery(
    shipment_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await _company_admin_operational(user, db)
    try:
        UUID(shipment_id)
    except ValueError as exc:
        raise HTTPException(404, "Delivery not found.") from exc
    driver_users = select(User.id).where(
        User.organization_id == user.organization_id,
        User.role == "driver",
        User.assigned_admin_user_id == user.id,
    )
    driver_ids = select(cast(FleetDriver.id, String)).join(
        User,
        (cast(User.organization_id, String) == FleetDriver.organization_id)
        & (func.lower(User.email) == func.lower(FleetDriver.email)),
    ).where(User.id.in_(driver_users))
    shipment = await db.scalar(select(Shipment).where(
        Shipment.id == shipment_id,
        Shipment.assigned_driver_id.in_(driver_ids),
    ))
    if not shipment:
        raise HTTPException(404, "Delivery not found.")
    return await _company_shipment_summary(shipment, db)


@router.get("/company/admin/dashboard")
async def company_admin_dashboard(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await _company_admin_operational(user, db)
    driver_users = select(User.id).where(
        User.organization_id == user.organization_id,
        User.role == "driver",
        User.assigned_admin_user_id == user.id,
    )
    driver_ids = select(FleetDriver.id).join(
        User,
        (cast(User.organization_id, String) == FleetDriver.organization_id)
        & (func.lower(User.email) == func.lower(FleetDriver.email)),
    ).where(User.id.in_(driver_users))
    shipment_driver_ids = select(cast(FleetDriver.id, String)).join(
        User,
        (cast(User.organization_id, String) == FleetDriver.organization_id)
        & (func.lower(User.email) == func.lower(FleetDriver.email)),
    ).where(User.id.in_(driver_users))
    pending_reports = await db.scalar(select(func.count(DriverReport.id)).where(
        DriverReport.organization_id == user.organization_id,
        DriverReport.driver_id.in_(driver_ids),
        DriverReport.status == "pending",
    )) or 0
    pending_challenges = await db.scalar(select(func.count(StrikeChallenge.id)).join(
        DriverStrike, StrikeChallenge.strike_id == DriverStrike.id,
    ).where(
        DriverStrike.organization_id == user.organization_id,
        DriverStrike.driver_id.in_(driver_ids),
        StrikeChallenge.status == "pending",
    )) or 0
    return {
        "counts": {
            "drivers": await db.scalar(select(func.count(User.id)).where(
                User.id.in_(driver_users),
            )) or 0,
            "pending_cargo_requests": await db.scalar(select(func.count(DriverCargoRequest.id)).where(
                DriverCargoRequest.organization_id == user.organization_id,
                DriverCargoRequest.driver_user_id.in_(driver_users),
                DriverCargoRequest.status == "pending",
            )) or 0,
            "live_reports": pending_reports,
            "pending_strike_challenges": pending_challenges,
            "reports_requiring_action": pending_reports + pending_challenges,
            "current_deliveries": await db.scalar(select(func.count(Shipment.id)).where(
                Shipment.assigned_driver_id.in_(shipment_driver_ids),
                Shipment.status.in_(["accepted", "heading_to_pickup", "loaded", "in_transit"]),
            )) or 0,
        },
        "notifications": [{
            "id": item.id,
            "kind": item.kind,
            "title": item.title,
            "message": item.message,
            "payload": item.payload,
            "created_at": item.created_at.isoformat(),
            "read_at": item.read_at.isoformat() if item.read_at else None,
        } for item in (await db.scalars(select(InPortalNotification).where(
            InPortalNotification.recipient_user_id == user.id,
        ).order_by(InPortalNotification.created_at.desc()).limit(10))).all()],
    }


@router.get("/company/admin/deliveries")
async def company_admin_deliveries(
    phase: str = Query("live", pattern="^(live|completed|pending_cancelled)$"),
    search: str = Query("", max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await _company_admin_operational(user, db)
    driver_users = select(User.id).where(
        User.organization_id == user.organization_id,
        User.role == "driver",
        User.assigned_admin_user_id == user.id,
    )
    driver_ids = select(cast(FleetDriver.id, String)).join(
        User,
        (cast(User.organization_id, String) == FleetDriver.organization_id)
        & (func.lower(User.email) == func.lower(FleetDriver.email)),
    ).where(User.id.in_(driver_users))
    rows = (await db.scalars(select(Shipment).where(
        Shipment.assigned_driver_id.in_(driver_ids),
    ).order_by(Shipment.created_at.desc()))).all()
    term = search.strip()
    results = []
    for shipment in rows:
        is_live = shipment.status in {"accepted", "heading_to_pickup", "loaded", "in_transit"} and bool(shipment.assigned_driver_id)
        is_completed = shipment.status == "delivered"
        is_pending_cancelled = shipment.status in {"pending", "owner_review_pending", "cancelled"} or (
            shipment.status == "accepted" and not shipment.assigned_driver_id
        )
        if not (
            (phase == "live" and is_live)
            or (phase == "completed" and is_completed)
            or (phase == "pending_cancelled" and is_pending_cancelled)
        ):
            continue
        candidate = shipment.candidate or {}
        summary = await _company_shipment_summary(shipment, db)
        if term and not _search_matches(
            term,
            shipment.id,
            shipment.status,
            shipment.route_name,
            candidate.get("title"),
            candidate.get("category"),
            summary["company_name"],
            *summary["client_names"],
            summary["assigned_driver_name"],
            summary["assigned_admin_name"],
        ):
            continue
        results.append(summary)
    return {"items": results[offset:offset + limit], "total": len(results), "limit": limit, "offset": offset}
@router.put("/platform/companies/{organization_id}/review")
async def review_company(organization_id: str, payload: CompanyReview, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    require_platform_owner(user)
    try: UUID(organization_id)
    except ValueError: raise HTTPException(400, "Invalid company ID.")
    org = await db.scalar(select(Organization).where(Organization.id == organization_id).with_for_update())
    if not org: raise HTTPException(404, "Company not found.")
    if org.banned:
        raise HTTPException(409, "A permanent company ban cannot be changed.")
    old_status = org.status
    if payload.decision == "blacklist" and old_status == "blacklisted":
        raise HTTPException(409, "This company is already blacklisted.")
    if payload.decision == "approve":
        if org.approval_status != "pending":
            raise HTTPException(409, "This company registration has already been decided.")
        org.approval_status = "approved"
        org.status = "pending_profile_review"
    elif payload.decision == "reject":
        if org.approval_status != "pending":
            raise HTTPException(409, "This company registration has already been decided.")
        org.approval_status = "denied"
        org.status = "rejected"
    elif payload.decision == "blacklist":
        org.blacklist_previous_status = org.status
        org.status = "blacklisted"
    elif payload.decision == "restore":
        if old_status != "blacklisted":
            raise HTTPException(409, "A denied company registration cannot be restored.")
        org.status = (
            org.blacklist_previous_status or "active"
        )
        org.blacklist_previous_status = None
    org.reviewed_by = user.id; org.reviewed_at = datetime.now(timezone.utc)
    if payload.decision == "blacklist" or (payload.decision == "restore" and old_status == "blacklisted"):
        db.add(BlacklistEvent(target_type="company", target_id=org.id, organization_id=org.id,
            action="blacklisted" if payload.decision == "blacklist" else "reinstated",
            reason=payload.note, actor_user_id=user.id))
    await audit(db,user,payload.decision,"organization",org.id,org.id,{"note":payload.note})
    owner = await db.get(User, org.owner_user_id)
    if owner: await notify(db, owner.id, org.id, "company_status", "Company status updated", f"Your company '{org.name}' is now {org.status}.", {"status":org.status})
    await db.commit()
    return {"id":org.id,"status":org.status}

@router.put("/company/profile")
async def update_company_profile(payload: CompanyProfile, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "organization_owner" or not user.organization_id: raise HTTPException(403, "Company owner access required.")
    org = await db.get(Organization, user.organization_id)
    if not org or org.status not in {"pending_profile_review", "active"}: raise HTTPException(409, "Company profile cannot be edited in the current status.")
    for kind, value in (("gstin", payload.gstin), ("cin", payload.cin)):
        if value:
            try:
                fingerprint = identity_fingerprint(kind, value)
            except ValueError as exc:
                raise HTTPException(503, "Identity-based ban protections are not configured.") from exc
            if await db.scalar(select(BanIdentity.id).where(BanIdentity.fingerprint == fingerprint)):
                raise HTTPException(409, "This company cannot be registered.")
    profile_update = payload.model_dump()
    for private_identifier in ("gstin", "cin"):
        if not profile_update[private_identifier] and (org.profile or {}).get(private_identifier):
            profile_update[private_identifier] = org.profile[private_identifier]
    org.profile = {**(org.profile or {}), **profile_update}
    complete = company_profile_complete(org)
    org.profile = {**org.profile, "profile_submitted": complete}
    subscription = await _active_subscription(db, org.id)
    org.status = (
        "active"
        if org.approval_status == "approved" and complete and subscription
        else "pending_profile_review"
    )
    await db.commit()
    return {
        "id": org.id,
        "status": org.status,
        "profile_complete": complete,
        "profile": public_company_profile(org.profile),
    }

@router.get("/notifications")
async def list_notifications(unread_only: bool = False, limit: int = Query(50,ge=1,le=200), user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    stmt = select(InPortalNotification).where(InPortalNotification.recipient_user_id == user.id)
    if unread_only: stmt = stmt.where(InPortalNotification.read_at.is_(None))
    rows = (await db.scalars(stmt.order_by(InPortalNotification.created_at.desc()).limit(limit))).all()
    unread = await db.scalar(select(func.count(InPortalNotification.id)).where(InPortalNotification.recipient_user_id == user.id, InPortalNotification.read_at.is_(None)))
    return {"unread_count":unread or 0,"items":[{"id":x.id,"kind":x.kind,"title":x.title,"message":x.message,"payload":x.payload,"read_at":x.read_at.isoformat() if x.read_at else None,"created_at":x.created_at.isoformat()} for x in rows]}

@router.post("/notifications/read-all")
async def mark_all_notifications_read(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Mark only the authenticated user's notifications as read."""
    now = datetime.now(timezone.utc)
    rows = (await db.scalars(select(InPortalNotification).where(
        InPortalNotification.recipient_user_id == user.id,
        InPortalNotification.read_at.is_(None),
    ).with_for_update())).all()
    for item in rows:
        item.read_at = now
    await db.commit()
    return {"updated": len(rows), "read": True}


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    item = await db.scalar(select(InPortalNotification).where(InPortalNotification.id == notification_id, InPortalNotification.recipient_user_id == user.id).with_for_update())
    if not item: raise HTTPException(404,"Notification not found.")
    item.read_at = item.read_at or datetime.now(timezone.utc); await db.commit()
    return {"id":item.id,"read":True}

@router.get("/driver/cargo")
async def driver_available_cargo(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "driver":
        raise HTTPException(403, "Driver account required.")
    raise HTTPException(410, "Use verified route matching in the Driver Find Cargo portal.")

@router.post("/driver/cargo/{cargo_id}/request",status_code=201)
async def request_cargo(
    cargo_id: str,
    payload: DriverCargoRequestInput,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "driver" or not user.organization_id or not user.assigned_admin_user_id:
        raise HTTPException(403, "Completed Driver account required.")
    try:
        UUID(cargo_id)
    except ValueError as exc:
        raise HTTPException(404, "Cargo not found.") from exc
    organization = await db.get(Organization, user.organization_id)
    if not organization or organization.status != "active" or not await _active_subscription(db, organization.id):
        raise HTTPException(403, "Company is not active.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.organization_id == organization.id,
        FleetDriver.email == user.email.lower(),
        FleetDriver.banned.is_(False),
        FleetDriver.blacklisted.is_(False),
    ))
    if not driver:
        raise HTTPException(403, "An active Company Driver profile is required.")
    run = await db.scalar(select(MatchRun).where(
        MatchRun.id == str(payload.match_run_id),
        MatchRun.user_id == user.id,
    ))
    if not run:
        raise HTTPException(404, "Verified cargo search not found.")
    response = run.response or {}
    route_plan_id = response.get("route_plan_shipment_id")
    candidate = next(
        (item for item in response.get("candidates", []) if item.get("id") == cargo_id),
        None,
    )
    route = response.get("route") or {}
    if (
        not candidate
        or candidate.get("source_type") != "manual"
        or candidate.get("eligible") != "pass"
        or route.get("verified") is not True
        or route.get("id") != run.route_id
        or route.get("version") != run.route_version
    ):
        raise HTTPException(409, "Only a verified, eligible client listing from this route search can be requested.")
    checks = candidate.get("checks") or []
    combined_check = next((item for item in checks if item.get("rule_code") == "total_excursion"), None)
    if (
        not combined_check
        or combined_check.get("verdict") != "pass"
        or not isinstance(combined_check.get("value"), (int, float))
        or combined_check["value"] > OFF_ROUTE_CAP_KM
    ):
        raise HTTPException(409, f"The combined road detour is not verified within the {OFF_ROUTE_CAP_KM:g} km total limit.")
    route_plan = await db.scalar(select(Shipment).where(
        Shipment.id == route_plan_id,
        Shipment.assigned_driver_id == driver.id,
        Shipment.route_id == run.route_id,
        Shipment.route_version == run.route_version,
        Shipment.status.notin_(["delivered", "cancelled"]),
    ))
    if not route_plan or route_plan.route_polyline != route.get("polyline"):
        raise HTTPException(409, "The original assigned route has changed. Run Find Cargo again.")
    cargo_row = (await db.execute(
        select(ManualCargo, User)
        .join(User, ManualCargo.owner_id == User.id)
        .where(
            ManualCargo.id == cargo_id,
            ManualCargo.assignment_status == "open",
            ManualCargo.expires_at.is_not(None),
            ManualCargo.expires_at > datetime.now(timezone.utc),
            User.role == "client",
            User.approval_status == "approved",
            User.banned.is_(False),
            User.blacklisted.is_(False),
        )
        .with_for_update()
    )).first()
    if not cargo_row:
        raise HTTPException(409, "This client listing is expired, restricted, or no longer available.")
    cargo, cargo_owner = cargo_row
    existing = await db.scalar(select(DriverCargoRequest).where(DriverCargoRequest.driver_user_id == user.id,DriverCargoRequest.cargo_id == cargo.id))
    if existing: raise HTTPException(409,"You have already requested this cargo.")
    item=DriverCargoRequest(
        organization_id=organization.id,
        driver_user_id=user.id,
        cargo_id=cargo.id,
        match_run_id=run.id,
        route_plan_shipment_id=route_plan.id,
    )
    db.add(item)
    await db.flush()
    assigned_admin = await db.scalar(select(User).where(
        User.id == user.assigned_admin_user_id,
        User.organization_id == organization.id,
        User.role == "organization_admin",
        User.banned.is_(False),
        User.blacklisted.is_(False),
    ))
    if not assigned_admin:
        raise HTTPException(409, "Your assigned Company Admin is no longer available.")
    await notify(
        db,
        assigned_admin.id,
        organization.id,
        "cargo_request",
        "New driver cargo request",
        f"{user.name} requested {cargo.title}.",
        {"request_id": item.id, "cargo_id": cargo.id, "driver_user_id": user.id},
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "A request for this cargo already exists.") from exc
    return {"id": item.id, "status": item.status, "request_id": item.id}

@router.get("/driver/cargo-requests")
async def driver_cargo_requests(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "Driver account required.")
    rows = (await db.execute(
        select(DriverCargoRequest, ManualCargo)
        .join(ManualCargo, DriverCargoRequest.cargo_id == ManualCargo.id)
        .where(
            DriverCargoRequest.driver_user_id == user.id,
            DriverCargoRequest.organization_id == user.organization_id,
        )
        .order_by(DriverCargoRequest.requested_at.desc())
    )).all()
    return [{
        "id": request.id,
        "cargo_id": cargo.id,
        "cargo_title": cargo.title,
        "category": cargo.category,
        "status": request.status,
        "requested_at": request.requested_at.isoformat(),
        "reviewed_at": request.reviewed_at.isoformat() if request.reviewed_at else None,
        "review_note": request.review_note,
    } for request, cargo in rows]

@router.post("/driver/cargo-requests/{request_id}/cancel")
async def cancel_driver_cargo_request(request_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "Driver account required.")
    item = await db.scalar(select(DriverCargoRequest).where(
        DriverCargoRequest.id == request_id,
        DriverCargoRequest.driver_user_id == user.id,
        DriverCargoRequest.organization_id == user.organization_id,
    ).with_for_update())
    if not item:
        raise HTTPException(404, "Cargo request not found.")
    if item.status != "pending":
        raise HTTPException(409, "Only pending cargo requests can be cancelled.")
    item.status = "cancelled"
    item.reviewed_at = datetime.now(timezone.utc)
    item.review_note = "Cancelled by driver."
    await db.commit()
    return {"id": item.id, "status": item.status}

@router.get("/company/cargo-requests")
async def company_cargo_requests(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "organization_admin" or not user.organization_id:
        raise HTTPException(403, "Only Company Admins can review Driver cargo requests.")
    rows = (await db.execute(
        select(DriverCargoRequest, User, ManualCargo)
        .join(User, DriverCargoRequest.driver_user_id == User.id)
        .join(ManualCargo, DriverCargoRequest.cargo_id == ManualCargo.id)
        .where(
            DriverCargoRequest.organization_id == user.organization_id,
            User.assigned_admin_user_id == user.id,
        )
        .order_by(DriverCargoRequest.requested_at.desc())
    )).all()
    results = []
    for request, driver_user, cargo in rows:
        run = await db.get(MatchRun, request.match_run_id) if request.match_run_id else None
        match = next(
            (item for item in (run.response or {}).get("candidates", []) if item.get("id") == cargo.id),
            None,
        ) if run else None
        results.append({
            "id": request.id,
            "driver_user_id": driver_user.id,
            "driver_name": driver_user.name,
            "cargo_id": cargo.id,
            "cargo_title": cargo.title,
            "category": cargo.category,
            "weight_kg": cargo.weight_kg,
            "pickup": cargo.pickup,
            "drop": cargo.drop,
            "status": request.status,
            "requested_at": request.requested_at.isoformat(),
            "reviewed_by": request.reviewed_by,
            "reviewed_at": request.reviewed_at.isoformat() if request.reviewed_at else None,
            "review_note": request.review_note,
            "route_name": ((run.response or {}).get("route") or {}).get("name") if run else None,
            "route_plan_shipment_id": request.route_plan_shipment_id,
            "match": match,
        })
    return results

@router.post("/company/cargo-requests/{request_id}/review")
async def review_cargo_request(request_id: str,payload: CargoDecision,user: User = Depends(current_user),db: AsyncSession = Depends(get_db)):
    if user.role != "organization_admin" or not user.organization_id:
        raise HTTPException(403, "Only Company Admins can review Driver cargo requests.")
    organization = await db.scalar(select(Organization).where(
        Organization.id == user.organization_id,
    ).with_for_update())
    if not organization or organization.status != "active" or not await _active_subscription(db, organization.id):
        raise HTTPException(403, "Company operations are not active.")
    item=await db.scalar(select(DriverCargoRequest).where(
        DriverCargoRequest.id == request_id,
        DriverCargoRequest.organization_id == organization.id,
    ).with_for_update())
    if not item: raise HTTPException(404,"Cargo request not found in your company.")
    if item.status != "pending": raise HTTPException(409,"This request has already been reviewed.")
    driver_user = await db.scalar(select(User).where(
        User.id == item.driver_user_id,
        User.organization_id == organization.id,
        User.role == "driver",
        User.assigned_admin_user_id == user.id,
        User.banned.is_(False),
        User.blacklisted.is_(False),
    ).with_for_update())
    if not driver_user:
        raise HTTPException(404, "Cargo request not found in your assigned Driver team.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.organization_id == organization.id,
        func.lower(FleetDriver.email) == driver_user.email.lower(),
    ).with_for_update())
    if not driver or driver.banned or driver.blacklisted:
        raise HTTPException(409, "The Driver is restricted and cannot be assigned cargo.")
    cargo = await db.scalar(select(ManualCargo).where(
        ManualCargo.id == item.cargo_id,
    ).with_for_update())
    if not cargo:
        raise HTTPException(404, "Requested cargo no longer exists.")
    run = await db.scalar(select(MatchRun).where(
        MatchRun.id == item.match_run_id,
        MatchRun.user_id == driver_user.id,
    )) if item.match_run_id else None
    if not run:
        raise HTTPException(409, "The route search attached to this request is no longer available.")
    match_response = run.response or {}
    candidate = next(
        (row for row in match_response.get("candidates", []) if row.get("id") == cargo.id),
        None,
    )
    route = match_response.get("route") or {}
    base_shipment = await db.scalar(select(Shipment).where(
        Shipment.id == item.route_plan_shipment_id,
        Shipment.assigned_driver_id == driver.id,
        Shipment.route_id == run.route_id,
        Shipment.route_version == run.route_version,
        Shipment.status.notin_(["delivered", "cancelled"]),
    ).with_for_update()) if item.route_plan_shipment_id else None
    if (
        not candidate
        or candidate.get("source_type") != "manual"
        or route.get("verified") is not True
        or route.get("id") != run.route_id
        or route.get("version") != run.route_version
        or not base_shipment
        or base_shipment.route_polyline != route.get("polyline")
    ):
        raise HTTPException(409, "The original verified route or cargo match has changed.")
    if payload.decision == "approve":
        if cargo.assignment_status != "open" or cargo.assigned_driver_id:
            raise HTTPException(409, "This client listing has already been assigned or is no longer available.")
        if candidate.get("eligible") != "pass":
            raise HTTPException(409, "Only cargo that passed every verified hard check can be approved.")
        combined_check = next(
            (check for check in candidate.get("checks", []) if check.get("rule_code") == "total_excursion"),
            None,
        )
        if (
            not combined_check
            or combined_check.get("verdict") != "pass"
            or not isinstance(combined_check.get("value"), (int, float))
            or combined_check["value"] > OFF_ROUTE_CAP_KM
        ):
            raise HTTPException(409, f"The complete road detour does not satisfy the {OFF_ROUTE_CAP_KM:g} km total limit.")
        if cargo.expires_at is None or cargo.expires_at <= datetime.now(timezone.utc):
            raise HTTPException(409, "This client listing has expired.")
        cargo_owner = await db.get(User, cargo.owner_id)
        if (
            not cargo_owner
            or cargo_owner.role != "client"
            or cargo_owner.approval_status != "approved"
            or cargo_owner.banned
            or cargo_owner.blacklisted
        ):
            raise HTTPException(409, "This client listing is no longer available for assignment.")
        container_id = match_response.get("truck_container_id")
        container = await db.scalar(select(FleetContainer).where(
            FleetContainer.id == container_id,
            FleetContainer.organization_id == organization.id,
            FleetContainer.driver_id == driver.id,
        ))
        if not container or container.truck != match_response.get("truck"):
            raise HTTPException(409, "The Driver's assigned truck changed after the cargo search. Run Find Cargo again.")
        active = (await db.scalars(select(Shipment).where(
            Shipment.assigned_driver_id == driver.id,
            Shipment.route_id == run.route_id,
            Shipment.status.notin_(["delivered", "cancelled"]),
        ).with_for_update())).all()
        active_extra = [shipment for shipment in active if shipment.id != base_shipment.id]
        caps = trip_caps(float(route.get("distance_km") or 0))
        if len(active_extra) >= caps["max_jobs_total"]:
            raise HTTPException(409, "The Driver has reached the route's total additional-cargo limit.")
        if caps["max_jobs_per_day"] is not None:
            pickup_start = candidate.get("pickup_window_start")
            if not pickup_start:
                raise HTTPException(409, "Pickup date is missing; the daily route limit cannot be verified.")
            try:
                pickup_dt = datetime.fromisoformat(str(pickup_start).replace("Z", "+00:00"))
                pickup_day = (pickup_dt.astimezone(IST) if pickup_dt.tzinfo else pickup_dt.replace(tzinfo=IST)).date()
                same_day = 0
                for existing_shipment in active_extra:
                    old_start = (existing_shipment.candidate or {}).get("pickup_window_start")
                    if not old_start:
                        raise HTTPException(409, "An existing active cargo assignment has no verifiable pickup date.")
                    old_dt = datetime.fromisoformat(str(old_start).replace("Z", "+00:00"))
                    old_day = (old_dt.astimezone(IST) if old_dt.tzinfo else old_dt.replace(tzinfo=IST)).date()
                    same_day += int(old_day == pickup_day)
            except ValueError as exc:
                raise HTTPException(409, "Pickup date could not be verified against the route limit.") from exc
            if same_day >= caps["max_jobs_per_day"]:
                raise HTTPException(409, "The Driver has reached the route's per-day cargo limit.")
        cargo.assigned_driver_id = driver_user.id
        cargo.assignment_status = "assigned"
        now = datetime.now(timezone.utc)
        item.status = "approved"
        shipment = Shipment(
            user_id=user.id,
            run_id=run.id,
            candidate_id=cargo.id,
            route_id=route["id"],
            route_version=run.route_version,
            route_name=route["name"],
            origin=route["origin"],
            destination=route["destination"],
            route_polyline=route["polyline"],
            candidate=candidate,
            status="accepted",
            status_history=[{"status": "accepted", "at": now.isoformat()}],
            assigned_driver_id=driver.id,
            fleet_container_id=container.id,
            assigned_by_user_id=user.id,
            assigned_at=now,
        )
        db.add(shipment)
        await db.flush()
    else:
        item.status = "rejected"
    item.reviewed_by=user.id
    item.reviewed_at=datetime.now(timezone.utc)
    item.review_note=payload.note
    await notify(
        db,
        item.driver_user_id,
        organization.id,
        "cargo_request_decision",
        "Cargo request reviewed",
        f"Your cargo request was {item.status}.",
        {
            "request_id": item.id,
            "cargo_id": item.cargo_id,
            "status": item.status,
            "shipment_id": shipment.id if payload.decision == "approve" else None,
        },
    )
    if payload.decision == "approve":
        await notify(
            db,
            cargo_owner.id,
            organization.id,
            "cargo_assigned",
            "Client cargo assigned",
            f"Your cargo listing {cargo.title} was assigned to a Company Driver.",
            {"cargo_id": cargo.id, "shipment_id": shipment.id},
        )
    await audit(
        db,
        user,
        "cargo_request_" + payload.decision,
        "driver_cargo_request",
        item.id,
        organization.id,
        {"driver_user_id": item.driver_user_id, "cargo_id": item.cargo_id, "note": payload.note},
    )
    await db.commit()
    return {
        "id": item.id,
        "status": item.status,
        "reviewed_by": user.id,
        "reviewed_at": item.reviewed_at.isoformat(),
        "shipment_id": shipment.id if payload.decision == "approve" else None,
    }

@router.get("/driver/assignments")
async def driver_assignments(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "Driver account required.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.organization_id == user.organization_id,
        func.lower(FleetDriver.email) == user.email.lower(),
    ))
    if not driver:
        raise HTTPException(404, "Driver profile not found.")
    shipment_cargo_ids = select(Shipment.candidate_id).where(
        Shipment.assigned_driver_id == driver.id,
        Shipment.status.notin_(["delivered", "cancelled"]),
    )
    rows = (await db.scalars(select(ManualCargo).where(
        ManualCargo.id.in_(shipment_cargo_ids),
        ManualCargo.assigned_driver_id == user.id,
        ManualCargo.assignment_status == "assigned",
    ).order_by(ManualCargo.created_at.desc()))).all()
    return [{"id":c.id,"title":c.title,"category":c.category,"weight_kg":c.weight_kg,
             "pickup":c.pickup,"drop":c.drop,"hazardous":c.hazardous,"assignment_status":c.assignment_status}
            for c in rows]

@router.get("/platform/audit")
async def platform_audit(limit: int = Query(100,ge=1,le=500),user: User=Depends(current_user),db:AsyncSession=Depends(get_db)):
    if not is_platform_owner(user): raise HTTPException(403,"Platform-owner access required.")
    rows=(await db.scalars(select(PlatformAuditLog).order_by(PlatformAuditLog.created_at.desc()).limit(limit))).all()
    return [{"id":x.id,"actor_user_id":x.actor_user_id,"organization_id":x.organization_id,"action":x.action,"entity_type":x.entity_type,"entity_id":x.entity_id,"details":x.details,"created_at":x.created_at.isoformat()} for x in rows]
