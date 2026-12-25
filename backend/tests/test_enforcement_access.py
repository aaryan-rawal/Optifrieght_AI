import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.enforcement import (
    BanInput,
    BlacklistInput,
    ChallengeInput,
    ReportInput,
    _send_ban_sms,
    change_blacklist,
    challenge_strike,
    permanently_ban,
    submit_driver_report,
)
from app.config import settings
from app.services.integrations.identity import identity_fingerprint, registration_fingerprints
from app.main import sanitize_validation_errors


def test_identity_fingerprints_are_stable_keyed_and_domain_separated(monkeypatch):
    monkeypatch.setattr(settings, "IDENTITY_FINGERPRINT_SECRET", "f" * 40)
    first = identity_fingerprint("aadhaar", "1234 5678 9012")
    assert first == identity_fingerprint("aadhaar", "123456789012")
    assert first != identity_fingerprint("pan", "123456789012")
    assert "123456789012" not in first


def test_registration_fingerprints_never_return_raw_identity_values(monkeypatch):
    monkeypatch.setattr(settings, "IDENTITY_FINGERPRINT_SECRET", "f" * 40)
    rows = registration_fingerprints(
        "driver@example.test", "+919876543210", "123456789012", "ABCDE1234F", "DL-123456789"
    )
    assert {kind for kind, _ in rows} == {"email", "phone", "aadhaar", "pan", "license"}
    assert all(len(value) == 64 for _, value in rows)
    assert "123456789012" not in repr(rows)
    assert "ABCDE1234F" not in repr(rows)
    assert "DL-123456789" not in repr(rows)


def test_sensitive_identity_validation_errors_do_not_echo_input():
    raw_license = "DL-PRIVATE-123456"
    errors = sanitize_validation_errors([
        {"loc": ("body", "license_number"), "msg": "too long", "input": raw_license},
        {"loc": ("body", "email"), "msg": "invalid", "input": "not-an-email"},
    ])
    assert "input" not in errors[0]
    assert errors[1]["input"] == "not-an-email"
    assert raw_license not in repr(errors)
    registration_errors = sanitize_validation_errors(
        [{"loc": (), "msg": "invalid registration", "input": {"password": "secret", "aadhaar_number": "123456789012"}}],
        redact_all_inputs=True,
    )
    assert "input" not in registration_errors[0]


@pytest.mark.asyncio
async def test_registration_validation_response_does_not_echo_private_inputs():
    from httpx import ASGITransport, AsyncClient
    from app.main import app

    private_values = ["123456789012", "ABCDE1234F", "registration-password"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/auth/register/start", json={
            "name": "Company Admin",
            "email": "admin@example.test",
            "phone": "+919876543210",
            "password": private_values[2],
            "account_type": "organization_admin",
            "organization_id": "company-id",
            "aadhaar_number": private_values[0],
            "pan_number": private_values[1],
            "identity_use_confirmed": False,
        })

    assert response.status_code == 422
    assert all(value not in response.text for value in private_values)


def test_report_and_challenge_reasons_must_be_nonblank():
    with pytest.raises(ValidationError):
        ReportInput(shipment_id="shipment", reason="     ")
    with pytest.raises(ValidationError):
        ChallengeInput(explanation="          ")
    with pytest.raises(ValidationError):
        BanInput(reason="     ")


def test_only_platform_owner_can_blacklist_a_company():
    owner = SimpleNamespace(role="organization_owner", email="owner@example.test")
    with pytest.raises(HTTPException) as error:
        asyncio.run(change_blacklist(
            "company", "00000000-0000-0000-0000-000000000001",
            SimpleNamespace(action="blacklist", reason="reason"),
            user=owner, db=SimpleNamespace(),
        ))
    assert error.value.status_code == 403


def test_platform_owner_can_blacklist_and_reinstate_a_client(monkeypatch):
    owner = SimpleNamespace(
        id="owner-id",
        role="platform_owner",
        email="owner@example.test",
    )
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    client = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000001",
        role="client",
        organization_id=None,
        blacklisted=False,
        blacklist_reason=None,
        banned=False,
    )

    class FakeSession:
        def __init__(self):
            self.added = []
            self.committed = False

        async def scalar(self, _statement):
            return client

        def add(self, item):
            self.added.append(item)

        async def commit(self):
            self.committed = True

    db = FakeSession()
    result = asyncio.run(change_blacklist(
        "client",
        client.id,
        BlacklistInput(action="blacklist", reason="Repeated policy violations"),
        user=owner,
        db=db,
    ))
    assert result["blacklisted"] is True
    assert client.blacklisted is True
    assert db.committed

    db = FakeSession()
    result = asyncio.run(change_blacklist(
        "client",
        client.id,
        BlacklistInput(action="reinstate"),
        user=owner,
        db=db,
    ))
    assert result["blacklisted"] is False
    assert client.blacklisted is False
    assert client.blacklist_reason is None
    assert db.committed


def test_company_admin_cannot_blacklist_a_client():
    admin = SimpleNamespace(role="organization_admin", email="admin@example.test", organization_id="org")
    with pytest.raises(HTTPException) as error:
        asyncio.run(change_blacklist(
            "client",
            "00000000-0000-0000-0000-000000000001",
            BlacklistInput(action="blacklist", reason="reason"),
            user=admin,
            db=SimpleNamespace(),
        ))
    assert error.value.status_code == 403


def test_company_admin_cannot_blacklist_another_admin():
    admin = SimpleNamespace(role="organization_admin", email="admin@example.test", organization_id="org")
    with pytest.raises(HTTPException) as error:
        asyncio.run(change_blacklist(
            "admin", "00000000-0000-0000-0000-000000000001",
            SimpleNamespace(action="blacklist", reason="reason"),
            user=admin, db=SimpleNamespace(),
        ))
    assert error.value.status_code == 403


def test_only_clients_can_submit_driver_reports():
    admin = SimpleNamespace(role="organization_admin")
    with pytest.raises(HTTPException) as error:
        asyncio.run(submit_driver_report(
            ReportInput(shipment_id="00000000-0000-0000-0000-000000000001", reason="unsafe conduct"),
            user=admin, db=SimpleNamespace(),
        ))
    assert error.value.status_code == 403


def test_only_drivers_can_challenge_strikes():
    client = SimpleNamespace(role="client")
    with pytest.raises(HTTPException) as error:
        asyncio.run(challenge_strike(
            "strike",
            ChallengeInput(
                notification_id=uuid4(),
                explanation="I disagree with the reported facts.",
            ),
            user=client, db=SimpleNamespace(),
        ))
    assert error.value.status_code == 403


def test_company_admin_cannot_ban_a_client():
    admin = SimpleNamespace(role="organization_admin", email="admin@example.test", organization_id="org")
    with pytest.raises(HTTPException) as error:
        asyncio.run(permanently_ban(
            "client", "00000000-0000-0000-0000-000000000001",
            BanInput(reason="Repeated policy violations"),
            user=admin, db=SimpleNamespace(),
        ))
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_ban_sms_is_not_sent_without_explicit_enablement(monkeypatch):
    monkeypatch.setattr(settings, "BAN_SMS_ENABLED", False)
    sender = AsyncMock(side_effect=AssertionError("SMS must not be sent"))
    monkeypatch.setattr("app.api.enforcement.send_sms", sender)
    ban = SimpleNamespace(target_type="driver", sms_status="pending", sms_error=None)
    db = SimpleNamespace(commit=AsyncMock())

    await _send_ban_sms(db, ban, "+919876543210")

    assert ban.sms_status == "disabled"
    sender.assert_not_awaited()
    db.commit.assert_awaited_once()
