"""Writes the audit trail (app/services/audit.py) for every request that changes something, every
view of a complaint's personal data, every audit-log access and every refused (401/403) staff
request. Sign-ins are recorded by the auth service itself (it knows the username tried).

Nothing from the request body is stored: no passwords, OTPs, tokens, photos or descriptions.
"""

import inspect
import logging

from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool

from app.core.db import get_db
from app.core.security import decode_token
from app.models import User
from app.services import audit

logger = logging.getLogger(__name__)
API_PREFIX = "/api/v1"  # same as app.main

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
# Recorded by app/services/auth.py, or not worth a row (machine traffic, read receipts)
SKIP_ROUTES = {
    f"{API_PREFIX}/auth/login",
    f"{API_PREFIX}/auth/otp/request",
    f"{API_PREFIX}/auth/otp/verify",
    f"{API_PREFIX}/auth/refresh",
    f"{API_PREFIX}/sensors/readings",
    f"{API_PREFIX}/staff/notifications/{{notification_id}}/read",
    f"{API_PREFIX}/staff/notifications/read-all",
}
# Reads that show personal data or the audit trail itself
AUDITED_READS = {
    f"{API_PREFIX}/staff/complaints/{{complaint_id}}": "complaint.view",
    f"{API_PREFIX}/audit/log": "audit.view",
    f"{API_PREFIX}/audit/log.csv": "audit.export",
    f"{API_PREFIX}/audit/verify": "audit.verify",
}
ACTIONS = {
    ("PATCH", "/staff/complaints/{complaint_id}"): "complaint.update",
    ("POST", "/staff/complaints/{complaint_id}/comments"): "complaint.comment",
    ("POST", "/staff/complaints/{complaint_id}/escalate"): "complaint.escalate",
    ("POST", "/staff/complaints/{complaint_id}/remind"): "complaint.remind",
    ("POST", "/staff/complaints/{complaint_id}/review"): "complaint.review",
    ("POST", "/staff/complaints/{complaint_id}/proof"): "complaint.proof",
    ("POST", "/staff/complaints/{complaint_id}/ward"): "complaint.move_ward",
    ("POST", "/staff/citizens/{user_id}/block"): "citizen.block",
    ("POST", "/staff/citizens/{user_id}/unblock"): "citizen.unblock",
    ("POST", "/citizen/complaints"): "complaint.create",
    ("POST", "/citizen/complaints/{complaint_id}/appeal"): "complaint.appeal",
    ("POST", "/citizen/complaints/{complaint_id}/feedback"): "complaint.feedback",
    ("POST", "/announcements"): "announcement.create",
    ("PATCH", "/announcements/{announcement_id}"): "announcement.update",
    ("DELETE", "/announcements/{announcement_id}"): "announcement.delete",
    ("POST", "/announcements/{announcement_id}/publish"): "announcement.publish",
    ("POST", "/bridge/events"): "bridge.event",
    ("POST", "/bridge/stats"): "bridge.stats",
    ("PATCH", "/auth/me"): "account.update",
    ("DELETE", "/auth/me"): "account.close",
}


def _db_session(app: FastAPI):
    """The same session factory the routes use (tests override get_db)."""
    return app.dependency_overrides.get(get_db, get_db)()


def _actor(db, request: Request) -> User | None:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    try:
        payload = decode_token(header[7:], "access")
        return db.get(User, int(payload["sub"]))
    except Exception:
        return None


def _entity(path_params: dict) -> tuple[str | None, str | None]:
    for name, value in path_params.items():
        if name.endswith("_id"):
            return name[:-3], str(value)
    return None, None


def client_ip(request: Request) -> str | None:
    # uvicorn --proxy-headers already puts the real client (from Caddy) in request.client
    return request.client.host if request.client else None


def _write(app: FastAPI, request: Request, route: str, status: int, action: str) -> None:
    made = _db_session(app)
    # get_db is a generator; a test override may hand back a ready session instead
    sessions = made if inspect.isgenerator(made) else None
    db = next(sessions) if sessions else made
    try:
        entity_type, entity_id = _entity(request.path_params)
        audit.record(
            db,
            action,
            actor=_actor(db, request),
            method=request.method,
            route=route,
            entity_type=entity_type,
            entity_id=entity_id,
            status_code=status,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    finally:
        if sessions:
            sessions.close()


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def audit_trail(request: Request, call_next):
        response = await call_next(request)
        route_obj = request.scope.get("route")
        route = getattr(route_obj, "path", None)
        if route is None or not route.startswith(API_PREFIX) or route in SKIP_ROUTES:
            return response
        method = request.method
        action = None
        if method in MUTATING:
            short = route[len(API_PREFIX) :]
            action = ACTIONS.get((method, short), f"{method.lower()} {short}")
        elif method == "GET" and route in AUDITED_READS:
            action = AUDITED_READS[route]
        elif response.status_code in (401, 403) and route.startswith(f"{API_PREFIX}/staff"):
            action = "access.denied"
        if action is None:
            return response
        if response.status_code in (401, 403) and method in MUTATING:
            action = f"{action}.denied"
        try:
            await run_in_threadpool(
                _write, request.app, request, route, response.status_code, action
            )
        except Exception:  # never fail the request because of the log, but say so loudly
            logger.exception("Could not write the audit log for %s %s", method, route)
        return response
