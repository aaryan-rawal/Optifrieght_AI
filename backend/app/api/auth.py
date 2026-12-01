from datetime import datetime, timedelta, timezone
import secrets
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, or_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import User, RegistrationOTP, Organization, InPortalNotification, FleetDriver, MfaLoginChallenge, BanIdentity, DemoSubscription
from app.schemas import AdminIdentityEnrollmentIn, RegisterStartIn, RegisterVerifyIn, PhoneChangeStartIn, LoginIn, MfaCodeIn, MfaDisableIn, MfaLoginIn
from app.authentication.security import hash_password, verify_password, create_access_token
from app.services.integrations.identity import identity_fingerprint, registration_fingerprints
from app.authentication.mfa import (
    decrypt_totp_secret,
    encrypt_totp_secret,
    encryption_available,
    generate_recovery_codes,
    generate_totp_secret,
    recovery_code_index,
    totp_uri,
    verify_totp,
)
from app.authentication.dependencies import current_user
from app.config import settings
from app.role_hierarchy import portal_tier
from app.domain.plans import canonical_plan
from app.services.otp_verification import (
    OTPAttemptsExceeded,
    OTPDeliveryFailure,
    OTPInvalid,
    OTPNotConfigured,
    OTPRateLimited,
    consume_challenge,
    otp_configuration_ready,
    start_challenge,
)

router = APIRouter(prefix="/auth", tags=["authentication"])

def _decrypt_mfa_secret(encrypted: str) -> str:
    try:
        return decrypt_totp_secret(encrypted)
    except RuntimeError as exc:
        raise HTTPException(503, detail=str(exc)) from exc

def user_payload(user: User) -> dict:
    return {"id": user.id, "email": user.email, "phone": user.phone, "phone_verified": user.phone_verified,
            "name": user.name, "role": user.role, "tier": canonical_plan(user.tier), "portal_tier": portal_tier(user.role),
            "organization_id": user.organization_id, "organization_name": user.organization_name,
            "approval_status": user.approval_status}

def session_payload(user: User) -> dict:
    return {"token": create_access_token(user.id), "user": user_payload(user)}

def _admin_profile_complete(user: User) -> bool:
    profile = user.profile or {}
    return all(
        isinstance(profile.get(field), str) and bool(profile[field].strip())
        for field in ("current_address", "permanent_address")
    )


def _otp_challenge_response(challenge: dict) -> dict:
    return {
        "challenge_id": challenge["challenge_id"],
        "expires_in_seconds": challenge["expires_in_seconds"],
        "resend_after_seconds": challenge["resend_after_seconds"],
        "delivery_status": "pending",
    }


async def _invalidate_otp_challenge(db: AsyncSession, challenge_id: str) -> None:
    challenge = await db.scalar(
        select(RegistrationOTP)
        .where(RegistrationOTP.id == challenge_id)
        .with_for_update()
    )
    if challenge and not challenge.consumed:
        challenge.consumed = True
        await db.commit()


