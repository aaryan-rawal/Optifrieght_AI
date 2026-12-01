import pytest

from app.config import settings
from app.services.integrations import ewaybill, sms


@pytest.mark.asyncio
async def test_sms_does_not_send_when_provider_is_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "SMS_PROVIDER", "")
    monkeypatch.setattr(settings, "SMS_API_BASE_URL", "")
    monkeypatch.setattr(settings, "SMS_API_KEY", "")
    monkeypatch.setattr(settings, "SMS_SENDER_ID", "")
    monkeypatch.setattr(settings, "TEXTBEE_API_KEY", "")

    def unexpected_client(*_args, **_kwargs):
        raise AssertionError("SMS provider must not be contacted.")

    monkeypatch.setattr(sms.httpx, "AsyncClient", unexpected_client)
    with pytest.raises(sms.SMSNotConfigured):
        await sms.send_sms("+15555550123", "test")


@pytest.mark.asyncio
async def test_ewaybill_does_not_send_when_provider_is_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "EWAYBILL_API_BASE_URL", "")
    monkeypatch.setattr(settings, "EWAYBILL_API_KEY", "")

    def unexpected_client(*_args, **_kwargs):
        raise AssertionError("E-Way Bill provider must not be contacted.")

    monkeypatch.setattr(ewaybill.httpx, "AsyncClient", unexpected_client)
    assert ewaybill.configured() is False
    with pytest.raises(ewaybill.EWayBillNotConfigured):
        await ewaybill.create_ewaybill({})
