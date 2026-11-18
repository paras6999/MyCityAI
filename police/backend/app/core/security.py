from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import APIError
from app.models import User

ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "sys": "police",  # a municipal token can never be used here (different secret too)
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def user_from_token(db: Session, token: str) -> User:
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise APIError(401, "TOKEN_EXPIRED", "Session expired, sign in again") from exc
    except jwt.PyJWTError as exc:
        raise APIError(401, "UNAUTHORIZED", "Invalid token") from exc
    if payload.get("sys") != "police":
        raise APIError(401, "UNAUTHORIZED", "Invalid token")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise APIError(401, "UNAUTHORIZED", "User not found or disabled")
    return user


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None:
        raise APIError(401, "UNAUTHORIZED", "Missing bearer token")
    return user_from_token(db, credentials.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: str) -> Callable[[User], User]:
    def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise APIError(403, "FORBIDDEN", "Your role cannot do this")
        return user

    return checker


Staff = Annotated[User, Depends(require_role("operator", "supervisor", "admin"))]
Supervisor = Annotated[User, Depends(require_role("supervisor", "admin"))]
Admin = Annotated[User, Depends(require_role("admin"))]
