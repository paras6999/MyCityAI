"""Police audit trail: every sign-in, alert decision, evidence request / approval / view, road
closure and bridge message. Append-only and hash-chained (row n stores sha256(row n-1 + row n)),
so any change is detectable with verify()."""

import hashlib
import json
import threading
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, User

GENESIS = "0" * 64
_lock = threading.Lock()


def _content(row: AuditLog) -> str:
    at = row.at if row.at.tzinfo else row.at.replace(tzinfo=UTC)
    data = {
        "at": at.astimezone(UTC).isoformat(timespec="microseconds"),
        "actor_id": row.actor_id,
        "actor_name": row.actor_name,
        "actor_role": row.actor_role,
        "action": row.action,
        "entity": row.entity,
        "details": row.details,
        "ip": row.ip,
    }
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(prev: str, row: AuditLog) -> str:
    return hashlib.sha256((prev + _content(row)).encode()).hexdigest()


def record(
    db: Session,
    action: str,
    *,
    actor: User | None = None,
    actor_name: str | None = None,
    entity: str | None = None,
    details: dict | None = None,
    ip: str | None = None,
    commit: bool = True,
) -> AuditLog:
    with _lock:
        last = db.scalar(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1))
        row = AuditLog(
            at=datetime.now(UTC),
            actor_id=actor.id if actor else None,
            actor_name=actor.username if actor else actor_name,
            actor_role=actor.role if actor else None,
            action=action,
            entity=entity,
            details=details,
            ip=ip,
            prev_hash=last or GENESIS,
        )
        row.hash = _hash(row.prev_hash, row)
        db.add(row)
        if commit:
            db.commit()
        else:
            db.flush()
        return row


def verify(db: Session) -> dict:
    prev, checked = GENESIS, 0
    for row in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        if row.prev_hash != prev or _hash(prev, row) != row.hash:
            return {"ok": False, "checked": checked, "first_bad_id": row.id}
        prev, checked = row.hash, checked + 1
    return {"ok": True, "checked": checked, "first_bad_id": None}