@router.post("/register/start", status_code=202)
async def register_start(payload: RegisterStartIn, db: AsyncSession = Depends(get_db)):
    if not otp_configuration_ready():
        raise HTTPException(503, "Phone verification is not configured on the server.")
    email = str(payload.email).lower().strip()
    phone = payload.phone
    try:
        identity_rows = registration_fingerprints(
            email, phone, payload.aadhaar_number, payload.pan_number, payload.license_number
        )
    except ValueError as exc:
        raise HTTPException(503, "Identity-based registration restrictions are not configured.") from exc
    banned_identity = await db.scalar(
        select(BanIdentity.id).where(
            BanIdentity.fingerprint.in_([fingerprint for _, fingerprint in identity_rows])
        ).limit(1)
    )
    if banned_identity:
        raise HTTPException(409, "This account cannot be registered.")
    if payload.account_type == "driver" and payload.admin_user_id is not None:
        organization = await db.get(Organization, payload.organization_id)
        if (
            not organization
            or organization.status != "active"
            or organization.approval_status != "approved"
            or not await db.scalar(select(DemoSubscription.id).where(
                DemoSubscription.organization_id == organization.id,
                DemoSubscription.status == "active",
                DemoSubscription.current_period_end > datetime.now(timezone.utc),
            ))
        ):
            raise HTTPException(404, "Company not found.")
        admin = await db.get(User, str(payload.admin_user_id))
        if (
            not admin
            or admin.organization_id != organization.id
            or admin.role != "organization_admin"
            or admin.approval_status != "approved"
            or admin.banned
            or admin.blacklisted
            or not _admin_profile_complete(admin)
        ):
            raise HTTPException(409, "Select an active Company Admin with a complete profile.")
        assigned_count = await db.scalar(select(func.count(User.id)).where(
            User.organization_id == organization.id,
            User.role == "driver",
            User.assigned_admin_user_id == admin.id,
        )) or 0
        if assigned_count >= 200:
            raise HTTPException(409, "This Company Admin has reached the 200-driver limit.")
    account_exists = email == settings.PLATFORM_OWNER_EMAIL.strip().lower() or bool(
        await db.scalar(
            select(User.id).where(
                or_(func.lower(User.email) == email, User.phone == phone)
            )
        )
    )
    if account_exists:
        raise HTTPException(
            409,
            "An account already exists with this email or phone number. Sign in or use Forgot Password.",
        )
    registration_payload = {
        "name": payload.name.strip(),
        "email": email,
        "phone": phone,
        "password_hash": hash_password(payload.password),
        "account_type": payload.account_type,
        "organization_name": payload.organization_name.strip() if payload.organization_name else None,
        "headquarters_address": (
            payload.headquarters_address.strip()
            if payload.account_type == "client" and payload.headquarters_address
            else None
        ),
        "organization_id": payload.organization_id,
        "selected_admin_user_id": str(payload.admin_user_id) if payload.admin_user_id else None,
        "identity_fingerprints": [
            {"type": kind, "fingerprint": fingerprint}
            for kind, fingerprint in identity_rows
        ],
        "license_number_masked": (
            "*" * max(0, len(payload.license_number or "") - 4)
            + (payload.license_number or "")[-4:]
            if payload.license_number
            else None
        ),
    }
    try:
        challenge = await start_challenge(
            db,
            phone=phone,
            purpose="registration",
            organization_id=payload.organization_id,
            registration_payload=registration_payload,
        )
        return _otp_challenge_response(challenge)
    except OTPRateLimited as exc:
        raise HTTPException(429, str(exc)) from None
    except OTPNotConfigured:
        raise HTTPException(503, "Phone verification is not configured on the server.") from None
    except OTPDeliveryFailure:
        raise HTTPException(502, "The verification message could not be accepted. Try again later.") from None

