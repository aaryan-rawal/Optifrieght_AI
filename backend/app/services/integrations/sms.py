"""SMS delivery adapters for phone-verification OTPs (TextBee default, Twilio and generic HTTPS supported)."""
from __future__ import annotations
from dataclasses import dataclass
from urllib.parse import urlsplit
import httpx
from app.config import settings

class SMSNotConfigured(RuntimeError):
    pass


class SMSProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class SMSAcceptance:
    sms_batch_id: str | None
    delivery_status: str


def _textbee_base_url_is_safe() -> bool:
    try:
        parsed = urlsplit(settings.TEXTBEE_BASE_URL.strip())
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and parsed.hostname == "api.textbee.dev"
        and parsed.path.rstrip("/") == "/api/v1"
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
    )


def configured() -> bool:
    provider = settings.effective_sms_provider
    if provider == "textbee":
        return bool(
            settings.TEXTBEE_API_KEY.strip()
            and _textbee_base_url_is_safe()
        )
    if provider == "twilio":
        return bool(settings.SMS_TWILIO_ACCOUNT_SID and settings.SMS_TWILIO_AUTH_TOKEN and
                    (settings.SMS_TWILIO_MESSAGING_SERVICE_SID or settings.SMS_SENDER_ID))
    return bool(provider and settings.SMS_API_BASE_URL and settings.SMS_API_KEY and settings.SMS_SENDER_ID)


async def send_sms(to: str, body: str) -> SMSAcceptance:
    provider = settings.effective_sms_provider
    if not configured():
        raise SMSNotConfigured("SMS provider credentials are incomplete.")
    if provider == "textbee":
        url = settings.TEXTBEE_BASE_URL.rstrip("/") + "/gateway/send-sms"
        payload: dict[str, str | list[str]] = {"recipients": [to], "message": body}
        if settings.TEXTBEE_DEVICE_ID.strip():
            payload["deviceId"] = settings.TEXTBEE_DEVICE_ID.strip()
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={"x-api-key": settings.TEXTBEE_API_KEY, "Content-Type": "application/json"},
                )
                response.raise_for_status()
                response_data = response.json()
        except httpx.TimeoutException:
            raise SMSProviderError("TextBee did not respond before the request timed out.") from None
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 429:
                raise SMSProviderError("TextBee temporarily rate-limited the SMS request.") from None
            raise SMSProviderError("TextBee rejected the SMS request.") from None
        except (httpx.RequestError, ValueError):
            raise SMSProviderError("TextBee could not accept the SMS request.") from None
        data = response_data.get("data") if isinstance(response_data, dict) else None
        if not isinstance(data, dict):
            raise SMSProviderError("TextBee did not accept the SMS request.")
        batch_id = data.get("smsBatchId")
        has_batch = isinstance(batch_id, str) and bool(batch_id.strip())
        # Queued sends return success + smsBatchId. Instances that dispatch immediately return
        # successCount/failureCount instead (per TextBee's OpenAPI spec), so accept both shapes.
        immediate_ok = (
            isinstance(data.get("successCount"), int)
            and data["successCount"] >= 1
            and not data.get("failureCount")
        )
        if data.get("success") is False or not (has_batch or immediate_ok or data.get("success") is True):
            raise SMSProviderError("TextBee did not accept the SMS request.")
        if data.get("success") is True and not (has_batch or immediate_ok):
            raise SMSProviderError("TextBee returned an invalid SMS acceptance response.")
        return SMSAcceptance(sms_batch_id=batch_id if has_batch else None, delivery_status="pending")
    if provider == "twilio":
        sid = settings.SMS_TWILIO_ACCOUNT_SID
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
        form = {"To": to, "Body": body}
        if settings.SMS_TWILIO_MESSAGING_SERVICE_SID:
            form["MessagingServiceSid"] = settings.SMS_TWILIO_MESSAGING_SERVICE_SID
        else:
            form["From"] = settings.SMS_SENDER_ID
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(url, data=form, auth=(sid, settings.SMS_TWILIO_AUTH_TOKEN))
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException:
            raise SMSProviderError("The SMS provider did not respond before the request timed out.") from None
        except httpx.HTTPStatusError:
            raise SMSProviderError("The SMS provider rejected the message.") from None
        except (httpx.RequestError, ValueError):
            raise SMSProviderError("The SMS provider could not accept the message.") from None
        if not isinstance(data, dict) or not data.get("sid") or data.get("status") in {"failed", "undelivered"}:
            raise SMSProviderError("The SMS provider did not accept the message.")
        return SMSAcceptance(sms_batch_id=None, delivery_status="pending")
    # Generic provider adapter contract: POST /messages with Bearer key.
    base = settings.SMS_API_BASE_URL.rstrip("/")
    if not base.startswith("https://") and not base.startswith("http://localhost"):
        raise SMSProviderError("The SMS provider URL must use HTTPS.")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(base + "/messages", json={"to": to, "from": settings.SMS_SENDER_ID, "message": body},
                                         headers={"Authorization": f"Bearer {settings.SMS_API_KEY}"})
            response.raise_for_status()
    except httpx.TimeoutException:
        raise SMSProviderError("The SMS provider did not respond before the request timed out.") from None
    except httpx.HTTPStatusError:
        raise SMSProviderError("The SMS provider rejected the message.") from None
    except httpx.RequestError:
        raise SMSProviderError("The SMS provider could not accept the message.") from None
    return SMSAcceptance(sms_batch_id=None, delivery_status="pending")


# TextBee message states -> the coarse states stored on registration_otps.delivery_status.
_TEXTBEE_STATUS_MAP = {
    "pending": "pending",
    "dispatched": "pending",
    "sent": "sent",
    "delivered": "delivered",
    "failed": "failed",
}


async def fetch_textbee_delivery_status(batch_id: str) -> str | None:
    """Look up a TextBee batch. Returns pending/sent/delivered/failed, or None if it cannot be read.

    Read-only (GET), so it is safe to call repeatedly. Never raises for provider problems.
    """
    if settings.effective_sms_provider != "textbee" or not configured() or not batch_id:
        return None
    url = settings.TEXTBEE_BASE_URL.rstrip("/") + "/gateway/messages"
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            response = await client.get(
                url,
                params={"smsBatchId": batch_id, "limit": 1},
                headers={"x-api-key": settings.TEXTBEE_API_KEY},
            )
            response.raise_for_status()
            body = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        return None
    raw = items[0].get("status")
    if not isinstance(raw, str):
        return "pending"
    return _TEXTBEE_STATUS_MAP.get(raw.lower(), "pending")
