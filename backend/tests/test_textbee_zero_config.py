"""TextBee should work from just TEXTBEE_API_KEY, and tolerate both documented send responses."""
import pytest

from app.config import Settings, settings
from app.services import otp_verification
from app.services.integrations import sms


def _clean(monkeypatch, **overrides):
    base = dict(
        SMS_PROVIDER="", TEXTBEE_API_KEY="", TEXTBEE_DEVICE_ID="",
        TEXTBEE_BASE_URL="https://api.textbee.dev/api/v1", OTP_HMAC_SECRET="",
        JWT_SECRET_KEY="j" * 64, JWT_SECRET="",
    )
    base.update(overrides)
    for key, value in base.items():
        monkeypatch.setattr(settings, key, value)


def test_api_key_alone_selects_textbee_and_makes_otp_ready(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key")
    assert settings.effective_sms_provider == "textbee"
    assert sms.configured() is True
    assert otp_verification.otp_configuration_ready() is True
    assert otp_verification.configuration_problems() == []


def test_without_key_reports_exactly_what_to_set(monkeypatch):
    _clean(monkeypatch)
    assert otp_verification.otp_configuration_ready() is False
    assert any("TEXTBEE_API_KEY" in p for p in otp_verification.configuration_problems())


def test_derived_otp_secret_is_long_stable_and_not_the_jwt_secret(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key")
    derived = settings.effective_otp_hmac_secret
    assert len(derived) == 64 and derived != settings.JWT_SECRET_KEY
    assert derived == settings.effective_otp_hmac_secret
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "k" * 64)
    assert settings.effective_otp_hmac_secret != derived


def test_explicit_secret_and_provider_still_win(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key", SMS_PROVIDER="twilio", OTP_HMAC_SECRET="s" * 40)
    assert settings.effective_sms_provider == "twilio"
    assert settings.effective_otp_hmac_secret == "s" * 40


def test_short_jwt_secret_does_not_silently_derive(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key", JWT_SECRET_KEY="short")
    assert settings.effective_otp_hmac_secret == ""
    assert otp_verification.otp_configuration_ready() is False


class _Resp:
    def __init__(self, body):
        self._body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self._body


def _client(body, record=None):
    class Client:
        def __init__(self, **_kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return None

        async def post(self, *_a, **_k):
            return _Resp(body)

        async def get(self, url, *, params, headers):
            if record is not None:
                record.update(url=url, params=params, headers=headers)
            return _Resp(body)

    return Client


@pytest.mark.asyncio
async def test_immediate_dispatch_response_without_batch_id_is_accepted(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key")
    monkeypatch.setattr(sms.httpx, "AsyncClient", _client({"data": {"successCount": 1, "failureCount": 0}}))
    result = await sms.send_sms("+919876543210", "hi")
    assert result.sms_batch_id is None and result.delivery_status == "pending"


@pytest.mark.asyncio
async def test_immediate_dispatch_with_failures_is_rejected(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key")
    monkeypatch.setattr(sms.httpx, "AsyncClient", _client({"data": {"successCount": 0, "failureCount": 1}}))
    with pytest.raises(sms.SMSProviderError):
        await sms.send_sms("+919876543210", "hi")


@pytest.mark.asyncio
async def test_success_true_without_any_identifier_is_rejected(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key")
    monkeypatch.setattr(sms.httpx, "AsyncClient", _client({"data": {"success": True}}))
    with pytest.raises(sms.SMSProviderError):
        await sms.send_sms("+919876543210", "hi")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "raw,expected",
    [("dispatched", "pending"), ("sent", "sent"), ("delivered", "delivered"), ("failed", "failed"), (None, "pending")],
)
async def test_delivery_status_lookup_maps_textbee_states(monkeypatch, raw, expected):
    _clean(monkeypatch, TEXTBEE_API_KEY="key")
    seen = {}
    monkeypatch.setattr(sms.httpx, "AsyncClient", _client({"data": [{"status": raw}]}, seen))
    assert await sms.fetch_textbee_delivery_status("batch-1") == expected
    assert seen["url"].endswith("/gateway/messages")
    assert seen["params"]["smsBatchId"] == "batch-1"
    assert seen["headers"]["x-api-key"] == "key"


@pytest.mark.asyncio
async def test_delivery_status_lookup_never_raises(monkeypatch):
    _clean(monkeypatch, TEXTBEE_API_KEY="key")

    class Boom(_client({})):
        async def get(self, *_a, **_k):
            raise sms.httpx.ConnectError("down")

    monkeypatch.setattr(sms.httpx, "AsyncClient", Boom)
    assert await sms.fetch_textbee_delivery_status("batch-1") is None