@router.post("/register/verify", status_code=201)
async def register_verify(payload: RegisterVerifyIn, db: AsyncSession = Depends(get_db)):
    try:
        challenge = await consume_challenge(
            db,
            challenge_id=str(payload.challenge_id),
            code=payload.otp,
            purpose="registration",
        )
    except OTPAttemptsExceeded:
        raise HTTPException(429, "Too many incorrect codes. Request a new code.") from None
    except OTPInvalid:
        raise HTTPException(400, "The verification code is invalid or expired. Request a new code.") from None
    data = challenge.registration_payload
    identity_fingerprints = data.get("identity_fingerprints") or []
    banned_identity = await db.scalar(
        select(BanIdentity.id).where(
            BanIdentity.fingerprint.in_([
                item["fingerprint"] for item in identity_fingerprints
                if isinstance(item, dict) and isinstance(item.get("fingerprint"), str)
            ])
        ).limit(1)
    ) if identity_fingerprints else None
    if banned_identity:
        challenge.consumed = True
        await db.commit()
        raise HTTPException(409, "This account cannot be registered.")
    if data["email"] == settings.PLATFORM_OWNER_EMAIL.strip().lower() or await db.scalar(select(User).where(or_(User.email == data["email"], User.phone == challenge.phone))):
        await db.commit()
        raise HTTPException(400, "The verification code is invalid or expired. Request a new code.")
    organization_id = str(uuid4()) if data["account_type"] == "organization_owner" else data.get("organization_id")
    organization = None
    assigned_admin = None
    if data["account_type"] in {"organization_admin", "driver"}:
        organization = await db.scalar(select(Organization).where(
            Organization.id == organization_id,
        ).with_for_update())
        if (
            not organization
            or organization.status != "active"
            or organization.approval_status != "approved"
            or not await db.scalar(select(DemoSubscription.id).where(
                DemoSubscription.organization_id == organization_id,
                DemoSubscription.status == "active",
                DemoSubscription.current_period_end > datetime.now(timezone.utc),
            ))
        ):
            challenge.consumed = True; await db.commit()
            raise HTTPException(403, "The selected company does not have approved, active operations.")
    if data["account_type"] == "driver" and data.get("selected_admin_user_id"):
        assigned_admin = await db.scalar(select(User).where(
            User.id == data["selected_admin_user_id"],
            User.organization_id == organization_id,
            User.role == "organization_admin",
            User.approval_status == "approved",
            User.banned.is_(False),
            User.blacklisted.is_(False),
        ).with_for_update())
        if not assigned_admin or not _admin_profile_complete(assigned_admin):
            challenge.consumed = True
            await db.commit()
            raise HTTPException(409, "The selected Company Admin is no longer eligible.")
        assigned_count = await db.scalar(select(func.count(User.id)).where(
            User.organization_id == organization_id,
            User.role == "driver",
            User.assigned_admin_user_id == assigned_admin.id,
        )) or 0
        if assigned_count >= 200:
            challenge.consumed = True
            await db.commit()
            raise HTTPException(409, "The selected Company Admin has reached the 200-driver limit.")
    user = User(email=data["email"], phone=challenge.phone, phone_verified=True, name=data["name"],
      password_hash=data["password_hash"], role=data["account_type"], organization_id=organization_id,
      organization_name=data["organization_name"], identity_fingerprints=identity_fingerprints,
      approval_status="pending" if data["account_type"] == "client" else "approved",
      assigned_admin_user_id=assigned_admin.id if assigned_admin else None,
      profile_completed_at=datetime.now(timezone.utc) if (
          assigned_admin or (data["account_type"] == "client" and data.get("headquarters_address"))
      ) else None,
      profile=(
          {"selected_admin_user_id": assigned_admin.id, "profile_completed": True}
          if assigned_admin
          else (
              {"headquarters_address": data["headquarters_address"], "profile_complete": True}
              if data["account_type"] == "client" and data.get("headquarters_address")
              else {}
          )
      ))
    db.add(user); challenge.consumed = True
    try:
        await db.flush()
        if data["account_type"] == "organization_owner":
            db.add(Organization(
                id=organization_id,
                name=data["organization_name"],
                owner_user_id=user.id,
                status="pending_owner_approval",
                approval_status="pending",
            ))
            for owner_email in settings.platform_owner_email_list:
                platform_user = await db.scalar(select(User).where(User.email == owner_email))
                if platform_user:
                    db.add(InPortalNotification(recipient_user_id=platform_user.id, organization_id=organization_id, kind="company_registration", title="New company registration", message=f"{data['organization_name']} is awaiting initial approval.", payload={"organization_id":organization_id}))
        elif data["account_type"] == "client":
            for owner_email in settings.platform_owner_email_list:
                platform_user = await db.scalar(select(User).where(User.email == owner_email))
                if platform_user:
                    db.add(InPortalNotification(
                        recipient_user_id=platform_user.id,
                        organization_id=None,
                        kind="client_registration",
                        title="New client registration",
                        message=f"{user.name} is awaiting Platform Owner approval.",
                        payload={"client_id": user.id},
                    ))
        elif data["account_type"] == "driver":
            license_fingerprint = next(
                item["fingerprint"] for item in identity_fingerprints
                if item["type"] == "license"
            )
            driver_profile = await db.scalar(select(FleetDriver).where(
                FleetDriver.organization_id == organization_id,
                FleetDriver.email == data["email"],
            ).with_for_update())
            if driver_profile:
                if driver_profile.banned or driver_profile.blacklisted:
                    challenge.consumed = True
                    await db.commit()
                    raise HTTPException(403, "This company driver profile is restricted.")
                if driver_profile.license_fingerprint and driver_profile.license_fingerprint != license_fingerprint:
                    await db.rollback()
                    await _invalidate_otp_challenge(db, challenge.id)
                    raise HTTPException(409, "The company driver licence does not match this registration.")
                if driver_profile.name.strip().casefold() != data["name"].strip().casefold():
                    await db.rollback()
                    await _invalidate_otp_challenge(db, challenge.id)
                    raise HTTPException(409, "The company driver profile name does not match this registration.")
                driver_profile.license_fingerprint = license_fingerprint
                driver_profile.license_number = data["license_number_masked"]
            else:
                db.add(FleetDriver(
                    organization_id=organization_id,
                    name=data["name"],
                    email=data["email"],
                    license_number=data["license_number_masked"],
                    license_fingerprint=license_fingerprint,
                ))
            if assigned_admin:
                db.add(InPortalNotification(
                    recipient_user_id=assigned_admin.id,
                    organization_id=organization_id,
                    kind="driver_assigned",
                    title="New Driver assigned to your team",
                    message=f"{user.name} registered and selected you as Company Admin.",
                    payload={"driver_user_id": user.id, "admin_user_id": assigned_admin.id},
                ))
                if organization:
                    db.add(InPortalNotification(
                        recipient_user_id=organization.owner_user_id,
                        organization_id=organization_id,
                        kind="driver_assigned",
                        title="Driver assigned to a Company Admin",
                        message=f"{user.name} was assigned to {assigned_admin.name}.",
                        payload={"driver_user_id": user.id, "admin_user_id": assigned_admin.id},
                    ))
        result = session_payload(user); await db.commit(); return result
    except IntegrityError as exc:
        await db.rollback()
        await _invalidate_otp_challenge(db, challenge.id)
        raise HTTPException(400, "The verification code is invalid or expired. Request a new code.") from exc


