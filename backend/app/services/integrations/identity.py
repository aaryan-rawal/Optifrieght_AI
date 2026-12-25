"""Generic identity-provider adapter.

The selected Indian KYC provider's API contract and legal authorization must be confirmed
before enabling this adapter. Never send Aadhaar/PAN/DL values to an unconfigured endpoint.
"""
from __future__ import annotations
import hashlib
import hmac
import re
import httpx
from app.config import settings

class IdentityProviderNotConfigured(RuntimeError):
    pass


def identity_fingerprint(identity_type: str, value: str) -> str:
    """Return a keyed, non-reversible lookup token without retaining the identifier."""
    normalized = re.sub(r"\s+", "", value).casefold()
    secret = settings.IDENTITY_FINGERPRINT_SECRET.strip() or settings.effective_jwt_secret
    if not normalized or len(secret) < 32:
        raise ValueError("A valid identity and a 32-character fingerprint secret are required.")
    message = f"optifreight/ban-identity/v1:{identity_type}:{normalized}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def registration_fingerprints(
    email: str,
    phone: str,
    aadhaar_number: str | None = None,
    pan_number: str | None = None,
    license_number: str | None = None,
) -> list[tuple[str, str]]:
    identities = [("email", email), ("phone", phone)]
    if aadhaar_number:
        identities.append(("aadhaar", aadhaar_number))
    if pan_number:
        identities.append(("pan", pan_number))
    if license_number:
        identities.append(("license", license_number))
    return [(kind, identity_fingerprint(kind, value)) for kind, value in identities]

def configured() -> bool:
    return bool(
        settings.IDENTITY_VERIFICATION_API_BASE_URL
        and settings.IDENTITY_VERIFICATION_API_KEY
        and settings.IDENTITY_VERIFICATION_PROVIDER
    )


async def verify_identity(payload: dict) -> dict:
    if not configured():
        return {
            "status": "manual_review_required",
            "verified": False,
            "message": "No authorized identity-verification provider is configured; manual review is required.",
        }
    base = settings.IDENTITY_VERIFICATION_API_BASE_URL.rstrip("/")
    if not (base.startswith("https://") or base.startswith("http://localhost") or base.startswith("http://127.0.0.1")):
        raise ValueError("Identity provider URL must use HTTPS (except local development).")
    url = base + "/verify"
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(url, json=payload, headers={"Authorization": f"Bearer {settings.IDENTITY_VERIFICATION_API_KEY}", "X-Provider": settings.IDENTITY_VERIFICATION_PROVIDER})
        response.raise_for_status()
        data = response.json()
    # Normalize only a provider-confirmed boolean; never infer a pass from HTTP 200.
    verified = data.get("verified") is True and data.get("status") in {"verified", "success"}
    return {"status": "verified" if verified else "review_required", "verified": verified,
            "provider": settings.IDENTITY_VERIFICATION_PROVIDER, "reference": data.get("reference"),
            "checks": data.get("checks", {})}
