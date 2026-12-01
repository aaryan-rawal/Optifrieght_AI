from datetime import datetime, timezone

import pytest
from cryptography.fernet import Fernet

from app.authentication.mfa import (
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    recovery_code_index,
    totp_code,
    totp_uri,
    verify_totp,
)
from app.config import settings


RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_totp_uses_rfc6238_sha1_six_digit_code():
    assert totp_code(RFC_SECRET, 1) == "287082"
    assert verify_totp(RFC_SECRET, "287082", datetime.fromtimestamp(60, timezone.utc)) == 1
    assert verify_totp(RFC_SECRET, "287082", datetime.fromtimestamp(120, timezone.utc)) is None


def test_totp_rejects_non_numeric_or_wrong_length_codes():
    now = datetime.fromtimestamp(60, timezone.utc)
    assert verify_totp(RFC_SECRET, "28A082", now) is None
    assert verify_totp(RFC_SECRET, "28708", now) is None


def test_secret_encryption_requires_and_uses_configured_fernet_key(monkeypatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "MFA_ENCRYPTION_KEY", key)
    encrypted = encrypt_totp_secret(RFC_SECRET)
    assert encrypted != RFC_SECRET
    assert decrypt_totp_secret(encrypted) == RFC_SECRET

    monkeypatch.setattr(settings, "MFA_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    with pytest.raises(RuntimeError, match="Unable to decrypt"):
        decrypt_totp_secret(encrypted)


def test_recovery_codes_are_hashed_and_normalize_hyphens():
    codes, hashes = generate_recovery_codes()
    assert len(codes) == len(hashes) == 10
    assert all(len(code.replace("-", "")) == 20 for code in codes)
    assert recovery_code_index(codes[0].lower(), hashes) == 0
    assert recovery_code_index("invalid-code", hashes) is None


def test_totp_uri_encodes_account_name():
    uri = totp_uri(RFC_SECRET, "Person+test@example.com")
    assert uri.startswith("otpauth://totp/OptiFreight%20AI%3APerson%2Btest%40example.com?")
    assert "issuer=OptiFreight%20AI" in uri