@router.post("/phone/change/start", status_code=202)
async def phone_change_start(
    payload: PhoneChangeStartIn,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(current_user),
):
    if not otp_configuration_ready():
        raise HTTPException(503, "Phone verification is not configured on the server.")
    if payload.phone == current.phone and current.phone_verified:
        raise HTTPException(409, "That phone number is already verified for this account.")
    try:
        phone_fingerprint = identity_fingerprint("phone", payload.phone)
    except ValueError as exc:
        raise HTTPException(503, "Identity-based ban protections are not configured.") from exc
    if await db.scalar(select(BanIdentity.id).where(BanIdentity.fingerprint == phone_fingerprint)):
        raise HTTPException(409, "That phone number cannot be used for this account.")
    try:
        challenge = await start_challenge(
            db,
            phone=payload.phone,
            purpose="phone_change",
            registration_payload={},
            user_id=current.id,
            organization_id=current.organization_id,
        )
        return _otp_challenge_response(challenge)
    except OTPRateLimited as exc:
        raise HTTPException(429, str(exc)) from None
    except OTPNotConfigured:
        raise HTTPException(503, "Phone verification is not configured on the server.") from None
    except OTPDeliveryFailure:
        raise HTTPException(502, "The verification message could not be accepted. Try again later.") from None


