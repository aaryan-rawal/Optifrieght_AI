"""Opt-in PostgreSQL tests for the MFA enrollment and sign-in lifecycle."""
import os
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import current_user
from app.authentication.mfa import totp_code
from app.authentication.security import create_access_token, hash_password
from app.config import settings
from app.db import get_db, get_engine
from app.main import app
from app.models import User


pytestmark = pytest.mark.skipif(
    os.getenv("OPTIFREIGHT_RUN_DB_TESTS") != "1",
    reason="Set OPTIFREIGHT_RUN_DB_TESTS=1 to run PostgreSQL integration tests.",
)

PASSWORD = "mfa-integration-password"


@pytest_asyncio.fixture
async def postgres_mfa_context(monkeypatch):
    engine = get_engine()
    async with engine.connect() as connection:
        outer_transaction = await connection.begin()
        db = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        original_overrides = dict(app.dependency_overrides)
        monkeypatch.setattr(settings, "MFA_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
        monkeypatch.setattr(settings, "JWT_SECRET_KEY", "mfa-test-secret-with-at-least-32-characters")
        monkeypatch.setattr(settings, "JWT_SECRET", "")
        user = User(
            email=f"mfa-user-{uuid4()}@example.test",
            name="MFA Integration User",
            phone_verified=True,
            password_hash=hash_password(PASSWORD),
            role="client",
        )
        db.add(user)
        await db.flush()

        async def override_db():
            yield db

        async def override_user():
            return user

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
async def test_postgres_mfa_enrollment_login_recovery_and_disable(postgres_mfa_context):
    context = postgres_mfa_context
    client = context["client"]

    start = await client.post("/api/auth/mfa/enrollment/start")
    assert start.status_code == 200, start.text
    secret = start.json()["secret"]
    enrollment_counter = int(datetime.now(timezone.utc).timestamp() // 30)
    confirm = await client.post(
        "/api/auth/mfa/enrollment/confirm",
        json={"code": totp_code(secret, enrollment_counter)},
    )
    assert confirm.status_code == 200, confirm.text
    recovery_codes = confirm.json()["recovery_codes"]
    assert len(recovery_codes) == 10
    assert (await client.get("/api/auth/mfa")).json() == {"enabled": True, "available": True}

    password_login = await client.post(
        "/api/auth/login",
        json={"identifier": context["user"].email, "password": PASSWORD},
    )
    assert password_login.status_code == 200, password_login.text
    challenge = password_login.json()
    assert challenge["status"] == "mfa_required"

    accepted_counter = max(
        int(datetime.now(timezone.utc).timestamp() // 30),
        enrollment_counter + 1,
    )
    accepted_code = totp_code(secret, accepted_counter)
    completed = await client.post(
        "/api/auth/mfa/login/complete",
        json={"challenge_id": challenge["challenge_id"], "code": accepted_code},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["token"]

    replay_login = await client.post(
        "/api/auth/login",
        json={"identifier": context["user"].email, "password": PASSWORD},
    )
    replay = await client.post(
        "/api/auth/mfa/login/complete",
        json={"challenge_id": replay_login.json()["challenge_id"], "code": accepted_code},
    )
    assert replay.status_code == 400

    recovery_login = await client.post(
        "/api/auth/login",
        json={"identifier": context["user"].email, "password": PASSWORD},
    )
    recovery = await client.post(
        "/api/auth/mfa/login/complete",
        json={
            "challenge_id": recovery_login.json()["challenge_id"],
            "code": recovery_codes[0],
        },
    )
    assert recovery.status_code == 200, recovery.text

    reused_login = await client.post(
        "/api/auth/login",
        json={"identifier": context["user"].email, "password": PASSWORD},
    )
    reused = await client.post(
        "/api/auth/mfa/login/complete",
        json={
            "challenge_id": reused_login.json()["challenge_id"],
            "code": recovery_codes[0],
        },
    )
    assert reused.status_code == 400

    disabled = await client.post(
        "/api/auth/mfa/disable",
        json={"password": PASSWORD, "code": recovery_codes[1]},
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json() == {"enabled": False}
    assert (await client.get("/api/auth/mfa")).json() == {"enabled": False, "available": True}


@pytest.mark.asyncio
async def test_platform_owner_is_bootstrapped_from_one_email_password_pair(postgres_mfa_context, monkeypatch):
    context = postgres_mfa_context
    client = context["client"]
    db = context["db"]
    owner_email = f"platform-owner-{uuid4()}@example.com"
    owner_password = "platform-owner-test-password"
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner_email)
    monkeypatch.setattr(settings, "PLATFORM_OWNER_PASSWORD", owner_password)

    login = await client.post(
        "/api/auth/login",
        json={"identifier": owner_email, "password": owner_password},
    )
    assert login.status_code == 200, login.text
    owner_session = login.json()
    assert owner_session["user"]["role"] == "platform_owner"
    owner = await db.scalar(select(User).where(User.email == owner_email))
    assert owner is not None
    assert owner.password_hash != owner_password

    wrong_password = await client.post(
        "/api/auth/login",
        json={"identifier": owner_email, "password": "incorrect-owner-password"},
    )
    assert wrong_password.status_code == 401
    name_login = await client.post(
        "/api/auth/login",
        json={"identifier": "Platform Owner", "password": owner_password},
    )
    assert name_login.status_code in {400, 401}
    assert "token" not in name_login.json()
    monkeypatch.setattr(settings, "OTP_HMAC_SECRET", "test-otp-secret-" + "x" * 40)
    monkeypatch.setattr(settings, "SMS_PROVIDER", "textbee")
    monkeypatch.setattr(settings, "TEXTBEE_API_KEY", "test-api-key")
    monkeypatch.setattr(settings, "TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1")
    reserved_registration = await client.post(
        "/api/auth/register/start",
        json={
            "name": "Duplicate Owner",
            "email": owner_email,
            "phone": "+919876543210",
            "password": PASSWORD,
            "account_type": "client",
        },
    )
    assert reserved_registration.status_code == 409
    assert "already exists" in reserved_registration.json()["detail"]

    legacy_owner = User(
        email=f"legacy-owner-{uuid4()}@example.test",
        name="Legacy Owner",
        phone_verified=True,
        password_hash=hash_password(owner_password),
        role="platform_owner",
    )
    db.add(legacy_owner)
    await db.flush()
    legacy_token = create_access_token(legacy_owner.id)
    app.dependency_overrides.pop(current_user, None)
    rejected = await client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {legacy_token}"},
    )
    assert rejected.status_code == 403
