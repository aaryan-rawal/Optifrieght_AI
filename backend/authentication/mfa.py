"""TOTP and recovery-code utilities for server-backed multi-factor authentication."""
import base64
import binascii
import hashlib
import hmac
import secrets
import struct
from datetime import datetime, timezone
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


def _cipher() -> Fernet:
    key = settings.MFA_ENCRYPTION_KEY
    if not key:
        raise RuntimeError("MFA_ENCRYPTION_KEY is not configured.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError) as exc:
        raise RuntimeError("MFA_ENCRYPTION_KEY is invalid; configure a valid Fernet key.") from exc


def encryption_available() -> bool:
    try:
        _cipher()
    except RuntimeError:
        return False
    return True


def encrypt_totp_secret(secret: str) -> str:
    return _cipher().encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_totp_secret(encrypted: str) -> str:
    try:
        return _cipher().decrypt(encrypted.encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise RuntimeError("Unable to decrypt the MFA secret; verify the configured encryption key.") from exc


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret: str, counter: int) -> str:
    padding = "=" * (-len(secret) % 8)
    try:
        key = base64.b32decode(secret + padding, casefold=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid TOTP secret.") from exc
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def verify_totp(secret: str, code: str, now: datetime | None = None) -> int | None:
    if len(code) != 6 or not code.isdigit():
        return None
    current = now or datetime.now(timezone.utc)
    counter = int(current.timestamp() // 30)
    for candidate in range(max(0, counter - 1), counter + 2):
        if hmac.compare_digest(totp_code(secret, candidate), code):
            return candidate
    return None


def totp_uri(secret: str, account_name: str) -> str:
    label = quote(f"OptiFreight AI:{account_name}", safe="")
    issuer = quote("OptiFreight AI", safe="")
    return f"otpauth://totp/{label}?secret={secret}&issuer={issuer}&algorithm=SHA1&digits=6&period=30"


def generate_recovery_codes() -> tuple[list[str], list[str]]:
    codes = [
        "-".join(secrets.token_hex(2).upper() for _ in range(5))
        for _ in range(10)
    ]
    hashes = [hashlib.sha256(code.replace("-", "").encode("ascii")).hexdigest() for code in codes]
    return codes, hashes


def recovery_code_index(code: str, hashes: list[str]) -> int | None:
    normalized = "".join(character for character in code.upper() if character.isalnum())
    if len(normalized) != 20:
        return None
    candidate_hash = hashlib.sha256(normalized.encode("ascii")).hexdigest()
    for index, stored_hash in enumerate(hashes):
        if hmac.compare_digest(candidate_hash, stored_hash):
            return index
    return None