@router.post("/identity/admin")
async def enroll_admin_identity(
    payload: AdminIdentityEnrollmentIn,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(current_user),
):
    if current.role != "organization_admin":
        raise HTTPException(403, "Only Company Admins can enroll these ban-prevention identifiers.")
    try:
        fingerprints = [
            {"type": kind, "fingerprint": identity_fingerprint(kind, value)}
            for kind, value in (
                ("aadhaar", payload.aadhaar_number),
                ("pan", payload.pan_number),
            )
        ]
    except ValueError as exc:
        raise HTTPException(503, "Identity-based ban protections are not configured.") from exc
    if await db.scalar(
        select(BanIdentity.id).where(
            BanIdentity.fingerprint.in_([item["fingerprint"] for item in fingerprints])
        ).limit(1)
    ):
        raise HTTPException(409, "These identity values cannot be used for this account.")
    existing = current.identity_fingerprints or []
    known = {(item.get("type"), item.get("fingerprint")) for item in existing if isinstance(item, dict)}
    for item in fingerprints:
        if (item["type"], item["fingerprint"]) not in known:
            existing.append(item)
    current.identity_fingerprints = existing
    await db.commit()
    return {"status": "recorded", "identity_reuse_protected": True}


@router.post("/phone/change/verify")
async def phone_change_verify(
    payload: RegisterVerifyIn,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(current_user),
):
    user = await db.scalar(select(User).where(User.id == current.id).with_for_update())
    if not user:
        raise HTTPException(401, "The signed-in account no longer exists.")
    try:
        challenge = await consume_challenge(
            db,
            challenge_id=str(payload.challenge_id),
            code=payload.otp,
            purpose="phone_change",
            expected_user_id=user.id,
            expected_organization_id=user.organization_id,
        )
    except OTPAttemptsExceeded:
        raise HTTPException(429, "Too many incorrect codes. Request a new code.") from None
    except OTPInvalid:
        raise HTTPException(400, "The verification code is invalid or expired. Request a new code.") from None
    other_user = await db.scalar(
        select(User.id).where(User.phone == challenge.phone, User.id != user.id)
    )
    if other_user:
        await db.commit()
        raise HTTPException(400, "The verification code is invalid or expired. Request a new code.")
    try:
        phone_fingerprint = identity_fingerprint("phone", challenge.phone)
    except ValueError as exc:
        raise HTTPException(503, "Identity-based ban protections are not configured.") from exc
    if await db.scalar(select(BanIdentity.id).where(BanIdentity.fingerprint == phone_fingerprint)):
        challenge.consumed = True
        await db.commit()
        raise HTTPException(409, "That phone number cannot be used for this account.")
    identity_fingerprints = list(user.identity_fingerprints or [])
    if not any(
        isinstance(item, dict) and item.get("type") == "phone" and item.get("fingerprint") == phone_fingerprint
        for item in identity_fingerprints
    ):
        identity_fingerprints.append({"type": "phone", "fingerprint": phone_fingerprint})
    user.identity_fingerprints = identity_fingerprints
    user.phone = challenge.phone
    user.phone_verified = True
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        await _invalidate_otp_challenge(db, challenge.id)
        raise HTTPException(400, "The verification code is invalid or expired. Request a new code.") from None
    return user_payload(user)

@router.post("/register", status_code=410)
async def legacy_register():
    raise HTTPException(410, "Registration now requires phone OTP. Use /auth/register/start followed by /auth/register/verify.")

