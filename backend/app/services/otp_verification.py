"""Server-side phone OTP issuance and single-use verification."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from uuid import uuid4

import phonenumbers
from phonenumbers import PhoneNumberType, NumberParseException
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import RegistrationOTP
from app.services.integrations.sms import (
    SMSNotConfigured,
    SMSProviderError,
    configured as sms_configured,
    fetch_textbee_delivery_status,
    send_sms,
)


class OTPNotConfigured(RuntimeError):
    pass


class OTPRateLimited(RuntimeError):
    pass


class OTPDeliveryFailure(RuntimeError):
    pass


class OTPInvalid(RuntimeError):
    pass


class OTPIncorrect(OTPInvalid):
    pass


class OTPAttemptsExceeded(OTPInvalid):
    pass


def normalize_phone_number(value: str) -> str:
    try:
        parsed = phonenumbers.parse(value.strip(), "IN")
    except NumberParseException as exc:
        raise ValueError("Enter a valid mobile number in international format.") from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Enter a valid mobile number in international format.")
    if phonenumbers.number_type(parsed) not in {
        PhoneNumberType.MOBILE,
        PhoneNumberType.FIXED_LINE_OR_MOBILE,
    }:
        raise ValueError("Enter a mobile phone number that can receive SMS.")
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def otp_verifier(
    code: str,
    *,
    challenge_id: str,
    purpose: str,
    phone: str,
    user_id: str | None,
    organization_id: str | None,
    registration_payload: dict | None = None,
) -> str:
    secret = settings.effective_otp_hmac_secret.encode("utf-8")
    if len(secret) < 32:
        raise OTPNotConfigured(
            "OTP signing secret is unavailable: set OTP_HMAC_SECRET (32+ chars) or a 32+ char JWT_SECRET_KEY."
        )
    registration_binding = json.dumps(
        registration_payload or {},
        sort_keys=True,
        separators=(",", ":"),
    )
    binding = "\0".join(
        (
            challenge_id,
            purpose,
            phone,
            user_id or "",
            organization_id or "",
            registration_binding,
            code,
        )
    ).encode("utf-8")
    return hmac.new(secret, binding, hashlib.sha256).hexdigest()


def challenge_expired(expires_at: datetime, now: datetime) -> bool:
    return expires_at <= now


def otp_configuration_ready() -> bool:
    return len(settings.effective_otp_hmac_secret.encode("utf-8")) >= 32 and sms_configured()


def configuration_problems() -> list[str]:
    """Human-readable reasons phone verification cannot send, for startup logs and diagnostics."""
    problems: list[str] = []
    if len(settings.effective_otp_hmac_secret.encode("utf-8")) < 32:
        problems.append("No OTP signing secret: set JWT_SECRET_KEY (32+ chars) or OTP_HMAC_SECRET.")
    if not sms_configured():
        provider = settings.effective_sms_provider
        if not provider:
            problems.append("No SMS provider: set TEXTBEE_API_KEY in the root .env.")
        elif provider == "textbee":
            if not settings.TEXTBEE_API_KEY.strip():
                problems.append("TEXTBEE_API_KEY is empty.")
            else:
                problems.append("TEXTBEE_BASE_URL must be https://api.textbee.dev/api/v1.")
        else:
            problems.append(f"SMS provider '{provider}' is missing credentials.")
    return problems


def _lock_key(scope: str, identity: str) -> int:
    encoded = f"{scope}\0{identity}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(encoded).digest()[:8], "big", signed=True)


def _rate_scope_filter(phone: str, user_id: str | None):
    if user_id:
        return [or_(RegistrationOTP.phone == phone, RegistrationOTP.user_id == user_id)]
    return [RegistrationOTP.phone == phone]


async def start_challenge(
    db: AsyncSession,
    *,
    phone: str,
    purpose: str,
    registration_payload: dict | None = None,
    user_id: str | None = None,
    organization_id: str | None = None,
    require_textbee: bool = False,
    suppress_delivery: bool = False,
) -> dict:
    if not otp_configuration_ready():
        raise OTPNotConfigured("Phone verification is not configured on the server.")
    if require_textbee and settings.effective_sms_provider != "textbee":
        raise OTPNotConfigured("TextBee is not the active SMS provider.")

    now = datetime.now(timezone.utc)
    lock_keys = {_lock_key("phone", phone)}
    if user_id:
        lock_keys.add(_lock_key("user", user_id))
    for lock_key in sorted(lock_keys):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": lock_key},
        )
    scope = _rate_scope_filter(phone, user_id)
    cutoff = now - timedelta(seconds=settings.OTP_RATE_WINDOW_SECONDS)
    count = await db.scalar(
        select(func.count(RegistrationOTP.id)).where(
            *scope,
            RegistrationOTP.created_at >= cutoff,
        )
    )
    if (count or 0) >= settings.OTP_MAX_SENDS_PER_WINDOW:
        await db.rollback()
        raise OTPRateLimited("Too many verification requests. Try again later.")
    latest = await db.scalar(
        select(RegistrationOTP.created_at)
        .where(*scope)
        .order_by(RegistrationOTP.created_at.desc())
        .limit(1)
    )
    if latest and now - latest < timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS):
        await db.rollback()
        raise OTPRateLimited("Please wait before requesting another verification code.")

    active_scope = _rate_scope_filter(phone, user_id)
    active = (
        await db.scalars(
            select(RegistrationOTP)
            .where(
                *active_scope,
                RegistrationOTP.purpose == purpose,
                RegistrationOTP.consumed.is_(False),
            )
            .with_for_update()
        )
    ).all()
    for previous in active:
        previous.consumed = True

    challenge_id = str(uuid4())
    code = generate_otp()
    challenge = RegistrationOTP(
        id=challenge_id,
        phone=phone,
        otp_hash=otp_verifier(
            code,
            challenge_id=challenge_id,
            purpose=purpose,
            phone=phone,
            user_id=user_id,
            organization_id=organization_id,
            registration_payload=registration_payload,
        ),
        registration_payload=registration_payload or {},
        purpose=purpose,
        user_id=user_id,
        organization_id=organization_id,
        verifier_version=2,
        expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
        created_at=now,
        attempts=0,
        consumed=False,
        delivery_status="pending",
    )
    db.add(challenge)
    await db.commit()

    if suppress_delivery:
        challenge.consumed = True
        challenge.delivery_status = "unconfirmed"
        await db.commit()
        return {
            "challenge_id": challenge.id,
            "expires_in_seconds": settings.OTP_TTL_SECONDS,
            "resend_after_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
            "delivery_status": "pending",
            "sms_batch_id": None,
        }

    try:
        acceptance = await send_sms(
            phone,
            f"Your OptiFreight verification code is {code}. It expires in 5 minutes. Do not share it.",
        )
    except (SMSNotConfigured, SMSProviderError):
        challenge.consumed = True
        challenge.delivery_status = "failed"
        await db.commit()
        raise OTPDeliveryFailure("The verification message could not be accepted. Try again later.") from None

    challenge.sms_batch_id = acceptance.sms_batch_id
    challenge.delivery_status = acceptance.delivery_status
    await db.commit()
    return {
        "challenge_id": challenge.id,
        "expires_in_seconds": settings.OTP_TTL_SECONDS,
        "resend_after_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
        "delivery_status": challenge.delivery_status,
        "sms_batch_id": challenge.sms_batch_id,
    }


async def consume_challenge(
    db: AsyncSession,
    *,
    challenge_id: str,
    code: str,
    purpose: str,
    expected_user_id: str | None = None,
    expected_organization_id: str | None = None,
) -> RegistrationOTP:
    challenge = await db.scalar(
        select(RegistrationOTP)
        .where(RegistrationOTP.id == challenge_id)
        .with_for_update()
    )
    now = datetime.now(timezone.utc)
    if (
        not challenge
        or challenge.consumed
        or challenge.purpose != purpose
        or challenge.verifier_version != 2
        or (
            purpose == "phone_change"
            and (
                challenge.user_id != expected_user_id
                or challenge.organization_id != expected_organization_id
            )
        )
        or (purpose == "registration" and challenge.user_id is not None)
    ):
        raise OTPInvalid("The verification code is invalid or expired. Request a new code.")
    if challenge_expired(challenge.expires_at, now):
        challenge.consumed = True
        await db.commit()
        raise OTPInvalid("The verification code is invalid or expired. Request a new code.")

    challenge.attempts += 1
    expected = otp_verifier(
        code,
        challenge_id=challenge.id,
        purpose=challenge.purpose,
        phone=challenge.phone,
        user_id=challenge.user_id,
        organization_id=challenge.organization_id,
        registration_payload=challenge.registration_payload,
    )
    if not secrets.compare_digest(challenge.otp_hash, expected):
        if challenge.attempts >= settings.OTP_MAX_ATTEMPTS:
            challenge.consumed = True
            await db.commit()
            raise OTPAttemptsExceeded("Too many incorrect codes. Request a new code.")
        await db.commit()
        raise OTPIncorrect("The verification code is invalid or expired. Request a new code.")
    challenge.consumed = True
    return challenge


async def refresh_delivery_status(db: AsyncSession, challenge_id: str) -> str | None:
    """Server-side reconciliation of TextBee's delivery state for one challenge.

    Updates registration_otps.delivery_status (pending -> sent/delivered/failed) and returns it.
    Deliberately not exposed through a public endpoint: per-challenge status would let an
    unauthenticated caller tell new phone numbers from existing accounts.
    """
    challenge = await db.get(RegistrationOTP, challenge_id)
    if not challenge or not challenge.sms_batch_id or challenge.delivery_status in {"delivered", "failed"}:
        return challenge.delivery_status if challenge else None
    status = await fetch_textbee_delivery_status(challenge.sms_batch_id)
    if status and status != challenge.delivery_status:
        challenge.delivery_status = status
        await db.commit()
    return challenge.delivery_status
