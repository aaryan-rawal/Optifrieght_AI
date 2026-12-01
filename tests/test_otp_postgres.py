"""Opt-in PostgreSQL OTP persistence, limits, and concurrency tests; never sends SMS."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import current_user
from app.authentication.security import hash_password
from app.config import settings
from app.db import dispose_engine, get_db, get_engine, get_sessionmaker
from app.main import app
from app.models import RegistrationOTP, User
from app.services import otp_verification
from app.services.integrations.sms import SMSAcceptance


pytestmark = pytest.mark.skipif(
    os.getenv("OPTIFREIGHT_RUN_DB_TESTS") != "1",
    reason="Set OPTIFREIGHT_RUN_DB_TESTS=1 only for a designated local/test PostgreSQL database.",
)


@pytest_asyncio.fixture
async def postgres_otp_context(monkeypatch):
    engine = get_engine()
    async with engine.connect() as connection:
        outer_transaction = await connection.begin()
        db = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        original_overrides = dict(app.dependency_overrides)
        monkeypatch.setattr(settings, "OTP_HMAC_SECRET", "otp-test-secret-" + "x" * 40)
        monkeypatch.setattr(settings, "SMS_PROVIDER", "textbee")
        monkeypatch.setattr(settings, "TEXTBEE_API_KEY", "test-api-key")
        monkeypatch.setattr(settings, "TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1")
        monkeypatch.setattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 60)
        monkeypatch.setattr(settings, "OTP_MAX_ATTEMPTS", 5)
        monkeypatch.setattr(settings, "OTP_MAX_SENDS_PER_WINDOW", 3)
        user = User(
            email=f"otp-user-{uuid4()}@example.test",
            name="OTP Integration User",
            phone="+919876543210",
            phone_verified=True,
            password_hash=hash_password("otp-test-password"),
            role="client",
        )
        db.add(user)
        await db.flush()

        async def override_db():
            yield db

        async def override_user():
            return user

        async def fake_send_sms(*args: str) -> SMSAcceptance:
            assert len(args) == 2
            return SMSAcceptance(sms_batch_id="mock-batch-id", delivery_status="pending")

        monkeypatch.setattr(otp_verification, "send_sms", fake_send_sms)
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[current_user] = override_user
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                yield {"client": client, "db": db, "user": user}
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(original_overrides)
            await db.close()
            await outer_transaction.rollback()
    await engine.dispose()


@pytest.mark.asyncio
async def test_phone_change_requires_correct_code_and_consumes_it_once(
    postgres_otp_context, monkeypatch
):
    context = postgres_otp_context
    monkeypatch.setattr(otp_verification, "generate_otp", lambda: "000007")

    start = await context["client"].post(
        "/api/auth/phone/change/start",
        json={"phone": "+919876543211"},
    )
    assert start.status_code == 202, start.text
    result = start.json()
    assert result["expires_in_seconds"] == 300
    assert result["delivery_status"] == "pending"

    challenge = await context["db"].get(RegistrationOTP, result["challenge_id"])
    assert challenge is not None
    assert challenge.otp_hash != "000007"
    assert challenge.verifier_version == 2
    assert challenge.user_id == context["user"].id
    assert challenge.organization_id == context["user"].organization_id
    assert challenge.sms_batch_id == "mock-batch-id"

    wrong = await context["client"].post(
        "/api/auth/phone/change/verify",
        json={"challenge_id": result["challenge_id"], "otp": "000008"},
    )
    assert wrong.status_code == 400
    assert challenge.attempts == 1

    verified = await context["client"].post(
        "/api/auth/phone/change/verify",
        json={"challenge_id": result["challenge_id"], "otp": "000007"},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["phone"] == "+919876543211"
    assert verified.json()["phone_verified"] is True
    assert challenge.consumed is True

    replay = await context["client"].post(
        "/api/auth/phone/change/verify",
        json={"challenge_id": result["challenge_id"], "otp": "000007"},
    )
    assert replay.status_code == 400


@pytest.mark.asyncio
async def test_resend_invalidates_previous_code_and_attempts_lock_out(
    postgres_otp_context, monkeypatch
):
    context = postgres_otp_context
    monkeypatch.setattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 0)
    monkeypatch.setattr(settings, "OTP_MAX_ATTEMPTS", 2)
    codes = iter(("000001", "000002"))
    monkeypatch.setattr(otp_verification, "generate_otp", lambda: next(codes))

    first = await context["client"].post(
        "/api/auth/phone/change/start",
        json={"phone": "+919876543212"},
    )
    second = await context["client"].post(
        "/api/auth/phone/change/start",
        json={"phone": "+919876543212"},
    )
    assert first.status_code == second.status_code == 202
    old_challenge = await context["db"].get(RegistrationOTP, first.json()["challenge_id"])
    assert old_challenge.consumed is True

    old_code = await context["client"].post(
        "/api/auth/phone/change/verify",
        json={"challenge_id": first.json()["challenge_id"], "otp": "000001"},
    )
    assert old_code.status_code == 400
    for expected_status in (400, 429):
        wrong = await context["client"].post(
            "/api/auth/phone/change/verify",
            json={"challenge_id": second.json()["challenge_id"], "otp": "999999"},
        )
        assert wrong.status_code == expected_status


@pytest.mark.asyncio
async def test_phone_change_challenge_is_bound_to_tenant(postgres_otp_context, monkeypatch):
    context = postgres_otp_context
    monkeypatch.setattr(otp_verification, "generate_otp", lambda: "000009")
    start = await context["client"].post(
        "/api/auth/phone/change/start",
        json={"phone": "+919876543213"},
    )
    assert start.status_code == 202, start.text

    context["user"].organization_id = str(uuid4())
    invalid = await context["client"].post(
        "/api/auth/phone/change/verify",
        json={"challenge_id": start.json()["challenge_id"], "otp": "000009"},
    )
    assert invalid.status_code == 400


@pytest.mark.asyncio
async def test_expired_code_is_rejected_at_server_boundary(postgres_otp_context, monkeypatch):
    context = postgres_otp_context
    monkeypatch.setattr(otp_verification, "generate_otp", lambda: "000010")
    start = await context["client"].post(
        "/api/auth/phone/change/start",
        json={"phone": "+919876543214"},
    )
    challenge = await context["db"].get(RegistrationOTP, start.json()["challenge_id"])
    challenge.expires_at = datetime.now(timezone.utc)
    await context["db"].flush()

    expired = await context["client"].post(
        "/api/auth/phone/change/verify",
        json={"challenge_id": start.json()["challenge_id"], "otp": "000010"},
    )
    assert expired.status_code == 400
    assert challenge.consumed is True


@pytest.mark.asyncio
async def test_phone_and_account_send_rate_limit(postgres_otp_context, monkeypatch):
    context = postgres_otp_context
    monkeypatch.setattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 0)
    monkeypatch.setattr(settings, "OTP_MAX_SENDS_PER_WINDOW", 1)
    monkeypatch.setattr(otp_verification, "generate_otp", lambda: "000011")
    payload = {"phone": "+919876543215"}
    first = await context["client"].post("/api/auth/phone/change/start", json=payload)
    second = await context["client"].post("/api/auth/phone/change/start", json=payload)
    assert first.status_code == 202
    assert second.status_code == 429


@pytest.mark.asyncio
async def test_concurrent_verification_consumes_challenge_once(monkeypatch):
    monkeypatch.setattr(settings, "OTP_HMAC_SECRET", "otp-test-secret-" + "x" * 40)
    challenge_id = str(uuid4())
    now = datetime.now(timezone.utc)
    phone = f"+1999{uuid4().int % 10_000_000_000:010d}"
    row = RegistrationOTP(
        id=challenge_id,
        phone=phone,
        otp_hash=otp_verification.otp_verifier(
            "000042",
            challenge_id=challenge_id,
            purpose="manual_test",
            phone=phone,
            user_id=None,
            organization_id=None,
            registration_payload={},
        ),
        registration_payload={},
        purpose="manual_test",
        verifier_version=2,
        expires_at=now + timedelta(seconds=300),
        created_at=now,
        attempts=0,
        consumed=False,
        delivery_status="pending",
    )
    async with get_sessionmaker()() as db:
        db.add(row)
        await db.commit()

    async def verify_once():
        async with get_sessionmaker()() as db:
            result = await otp_verification.consume_challenge(
                db,
                challenge_id=challenge_id,
                code="000042",
                purpose="manual_test",
            )
            await db.commit()
            return result.id

    try:
        outcomes = await asyncio.gather(verify_once(), verify_once(), return_exceptions=True)
        assert sum(isinstance(outcome, str) for outcome in outcomes) == 1
        assert sum(isinstance(outcome, otp_verification.OTPInvalid) for outcome in outcomes) == 1
    finally:
        async with get_sessionmaker()() as db:
            await db.execute(
                delete(RegistrationOTP).where(RegistrationOTP.id == challenge_id)
            )
            await db.commit()
        await dispose_engine()