@router.post("/login")
async def login(payload: LoginIn, db: AsyncSession = Depends(get_db)):
    identifier = payload.identifier.strip()
    owner_email = settings.PLATFORM_OWNER_EMAIL.strip().lower()
    if owner_email and "@" in identifier and identifier.lower() == owner_email:
        owner_password = settings.PLATFORM_OWNER_PASSWORD
        if not owner_password:
            raise HTTPException(503, "Platform-owner credentials are not configured on the server.")
        if not secrets.compare_digest(payload.password.encode("utf-8"), owner_password.encode("utf-8")):
            raise HTTPException(401, "Name, phone number or email and password do not match.")
        user = await db.scalar(select(User).where(User.email == owner_email).with_for_update())
        if user and user.role != "platform_owner":
            raise HTTPException(409, "The configured owner email is already used by another account.")
        if not user:
            user = User(
                email=owner_email,
                name="Platform Owner",
                password_hash=hash_password(owner_password),
                role="platform_owner",
                phone_verified=True,
            )
            db.add(user)
            try:
                await db.flush()
                await db.commit()
            except IntegrityError:
                await db.rollback()
                user = await db.scalar(select(User).where(User.email == owner_email))
                if not user or user.role != "platform_owner":
                    raise HTTPException(409, "The configured owner email is already used by another account.")
        elif not verify_password(owner_password, user.password_hash):
            user.password_hash = hash_password(owner_password)
            await db.commit()
    else:
        # Accept email, verified phone, or exact account name. Name login is disabled if ambiguous.
        if "@" in identifier:
            user = await db.scalar(select(User).where(User.email == identifier.lower()))
        else:
            digits = "".join(ch for ch in identifier if ch.isdigit())
            if len(digits) >= 10:
                normalized = ("+91" + digits) if len(digits) == 10 else ("+" + digits)
                user = await db.scalar(select(User).where(User.phone == normalized, User.phone_verified.is_(True)))
            else:
                matches = (await db.scalars(select(User).where(User.name.ilike(identifier)))).all()
                user = matches[0] if len(matches) == 1 else None
                if len(matches) > 1:
                    raise HTTPException(400, "More than one account uses that name. Sign in with your phone number or email instead.")
        if not user or user.role in {"platform_owner", "platform_admin", "admin"} or not verify_password(payload.password, user.password_hash):
            raise HTTPException(401, detail="Name, phone number or email and password do not match.")
    if user.phone and not user.phone_verified:
        raise HTTPException(403, "Complete phone verification before signing in.")
    if user.role == "client" and user.approval_status != "approved":
        if user.approval_status == "denied":
            raise HTTPException(403, "Your client registration was denied.")
        raise HTTPException(403, "Your client registration is awaiting Platform Owner approval.")
    if user.banned:
        raise HTTPException(403, "This account is permanently banned.")
    if user.blacklisted:
        raise HTTPException(403, "This account is blacklisted.")
    if user.organization_id:
        organization = await db.get(Organization, user.organization_id)
        if organization and (organization.banned or organization.status in {"blacklisted", "banned"}):
            raise HTTPException(403, "This company is permanently restricted.")
        if organization and organization.status == "rejected":
            raise HTTPException(403, "This company registration was denied.")
    if user.role == "driver" and user.organization_id:
        driver_profile = await db.scalar(select(FleetDriver).where(
            FleetDriver.organization_id == user.organization_id,
            FleetDriver.email == user.email.lower(),
        ))
        if driver_profile and (driver_profile.banned or driver_profile.blacklisted):
            raise HTTPException(403, "This driver profile is restricted.")
    if user.role in {"organization_admin", "driver"} and user.organization_id:
        org = await db.get(Organization, user.organization_id)
        if not org or org.status != "active":
            raise HTTPException(403, "Your company is not currently approved for operations.")
    if user.mfa_enabled:
        if not encryption_available():
            raise HTTPException(503, "MFA is temporarily unavailable. The server encryption key is not configured.")
        now = datetime.now(timezone.utc)
        recent_count = await db.scalar(
            select(func.count(MfaLoginChallenge.id)).where(
                MfaLoginChallenge.user_id == user.id,
                MfaLoginChallenge.created_at >= now - timedelta(minutes=15),
            )
        )
        if (recent_count or 0) >= 10:
            raise HTTPException(429, "Too many sign-in challenges. Try again in 15 minutes.")
        await db.execute(
            delete(MfaLoginChallenge).where(
                MfaLoginChallenge.user_id == user.id,
                MfaLoginChallenge.expires_at <= now,
            )
        )
        challenge = MfaLoginChallenge(
            user_id=user.id,
            expires_at=now + timedelta(minutes=5),
        )
        db.add(challenge)
        await db.commit()
        return {
            "status": "mfa_required",
            "challenge_id": challenge.id,
            "expires_in_seconds": 300,
        }
    try: return session_payload(user)
    except RuntimeError as exc: raise HTTPException(503, detail=str(exc)) from exc

