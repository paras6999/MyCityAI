"""One-way bridge to the municipal system (API.md §11, shared/bridge-schema/).

The anonymizer builds every message field by field from an allow-list: place, time, type and
counts only. No image, video, face, number plate, person or camera feed can be put in, because
there is no field for it. Messages are signed (HMAC-SHA256 of the raw body, key + timestamp
headers) and every attempt is stored in `bridge_messages` and the audit trail.
"""

import hashlib
import hmac
import json
import logging
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.models import Alert, BridgeMessage, Camera, User
from app.services import audit

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
CLOSURE_REASONS = ("accident", "event", "construction", "flooding", "other")
ISSUES = ("waterlogging", "fallen_tree", "broken_signal", "pothole", "road_damage")


def _text(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    clean = " ".join(str(value).split())[:limit]
    return clean or None


def location(lat: float, lng: float, area: str | None) -> dict:
    loc = {"lat": round(float(lat), 6), "lng": round(float(lng), 6)}
    if area:
        loc["area"] = _text(area, 120)
    return loc


def road_closure(event_id: str, at: datetime, loc: dict, reason: str, until: datetime | None,
                 diversion: str | None) -> dict:  # fmt: skip
    if reason not in CLOSURE_REASONS:
        raise APIError(400, "VALIDATION_ERROR", f"reason must be one of {CLOSURE_REASONS}")
    details = {"reason": reason}
    if until:
        details["until"] = until.astimezone(IST).isoformat()
    if diversion:
        details["diversion"] = _text(diversion, 200)
    return {"event_id": event_id, "type": "road_closure", "occurred_at": at.astimezone(IST).isoformat(),
            "location": loc, "details": details}  # fmt: skip


def road_reopened(event_id: str, at: datetime, loc: dict, related: str) -> dict:
    return {"event_id": event_id, "type": "road_reopened", "occurred_at": at.astimezone(IST).isoformat(),
            "location": loc, "details": {"related_event_id": related}}  # fmt: skip


def infra_issue(event_id: str, at: datetime, loc: dict, issue: str) -> dict:
    if issue not in ISSUES:
        raise APIError(400, "VALIDATION_ERROR", f"issue must be one of {ISSUES}")
    return {"event_id": event_id, "type": "infra_issue", "occurred_at": at.astimezone(IST).isoformat(),
            "location": loc, "details": {"issue": issue}}  # fmt: skip


def new_event_id(prefix: str = "pol") -> str:
    return f"{prefix}-{datetime.now(IST):%Y%m%d-%H%M%S}-{int(time.time() * 1000) % 1000:03d}"


def _post(path: str, payload: dict) -> tuple[int | None, str | None]:
    settings = get_settings()
    body = json.dumps(payload, separators=(",", ":")).encode()
    key = settings.bridge_secret
    headers = {
        "Content-Type": "application/json",
        "X-Bridge-Key": key,
        "X-Bridge-Signature": "sha256=" + hmac.new(key.encode(), body, hashlib.sha256).hexdigest(),
        "X-Bridge-Timestamp": str(int(time.time())),
    }
    try:
        r = httpx.post(f"{settings.municipal_bridge_url}/{path}", content=body, headers=headers,
                       timeout=15)  # fmt: skip
    except httpx.HTTPError as exc:
        return None, f"municipal system unreachable: {exc.__class__.__name__}"
    if r.status_code >= 400:
        return r.status_code, r.text[:300]
    return r.status_code, None


def send(db: Session, kind: str, ref: str, payload: dict, user: User | None) -> BridgeMessage:
    status, error = _post("events" if kind == "event" else "stats", payload)
    msg = BridgeMessage(kind=kind, ref=ref, payload=payload, status_code=status,
                        ok=error is None, error=error, sent_by_id=user.id if user else None)  # fmt: skip
    db.add(msg)
    db.flush()
    audit.record(db, f"bridge.{kind}", actor=user, actor_name=None if user else "system",
                 entity=ref, details={"ok": msg.ok, "status": status, "type": payload.get("type")},
                 commit=False)  # fmt: skip
    db.commit()
    return msg


# --- monthly statistics (§11.2) ----------------------------------------------------------


def _peak_window(hours: Counter, width: int = 2) -> str | None:
    if not hours:
        return None
    best = max(range(24), key=lambda h: sum(hours[(h + i) % 24] for i in range(width)))
    return f"{best:02d}-{(best + width) % 24:02d}"


def monthly_stats(db: Session, period: str, include_simulated: bool = False) -> dict:
    """Anonymous counts per camera location for one month: accidents and congestion."""
    try:
        start = datetime.strptime(period, "%Y-%m").replace(tzinfo=IST)
    except ValueError as exc:
        raise APIError(400, "VALIDATION_ERROR", "period must look like 2026-11") from exc
    end = (start + timedelta(days=32)).replace(day=1)
    stmt = select(Alert).where(Alert.created_at >= start, Alert.created_at < end)
    if not include_simulated:
        stmt = stmt.where(Alert.simulated.is_(False))
    stmt = stmt.where(Alert.camera_id != "DEMO")  # uploaded test videos are not real places
    alerts = list(db.scalars(stmt))
    cams = {c.id: c for c in db.scalars(select(Camera))}
    accident_hours: dict[str, Counter] = defaultdict(Counter)
    jam_hours: dict[str, Counter] = defaultdict(Counter)
    speeds: dict[str, list[float]] = defaultdict(list)
    for a in alerts:
        if a.status == "dismissed":  # false alarms are not statistics
            continue
        hour = (
            (a.created_at if a.created_at.tzinfo else a.created_at.replace(tzinfo=UTC)).astimezone(IST).hour
        )
        if a.type == "accident":
            accident_hours[a.camera_id][hour] += 1
        elif a.type == "congestion":
            jam_hours[a.camera_id][hour] += 1
            if a.details and a.details.get("est_speed_kmph") is not None:
                speeds[a.camera_id].append(a.details["est_speed_kmph"])
    hotspots = [
        {
            "location_id": cam_id.lower(),
            "name": cams[cam_id].name,
            "lat": round(cams[cam_id].lat, 6),
            "lng": round(cams[cam_id].lng, 6),
            "accidents": sum(hours.values()),
            "peak_hours": _peak_window(hours),
        }
        for cam_id, hours in accident_hours.items()
        if cam_id in cams
    ]
    congestion = [
        {
            "road": cams[cam_id].name,
            "peak_windows": [w for w in [_peak_window(hours)] if w],
            # estimated from video (uncalibrated); roads without a measurement are left out
            "avg_speed_kmph": round(sum(speeds[cam_id]) / len(speeds[cam_id]), 1),
        }
        for cam_id, hours in jam_hours.items()
        if cam_id in cams and speeds[cam_id]
    ]
    return {"period": period, "accident_hotspots": hotspots, "congestion": congestion}
