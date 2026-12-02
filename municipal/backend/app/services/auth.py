import logging
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.security import create_token, hash_secret, verify_secret
from app.models import OtpCode, User
from app.models.user import STAFF_ROLES
from app.schemas.auth import OtpTokenResponse, TokenResponse
from app.schemas.user import UserOut
from app.services import audit, sms

logger = logging.getLogger(__name__)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def issue_tokens(user: User) -> dict:
    return {
        "access_token": create_token(user, "access"),
        "refresh_token": create_token(user, "refresh"),
        "expires_in": get_settings().access_token_minutes * 60,
        "user": UserOut.model_validate(user),
    }


def request_otp(db: Session, phone: str) -> int:
    """Create (or replace) the OTP for a phone number. Returns seconds until it expires."""
    settings = get_settings()
    now = datetime.now(UTC)
    existing = db.get(OtpCode, phone)
    resend_after = timedelta(seconds=settings.otp_resend_seconds)
    if existing and now - _as_utc(existing.sent_at) < resend_after:
        raise APIError(429, "RATE_LIMITED", "Please wait before requesting another OTP")

    use_sms = sms.configured()
    if settings.is_production and not use_sms:
        # A random code nobody receives would lock every citizen out; say so instead.
        raise APIError(503, "SMS_NOT_CONFIGURED", "Sign-in by SMS is not available yet")
    code = f"{secrets.randbelow(10**6):06d}" if use_sms else settings.dev_otp
    record = existing or OtpCode(phone=phone)
    record.code_hash = hash_secret(code)
    record.sent_at = now
    record.expires_at = now + timedelta(seconds=settings.otp_ttl_seconds)
    record.attempts = 0
    db.add(record)
    if use_sms:
        try:
            sms.send_otp(phone, code)
        except sms.SmsError as exc:
            db.rollback()
            raise APIError(502, "SMS_FAILED", "Could not send the SMS, please try again") from exc
    db.commit()

    if not use_sms:
        # Development without an SMS provider: the code is fixed (DEV_OTP) and logged.
        logger.info("Development OTP for %s is %s", phone, code)
    return settings.otp_ttl_seconds


def verify_otp(db: Session, phone: str, otp: str) -> OtpTokenResponse:
    settings = get_settings()
    record = db.get(OtpCode, phone)
    if record is None:
        raise APIError(400, "OTP_INVALID", "Request an OTP first")
    if datetime.now(UTC) > _as_utc(record.expires_at):
        raise APIError(400, "OTP_EXPIRED", "OTP has expired, request a new one")
    if record.attempts >= settings.otp_max_attempts:
        raise APIError(429, "RATE_LIMITED", "Too many wrong attempts, request a new OTP")
    if not verify_secret(otp, record.code_hash):
        record.attempts += 1
        db.commit()
        raise APIError(400, "OTP_INVALID", "Incorrect OTP")

    db.delete(record)
    user = db.scalar(select(User).where(User.phone == phone))
    is_new_user = user is None
    if user is None:
        user = User(phone=phone, role="citizen", language="en")
        db.add(user)
    elif user.role != "citizen":
        raise APIError(403, "FORBIDDEN", "Staff accounts must sign in with username and password")
    elif not user.is_active:
        raise APIError(403, "FORBIDDEN", "This account is disabled")
    db.commit()
    db.refresh(user)
    return OtpTokenResponse(**issue_tokens(user), is_new_user=is_new_user)


def staff_login(
    db: Session, username: str, password: str, ip: str | None = None, agent: str | None = None
) -> TokenResponse:
    """Username + password. After `login_max_failures` wrong passwords in a row the account is
    locked for `login_lock_minutes`. Every attempt is written to the audit trail."""
    settings = get_settings()
    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.username == username))
    staff = user is not None and user.role in STAFF_ROLES and user.is_active

    def log(action: str, status: int, reason: str | None = None) -> None:
        audit.record(
            db, action, actor=user if staff else None, actor_name=username[:60],
            method="POST", route="/api/v1/auth/login", status_code=status, ip=ip,
            user_agent=agent, details={"reason": reason} if reason else None,
        )  # fmt: skip

    if staff and user.locked_until and _as_utc(user.locked_until) > now:
        log("login.locked", 423, "account locked")
        minutes = max(1, int((_as_utc(user.locked_until) - now).total_seconds() // 60) + 1)
        raise APIError(
            423, "ACCOUNT_LOCKED",
            f"Too many wrong passwords. Try again in {minutes} minutes.",
            {"retry_after_minutes": minutes},
        )  # fmt: skip
    if not staff or not verify_secret(password, user.password_hash):
        if staff:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= settings.login_max_failures:
                user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                user.failed_logins = 0
            db.commit()
        log("login.failed", 401, "wrong password" if staff else "unknown or disabled user")
        raise APIError(401, "INVALID_CREDENTIALS", "Wrong username or password")
    user.failed_logins = 0
    user.locked_until = None
    db.commit()
    log("login.success", 200)
    return TokenResponse(**issue_tokens(user))