@router.get("/mfa")
async def mfa_status(user: User = Depends(current_user)):
    return {"enabled": user.mfa_enabled, "available": encryption_available()}

@router.post("/mfa/enrollment/start")
async def mfa_enrollment_start(
    db: AsyncSession = Depends(get_db),
    current: User = Depends(current_user),
):
    if not encryption_available():
        raise HTTPException(503, "MFA is unavailable until MFA_ENCRYPTION_KEY is configured.")
    user = await db.scalar(select(User).where(User.id == current.id).with_for_update())
    if not user:
        raise HTTPException(401, "The signed-in account no longer exists.")
    if user.mfa_enabled:
        raise HTTPException(409, "MFA is already enabled for this account.")
    secret = generate_totp_secret()
    user.mfa_pending_secret_encrypted = encrypt_totp_secret(secret)
    user.mfa_enrollment_attempts = 0
    await db.commit()
    return {"secret": secret, "otpauth_uri": totp_uri(secret, user.email)}

@router.post("/mfa/enrollment/confirm")
async def mfa_enrollment_confirm(
    payload: MfaCodeIn,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(current_user),
):
    user = await db.scalar(select(User).where(User.id == current.id).with_for_update())
    if not user:
        raise HTTPException(401, "The signed-in account no longer exists.")
    if user.mfa_enabled or not user.mfa_pending_secret_encrypted:
        raise HTTPException(409, "Start a new MFA enrollment before confirming a code.")
    if user.mfa_enrollment_attempts >= 5:
        user.mfa_pending_secret_encrypted = None
        user.mfa_enrollment_attempts = 0
        await db.commit()
        raise HTTPException(429, "Too many incorrect codes. Start MFA enrollment again.")
    secret = _decrypt_mfa_secret(user.mfa_pending_secret_encrypted)
    counter = verify_totp(secret, payload.code)
    if counter is None:
        user.mfa_enrollment_attempts += 1
        exhausted = user.mfa_enrollment_attempts >= 5
        if exhausted:
            user.mfa_pending_secret_encrypted = None
            user.mfa_enrollment_attempts = 0
        await db.commit()
        if exhausted:
            raise HTTPException(429, "Too many incorrect codes. Start MFA enrollment again.")
        raise HTTPException(400, "The authenticator code is incorrect or expired.")
    recovery_codes, recovery_hashes = generate_recovery_codes()
    user.mfa_secret_encrypted = user.mfa_pending_secret_encrypted
    user.mfa_pending_secret_encrypted = None
    user.mfa_enrollment_attempts = 0
    user.mfa_recovery_hashes = recovery_hashes
    user.mfa_last_counter = counter
    user.mfa_enabled = True
    await db.commit()
    return {"enabled": True, "recovery_codes": recovery_codes}

