from datetime import datetime, timezone
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db import get_db
from app.models import User, Organization, FleetDriver, DemoSubscription
from app.authentication.security import decode_access_token
from app.config import settings

_bearer = HTTPBearer(auto_error=False)

def company_profile_complete(organization: Organization) -> bool:
    profile = organization.profile or {}
    headquarters = profile.get("headquarters_address")
    branch_same = profile.get("branch_office_same_as_headquarters") is True
    branch = headquarters if branch_same else profile.get("branch_office_address")
    logo = profile.get("logo_data_url")
    return bool(
        organization.name.strip()
        and isinstance(logo, str)
        and logo.startswith("data:image/jpeg;base64,")
        and isinstance(headquarters, str)
        and headquarters.strip()
        and isinstance(branch, str)
        and branch.strip()
    )


async def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    user_id = decode_access_token(credentials.credentials) if credentials else None
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Valid bearer token required.")
    user = await db.scalar(select(User).where(User.id == user_id))
    if not user:
        raise HTTPException(status_code=401, detail="Account no longer exists.")
    if user.banned:
        raise HTTPException(status_code=403, detail="This account is permanently banned.")
    if user.blacklisted:
        raise HTTPException(status_code=403, detail="This account is blacklisted. Contact your company administrator.")
    notification_access = request.url.path == "/api/notifications" or request.url.path.startswith("/api/notifications/")
    if user.organization_id:
        organization = await db.get(Organization, user.organization_id)
        if organization and (organization.banned or organization.status in {"blacklisted", "banned"}):
            raise HTTPException(status_code=403, detail="This company is permanently restricted.")
        if organization and organization.status == "rejected" and not notification_access:
            raise HTTPException(status_code=403, detail="This company registration was denied.")
        if organization and user.role not in PLATFORM_ROLES:
            path = request.url.path
            setup_paths = {
                "/api/profiles/me",
                "/api/profiles/company",
                "/api/companies",
                "/api/company/profile",
                "/api/company/access",
                "/api/company/owner/profile",
                "/api/company/admin/profile",
                "/api/driver/profile",
                "/api/driver/profile/complete",
                "/api/company/branding",
                "/api/company/requests/branding",
                "/api/company/requests/details",
                "/api/billing/subscription",
                "/api/billing/subscription/cancel",
                "/api/notifications",
                "/api/notifications/read-all",
            }
            setup_access = path in setup_paths or path.startswith((
                "/api/notifications/",
                "/api/auth/mfa",
                "/api/auth/phone/change/",
            ))
            profile = organization.profile or {}
            if user.role == "organization_owner":
                profile_complete = company_profile_complete(organization)
            elif user.role == "organization_admin":
                member_profile = user.profile or {}
                profile_complete = all(
                    isinstance(member_profile.get(field), str) and bool(member_profile[field].strip())
                    for field in ("current_address", "permanent_address")
                )
            elif user.role == "driver":
                driver = await db.scalar(select(FleetDriver).where(
                    FleetDriver.organization_id == organization.id,
                    FleetDriver.email == user.email.lower(),
                ))
                profile_complete = bool(
                    driver
                    and user.phone_verified
                    and user.profile_completed_at
                    and user.assigned_admin_user_id
                )
                if user.assigned_admin_user_id:
                    assigned_admin = await db.scalar(select(User.id).where(
                        User.id == user.assigned_admin_user_id,
                        User.organization_id == organization.id,
                        User.role == "organization_admin",
                        User.banned.is_(False),
                        User.blacklisted.is_(False),
                    ))
                    profile_complete = profile_complete and bool(assigned_admin)
            elif user.role in {"organization_manager", "organization_staff", "cargo_owner"}:
                profile_complete = profile.get("profile_submitted") is True and all(
                    isinstance(profile.get(field), str) and profile[field].strip()
                    for field in ("legal_name", "registered_address", "contact_email", "contact_phone")
                )
            else:
                profile_complete = False
            subscription_id = await db.scalar(select(DemoSubscription.id).where(
                DemoSubscription.organization_id == organization.id,
                DemoSubscription.status == "active",
                DemoSubscription.current_period_end > datetime.now(timezone.utc),
            ))
            if not setup_access and (
                organization.status != "active"
                or organization.approval_status != "approved"
                or not profile_complete
                or not subscription_id
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Company operations require an approved complete profile and an active subscription.",
                )
    if user.role == "client" and user.approval_status != "approved":
        if not notification_access:
            detail = (
                "This client registration was denied."
                if user.approval_status == "denied"
                else "This client registration is awaiting Platform Owner approval."
            )
            raise HTTPException(status_code=403, detail=detail)
    if user.role == "client":
        path = request.url.path
        client_setup_access = path in {
            "/api/profiles/me",
            "/api/billing/subscription",
            "/api/billing/subscription/cancel",
            "/api/billing/plan-prices",
            "/api/notifications",
            "/api/notifications/read-all",
        } or path.startswith(("/api/notifications/", "/api/auth/mfa", "/api/auth/phone/change/"))
        profile = user.profile or {}
        profile_complete = bool(
            isinstance(profile.get("headquarters_address"), str)
            and profile["headquarters_address"].strip()
            and user.profile_completed_at
        )
        active_subscription = await db.scalar(
            select(DemoSubscription.id).where(
                DemoSubscription.scope_key == f"user:{user.id}",
                DemoSubscription.status == "active",
                DemoSubscription.current_period_end > datetime.now(timezone.utc),
            )
        )
        if not client_setup_access and (not profile_complete or not active_subscription):
            raise HTTPException(
                status_code=403,
                detail="Client operations require a complete profile and an active subscription.",
            )
    if user.role == "driver" and user.organization_id:
        driver = await db.scalar(select(FleetDriver).where(
            FleetDriver.organization_id == user.organization_id,
            FleetDriver.email == user.email.lower(),
        ))
        if driver and (driver.banned or driver.blacklisted):
            raise HTTPException(
                status_code=403,
                detail="This driver profile is restricted. Contact your company administrator.",
            )
    if user.role in {"platform_owner", "platform_admin", "admin"}:
        owner_email = settings.PLATFORM_OWNER_EMAIL.strip().lower()
        if not owner_email or not settings.PLATFORM_OWNER_PASSWORD or user.email.lower() != owner_email:
            raise HTTPException(status_code=403, detail="Platform access is restricted to the configured owner account.")
    return user

COMPANY_ROLES = {"organization_owner", "organization_admin", "organization_manager", "organization_staff", "cargo_owner"}
PLATFORM_ROLES = {"platform_owner", "platform_admin", "admin"}

async def organization_owner(user: User = Depends(current_user)) -> User:
    if user.role not in COMPANY_ROLES | PLATFORM_ROLES:
        raise HTTPException(status_code=403, detail="Company portal access required.")
    return user

async def company_or_driver(user: User = Depends(current_user)) -> User:
    """Block client accounts from company/driver operational APIs."""
    if user.role not in COMPANY_ROLES | PLATFORM_ROLES | {"driver"}:
        raise HTTPException(status_code=403, detail="This portal is not available to your account.")
    return user
