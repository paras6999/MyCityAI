"""OTP by SMS and the public-server switches (API.md §4.1)."""

import httpx
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.models import OtpCode
from app.services import sms

PHONE = "+919812345678"


def request(client):
    return client.post("/api/v1/auth/otp/request", json={"phone": PHONE})


def verify(client, otp):
    return client.post("/api/v1/auth/otp/verify", json={"phone": PHONE, "otp": otp})


def test_production_without_sms_provider_refuses_otp(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "app_env", "production")
    res = request(client)
    assert res.status_code == 503 and res.json()["error"]["code"] == "SMS_NOT_CONFIGURED"
    assert db.query(OtpCode).count() == 0


def test_sms_provider_sends_a_random_code_and_the_fixed_one_stops_working(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "sms_provider", "msg91")
    monkeypatch.setattr(settings, "sms_api_key", "test-key")
    sent = []
    monkeypatch.setattr(sms, "send_otp", lambda phone, code: sent.append((phone, code)))

    assert request(client).status_code == 200
    ((phone, code),) = sent
    assert phone == PHONE and len(code) == 6 and code.isdigit()
    if code != settings.dev_otp:
        assert verify(client, settings.dev_otp).json()["error"]["code"] == "OTP_INVALID"
    assert verify(client, code).status_code == 200


def test_sms_failure_is_reported_and_nothing_is_kept(client, db, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "sms_provider", "twofactor")
    monkeypatch.setattr(settings, "sms_api_key", "test-key")

    def boom(phone, code):
        raise sms.SmsError("refused")

    monkeypatch.setattr(sms, "send_otp", boom)
    res = request(client)
    assert res.status_code == 502 and res.json()["error"]["code"] == "SMS_FAILED"
    assert db.query(OtpCode).count() == 0


def test_msg91_request_shape(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "sms_provider", "msg91")
    monkeypatch.setattr(settings, "sms_api_key", "k")
    monkeypatch.setattr(settings, "sms_template", "tmpl")
    calls = []

    def fake_post(url, params, headers, timeout):
        calls.append((url, params, headers))
        return httpx.Response(200, json={"type": "success"})

    monkeypatch.setattr(sms.httpx, "post", fake_post)
    sms.send_otp("+919812345678", "424242")
    ((url, params, headers),) = calls
    assert url.endswith("/api/v5/otp") and headers == {"authkey": "k"}
    assert params == {"template_id": "tmpl", "mobile": "919812345678", "otp": "424242"}

    monkeypatch.setattr(
        sms.httpx, "post", lambda *a, **k: httpx.Response(200, json={"type": "error"})
    )
    try:
        sms.send_otp("+919812345678", "424242")
        raise AssertionError("expected SmsError")
    except sms.SmsError:
        pass


def test_api_docs_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(get_settings(), "api_docs", False)
    with TestClient(create_app()) as quiet:
        assert quiet.get("/docs").status_code == 404
        assert quiet.get("/openapi.json").status_code == 404