@router.post("/mfa/disable")
async def mfa_disable(
    payload: MfaDisableIn,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(current_user),
):
    user = await db.scalar(select(User).where(User.id == current.id).with_for_update())
    if not user:
        raise HTTPException(401, "The signed-in account no longer exists.")
    if not user.mfa_enabled or not user.mfa_secret_encrypted:
        raise HTTPException(409, "MFA is not enabled for this account.")
    now = datetime.now(timezone.utc)
    if user.mfa_disable_locked_until and user.mfa_disable_locked_until > now:
        raise HTTPException(429, "Too many incorrect verification attempts. Try again later.")
    if user.mfa_disable_locked_until and user.mfa_disable_locked_until <= now:
        user.mfa_disable_attempts = 0
        user.mfa_disable_locked_until = None
    if not verify_password(payload.password, user.password_hash):
        user.mfa_disable_attempts += 1
        if user.mfa_disable_attempts >= 5:
            user.mfa_disable_locked_until = now + timedelta(minutes=15)
        await db.commit()
        if user.mfa_disable_locked_until:
            raise HTTPException(429, "Too many incorrect verification attempts. Try again later.")
        raise HTTPException(401, "The password is incorrect.")
    secret = _decrypt_mfa_secret(user.mfa_secret_encrypted)
    counter = verify_totp(secret, payload.code)
    if counter is not None and (user.mfa_last_counter is None or counter > user.mfa_last_counter):
        user.mfa_last_counter = counter
    else:
        recovery_index = recovery_code_index(payload.code, user.mfa_recovery_hashes)
        if recovery_index is None:
            user.mfa_disable_attempts += 1
            if user.mfa_disable_attempts >= 5:
                user.mfa_disable_locked_until = now + timedelta(minutes=15)
            await db.commit()
            if user.mfa_disable_locked_until:
                raise HTTPException(429, "Too many incorrect verification attempts. Try again later.")
            raise HTTPException(400, "The authenticator or recovery code is incorrect or already used.")
        user.mfa_recovery_hashes = [
            item for index, item in enumerate(user.mfa_recovery_hashes) if index != recovery_index
        ]
    user.mfa_enabled = False
    user.mfa_secret_encrypted = None
    user.mfa_pending_secret_encrypted = None
    user.mfa_enrollment_attempts = 0
    user.mfa_recovery_hashes = []
    user.mfa_last_counter = None
    user.mfa_disable_attempts = 0
    user.mfa_disable_locked_until = None
    await db.commit()
    return {"enabled": False}

@router.post("/mfa/login/complete")
async def mfa_login_complete(payload: MfaLoginIn, db: AsyncSession = Depends(get_db)):
    challenge = await db.scalar(
        select(MfaLoginChallenge)
        .where(MfaLoginChallenge.id == str(payload.challenge_id))
        .with_for_update()
    )
    now = datetime.now(timezone.utc)
    if not challenge or challenge.consumed or challenge.expires_at <= now:
        raise HTTPException(400, "The sign-in challenge is invalid or expired.")
    if challenge.attempts >= 5:
        challenge.consumed = True
        await db.commit()
        raise HTTPException(429, "Too many incorrect codes. Sign in again.")
    user = await db.scalar(select(User).where(User.id == challenge.user_id).with_for_update())
    if not user or not user.mfa_enabled or not user.mfa_secret_encrypted:
        challenge.consumed = True
        await db.commit()
        raise HTTPException(401, "MFA is not available for this sign-in challenge.")
    secret = _decrypt_mfa_secret(user.mfa_secret_encrypted)
    counter = verify_totp(secret, payload.code)
    recovery_index = None
    if counter is not None:
        if user.mfa_last_counter is not None and counter <= user.mfa_last_counter:
            counter = None
    else:
        recovery_index = recovery_code_index(payload.code, user.mfa_recovery_hashes)
    if counter is None and recovery_index is None:
        challenge.attempts += 1
        exhausted = challenge.attempts >= 5
        if exhausted:
            challenge.consumed = True
        await db.commit()
        if exhausted:
            raise HTTPException(429, "Too many incorrect codes. Sign in again.")
        raise HTTPException(400, "The authenticator or recovery code is incorrect or already used.")
    if counter is not None:
        user.mfa_last_counter = counter
    else:
        user.mfa_recovery_hashes = [
            item for index, item in enumerate(user.mfa_recovery_hashes) if index != recovery_index
        ]
    try:
        result = session_payload(user)
    except RuntimeError as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    challenge.consumed = True
    await db.commit()
    return result

@router.get("/me")
async def me(user: User = Depends(current_user)):
    return user_payload(user)
