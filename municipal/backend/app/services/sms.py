"""OTP by SMS (API.md §4.1).

Providers (pick with SMS_PROVIDER; both need DLT registration of the sender id and the OTP
template in India — check the provider's current docs when setting up):
- msg91:     POST https://control.msg91.com/api/v5/otp?template_id=…&mobile=91XXXXXXXXXX&otp=…
             header `authkey: SMS_API_KEY`, SMS_TEMPLATE = the DLT-approved template id
- twofactor: GET https://2factor.in/API/V1/{SMS_API_KEY}/SMS/{phone}/{otp}/{SMS_TEMPLATE}

The code itself is created and checked by the backend (auth.py); the provider only delivers it.
"""

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)
TIMEOUT = 10
PROVIDERS = ("msg91", "twofactor")


class SmsError(Exception):
    pass


def configured() -> bool:
    settings = get_settings()
    return settings.sms_provider in PROVIDERS and bool(settings.sms_api_key)


def _digits(phone: str) -> str:
    """'+919876543210' → '919876543210'"""
    return "".join(ch for ch in phone if ch.isdigit())


def send_otp(phone: str, code: str) -> None:
    """Send the code; raises SmsError when the provider does not accept it."""
    settings = get_settings()
    provider, key, template = settings.sms_provider, settings.sms_api_key, settings.sms_template
    try:
        if provider == "msg91":
            response = httpx.post(
                "https://control.msg91.com/api/v5/otp",
                params={"template_id": template or "", "mobile": _digits(phone), "otp": code},
                headers={"authkey": key or ""},
                timeout=TIMEOUT,
            )
            ok = response.status_code == 200 and response.json().get("type") == "success"
        elif provider == "twofactor":
            url = f"https://2factor.in/API/V1/{key}/SMS/{phone}/{code}"
            response = httpx.get(f"{url}/{template}" if template else url, timeout=TIMEOUT)
            ok = response.status_code == 200 and response.json().get("Status") == "Success"
        else:
            raise SmsError(f"Unknown SMS provider {provider!r}")
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("SMS to %s… failed: %s", phone[:6], exc)
        raise SmsError("SMS request failed") from exc
    if not ok:
        logger.warning(
            "SMS provider refused the OTP (%s): %s", response.status_code, response.text[:200]
        )
        raise SmsError("SMS provider refused the message")
