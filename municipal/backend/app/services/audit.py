"""Tamper-evident audit trail (API.md §6.15, docs/Compliance.md).

Why: the Local Fund Audit Act 1930 lets auditors call for any record, the Right to Public Services
Act 2015 makes officers answerable for delays, and CERT-In's 2022 directions ask for 180 days of
logs kept in India. So every staff action, sign-in and personal-data view is written here once
and never changed. Rows are hash-chained: row n stores sha256(row n-1 hash + row n content).
"""

import csv
import hashlib
import io
import json
import threading
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import AuditLog, User

GENESIS = "0" * 64
# One writer at a time, so two requests never chain onto the same previous row. The PostgreSQL
# advisory lock does the same across worker processes.
_lock = threading.Lock()
_ADVISORY_KEY = 7_211_2026


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _content(row: AuditLog) -> dict:
    return {
        "at": _iso(row.at),
        "actor_id": row.actor_id,
        "actor_role": row.actor_role,
        "actor_name": row.actor_name,
        "action": row.action,
        "method": row.method,
        "route": row.route,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "status_code": row.status_code,
        "ip": row.ip,
        "user_agent": row.user_agent,
        "details": row.details,
    }


def compute_hash(prev_hash: str, row: AuditLog) -> str:
    body = json.dumps(_content(row), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()


def actor_label(user: User | None) -> str | None:
    """Username for staff; a masked phone for citizens (no full personal data in the log)."""
    if user is None:
        return None
    if user.username:
        return user.username
    from app.services.complaints import mask_phone

    return mask_phone(user.phone)


def record(
    db: Session,
    action: str,
    *,
    actor: User | None = None,
    actor_name: str | None = None,
    method: str | None = None,
    route: str | None = None,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    status_code: int | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    details: dict | None = None,
) -> AuditLog:
    """Append one row and commit it (its own transaction, so it is kept even if the request
    failed)."""
    with _lock:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _ADVISORY_KEY})
        last = db.scalar(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1))
        row = AuditLog(
            at=_now(),
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else None,
            actor_name=actor_name or actor_label(actor),
            action=action,
            method=method,
            route=route,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            status_code=status_code,
            ip=(ip or None) and ip[:64],
            user_agent=(user_agent or None) and user_agent[:200],
            details=details,
            prev_hash=last or GENESIS,
        )
        row.hash = compute_hash(row.prev_hash, row)
        db.add(row)
        db.commit()
        return row


def verify(db: Session) -> dict:
    """Walk the whole chain. `ok: false` + `first_bad_id` if any row was changed or removed."""
    prev = GENESIS
    checked = 0
    for row in db.scalars(select(AuditLog).order_by(AuditLog.id)).yield_per(1000):
        if row.prev_hash != prev or compute_hash(prev, row) != row.hash:
            return {"ok": False, "checked": checked, "first_bad_id": row.id}
        prev = row.hash
        checked += 1
    return {"ok": True, "checked": checked, "first_bad_id": None, "last_hash": prev}


def query(
    db: Session,
    *,
    actor: str | None = None,
    action: str | None = None,
    entity_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
):
    stmt = select(AuditLog)
    if actor:
        stmt = stmt.where(AuditLog.actor_name.ilike(f"%{actor}%"))
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if since:
        stmt = stmt.where(AuditLog.at >= since)
    if until:
        stmt = stmt.where(AuditLog.at < until)
    return stmt


def page(db: Session, stmt, page_no: int, page_size: int) -> tuple[list[AuditLog], int]:
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(AuditLog.id.desc()).offset((page_no - 1) * page_size).limit(page_size)
    ).all()
    return list(rows), total


CSV_FIELDS = [
    "id", "at", "actor_id", "actor_role", "actor_name", "action", "method", "route",
    "entity_type", "entity_id", "status_code", "ip", "user_agent", "details", "prev_hash", "hash",
]  # fmt: skip


def to_csv(rows) -> str:
    """CSV for auditors; includes the hashes so they can re-check the chain themselves."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_FIELDS)
    for r in rows:
        writer.writerow([
            r.id, _iso(r.at), r.actor_id, r.actor_role, r.actor_name, r.action, r.method,
            r.route, r.entity_type, r.entity_id, r.status_code, r.ip, r.user_agent,
            json.dumps(r.details, ensure_ascii=False) if r.details else "", r.prev_hash, r.hash,
        ])  # fmt: skip
    return out.getvalue()
