import pytest
import httpx

from app.config import settings
from app.services.integrations import sms
from app.services.integrations.sms import configured


def test_twilio_requires_all_credentials(monkeypatch):
    monkeypatch.setattr(settings, "SMS_PROVIDER", "twilio")
    monkeypatch.setattr(settings, "SMS_TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setattr(settings, "SMS_TWILIO_AUTH_TOKEN", "secret")
    monkeypatch.setattr(settings, "SMS_TWILIO_MESSAGING_SERVICE_SID", "MG123")
    monkeypatch.setattr(settings, "SMS_SENDER_ID", "")
    assert configured() is True
    monkeypatch.setattr(settings, "SMS_TWILIO_AUTH_TOKEN", "")
    assert configured() is False


def test_generic_sms_requires_endpoint_key_and_sender(monkeypatch):
    monkeypatch.setattr(settings, "SMS_PROVIDER", "generic")
    monkeypatch.setattr(settings, "SMS_API_BASE_URL", "https://sms.example.test")
    monkeypatch.setattr(settings, "SMS_API_KEY", "key")
    monkeypatch.setattr(settings, "SMS_SENDER_ID", "OPTIFREIGHT")
    assert configured() is True
    monkeypatch.setattr(settings, "SMS_API_BASE_URL", "")
    assert configured() is False


def test_textbee_rejects_nonofficial_base_url(monkeypatch):
    monkeypatch.setattr(settings, "SMS_PROVIDER", "textbee")
    monkeypatch.setattr(settings, "TEXTBEE_API_KEY", "test-api-key")
    monkeypatch.setattr(settings, "TEXTBEE_BASE_URL", "https://example.test/api/v1")
    assert configured() is False


@pytest.mark.asyncio
async def test_textbee_sends_e164_message_and_preserves_accepted_batch(monkeypatch):
    monkeypatch.setattr(settings, "SMS_PROVIDER", "textbee")
    monkeypatch.setattr(settings, "TEXTBEE_API_KEY", "test-api-key")
    monkeypatch.setattr(settings, "TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1")
    monkeypatch.setattr(settings, "TEXTBEE_DEVICE_ID", "device-test")
    sent = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "data": {
                    "success": True,
                    "smsBatchId": "batch-test",
                    "recipientCount": 1,
                }
            }

    class Client:
        def __init__(self, *, timeout, follow_redirects):
            assert timeout == 15
            assert follow_redirects is False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, json, headers):
            sent.update(url=url, json=json, headers=headers)
            return Response()

    monkeypatch.setattr(sms.httpx, "AsyncClient", Client)
    result = await sms.send_sms("+919876543210", "verification message")

    assert result.sms_batch_id == "batch-test"
    assert result.delivery_status == "pending"
    assert sent["url"] == "https://api.textbee.dev/api/v1/gateway/send-sms"
    assert sent["json"] == {
        "recipients": ["+919876543210"],
        "message": "verification message",
        "deviceId": "device-test",
    }
    assert sent["headers"]["x-api-key"] == "test-api-key"


@pytest.mark.asyncio
async def test_textbee_does_not_claim_acceptance_for_invalid_response(monkeypatch):
    monkeypatch.setattr(settings, "SMS_PROVIDER", "textbee")
    monkeypatch.setattr(settings, "TEXTBEE_API_KEY", "test-api-key")
    monkeypatch.setattr(settings, "TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1")
    monkeypatch.setattr(settings, "TEXTBEE_DEVICE_ID", "")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": {"success": False}}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(sms.httpx, "AsyncClient", Client)
    with pytest.raises(sms.SMSProviderError):
        await sms.send_sms("+919876543210", "verification message")


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["429", "timeout"])
async def test_textbee_provider_failures_are_safe_and_not_retried(monkeypatch, failure):
    monkeypatch.setattr(settings, "SMS_PROVIDER", "textbee")
    monkeypatch.setattr(settings, "TEXTBEE_API_KEY", "never-echo-this-key")
    monkeypatch.setattr(settings, "TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1")
    monkeypatch.setattr(settings, "TEXTBEE_DEVICE_ID", "")
    calls = []

    class Response:
        def raise_for_status(self):
            request = httpx.Request("POST", "https://api.textbee.dev/api/v1/gateway/send-sms")
            response = httpx.Response(429, request=request)
            raise httpx.HTTPStatusError("upstream error", request=request, response=response)

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            calls.append(True)
            if failure == "timeout":
                raise httpx.TimeoutException("upstream timeout")
            return Response()

    monkeypatch.setattr(sms.httpx, "AsyncClient", Client)
    with pytest.raises(sms.SMSProviderError) as error:
        await sms.send_sms("+919876543210", "verification message")
    assert "never-echo-this-key" not in str(error.value)
    assert len(calls) == 1
