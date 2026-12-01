import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.driver_verification import DriverIdentityPayload, verify_fleet_driver
from app.config import settings
from app.services.integrations import identity


def _disable_identity_provider(monkeypatch):
    monkeypatch.setattr(settings, "IDENTITY_VERIFICATION_API_BASE_URL", "")
    monkeypatch.setattr(settings, "IDENTITY_VERIFICATION_API_KEY", "")
    monkeypatch.setattr(settings, "IDENTITY_VERIFICATION_PROVIDER", "")


def test_unconfigured_identity_adapter_returns_manual_review_without_http(monkeypatch):
    _disable_identity_provider(monkeypatch)

    async def unexpected_client(*args, **kwargs):
        _ = args, kwargs
        raise AssertionError("Identity provider must not be contacted.")

    monkeypatch.setattr(identity.httpx, "AsyncClient", unexpected_client)
    result = asyncio.run(identity.verify_identity({"aadhaar_number": "1" * 12}))

    assert result["status"] == "manual_review_required"
    assert result["verified"] is False


def test_manual_review_payload_cannot_include_identity_data():
    with pytest.raises(ValidationError, match="must not include personal identity data"):
        DriverIdentityPayload(manual_review=True, aadhaar_number="1" * 12)


def test_provider_payload_requires_explicit_subject_consent():
    with pytest.raises(ValidationError, match="explicit consent"):
        DriverIdentityPayload(
            date_of_birth="1990-01-01",
            driving_license_number="DL12345",
            pan_number="ABCDE1234F",
            aadhaar_number="1" * 12,
        )


def test_manual_review_endpoint_does_not_collect_or_store_identity_values(monkeypatch):
    _disable_identity_provider(monkeypatch)
    driver = SimpleNamespace(
        id="driver-id",
        name="Driver",
        date_of_birth=None,
        verification_status="not_submitted",
        verification_result=None,
        license_number=None,
        aadhaar_last4=None,
        pan_masked=None,
    )
    db = SimpleNamespace(
        scalar=AsyncMock(return_value=driver),
        commit=AsyncMock(),
    )
    user = SimpleNamespace(organization_id="organization-id", id="owner-id")

    result = asyncio.run(
        verify_fleet_driver(
            "driver-id",
            DriverIdentityPayload(manual_review=True),
            user=user,
            db=db,
        )
    )

    assert result["verification_status"] == "manual_review_required"
    assert driver.verification_result["verified"] is False
    assert driver.license_number is None
    assert driver.aadhaar_last4 is None
    assert driver.pan_masked is None
    db.commit.assert_awaited_once()


def test_provider_submission_is_blocked_when_provider_is_not_configured(monkeypatch):
    _disable_identity_provider(monkeypatch)
    driver = SimpleNamespace(
        id="driver-id",
        name="Driver",
        date_of_birth=None,
        verification_status="not_submitted",
        verification_result=None,
    )
    db = SimpleNamespace(scalar=AsyncMock(return_value=driver), commit=AsyncMock())
    user = SimpleNamespace(organization_id="organization-id", id="owner-id")
    payload = DriverIdentityPayload(
        subject_consent_confirmed=True,
        date_of_birth="1990-01-01",
        driving_license_number="DL12345",
        pan_number="ABCDE1234F",
        aadhaar_number="1" * 12,
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(verify_fleet_driver("driver-id", payload, user=user, db=db))

    assert error.value.status_code == 503
    db.commit.assert_not_awaited()
