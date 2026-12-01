from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.config import settings
from app.schemas import RegisterStartIn, RegisterVerifyIn
from app.services import otp_verification as otp


def test_otp_generation_keeps_leading_zeroes(monkeypatch):
    monkeypatch.setattr(otp.secrets, "randbelow", lambda _limit: 7)
    assert otp.generate_otp() == "000007"


def test_otp_verifier_is_bound_to_challenge_phone_user_and_tenant(monkeypatch):
    monkeypatch.setattr(settings, "OTP_HMAC_SECRET", "x" * 48)
    arguments = {
        "challenge_id": "challenge-id",
        "purpose": "phone_change",
        "phone": "+919876543210",
        "user_id": "user-id",
        "organization_id": "tenant-id",
        "registration_payload": {"email": "user@example.test"},
    }
    verifier = otp.otp_verifier("000007", **arguments)
    assert verifier == otp.otp_verifier("000007", **arguments)
    assert verifier != otp.otp_verifier("000007", **{**arguments, "phone": "+919876543211"})
    assert verifier != otp.otp_verifier("000007", **{**arguments, "user_id": "other-user"})
    assert verifier != otp.otp_verifier("000007", **{**arguments, "organization_id": "other-tenant"})
    assert verifier != otp.otp_verifier("000007", **{**arguments, "purpose": "registration"})
    assert verifier != otp.otp_verifier(
        "000007",
        **{**arguments, "registration_payload": {"email": "other@example.test"}},
    )


def test_challenge_expires_at_exact_five_minute_boundary():
    created = datetime(2026, 11, 23, 0, 0, tzinfo=timezone.utc)
    expires = created + timedelta(seconds=settings.OTP_TTL_SECONDS)
    assert settings.OTP_TTL_SECONDS == 300
    assert otp.challenge_expired(expires, expires - timedelta(microseconds=1)) is False
    assert otp.challenge_expired(expires, expires) is True


def test_phone_normalization_uses_indian_region_and_e164():
    assert otp.normalize_phone_number("9876543210") == "+919876543210"
    assert otp.normalize_phone_number("+1 202 555 0123") == "+12025550123"


@pytest.mark.parametrize("phone", ["12345", "not-a-number", "+919876543210123456"])
def test_phone_normalization_rejects_invalid_numbers(phone):
    with pytest.raises(ValueError):
        otp.normalize_phone_number(phone)


def test_registration_otp_schema_requires_exact_six_decimal_digits():
    with pytest.raises(ValidationError):
        RegisterVerifyIn(challenge_id="c3f5c27c-b9d8-4df8-996d-e2e284e74e86", otp="12a456")
    with pytest.raises(ValidationError):
        RegisterVerifyIn(challenge_id="c3f5c27c-b9d8-4df8-996d-e2e284e74e86", otp="12345")


def test_registration_schema_normalizes_phone_with_library():
    payload = RegisterStartIn(
        name="Test Driver",
        email="driver@example.com",
        phone="9876543210",
        password="secure-pass-123",
    )
    assert payload.phone == "+919876543210"
