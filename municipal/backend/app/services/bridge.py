"""Police → Municipal bridge (API.md §11): check the caller, then turn text-only events into
announcements and complaints. One-way: nothing here returns police data."""

import hashlib
import hmac
import time
from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.duplicates import distance_m
from app.agents.fallback import DEFAULT_SEVERITY
from app.agents.priority import compute_priority
from app.core.config import get_settings
from app.core.errors import APIError
from app.models import Announcement, BridgeEvent, BridgeStats, Complaint, Ward
from app.schemas.announcement import _Targeting
from app.schemas.bridge import BridgeEventIn, BridgeStatsIn
from app.services import announcements, geo
from app.services import complaints as complaint_service

IST = timezone(timedelta(hours=5, minutes=30))
SAME_PLACE_M = 300  # a "road reopened" without related_event_id ends the closure this close

# infra_issue.issue -> our complaint category (shared/constants.json). A broken traffic signal
# has no category of its own; it goes to the electricity department as a street-light fault.
ISSUE_CATEGORY = {
    "waterlogging": "waterlogging",
    "fallen_tree": "fallen_tree",
    "pothole": "pothole",
    "road_damage": "road_damage",
    "broken_signal": "streetlight",
}
ISSUE_TEXT = {
    "waterlogging": "Waterlogging on the road",
    "fallen_tree": "Fallen tree blocking the road",
    "pothole": "Pothole",
    "road_damage": "Road damage",
    "broken_signal": "Broken traffic signal",
}
REASON = {
    "en": {"accident": "an accident", "event": "an event", "construction": "construction work",
           "flooding": "flooding", "other": None},
    "mr": {"accident": "अपघात", "event": "कार्यक्रम", "construction": "बांधकाम",
           "flooding": "पाणी साचणे", "other": None},
    "hi": {"accident": "दुर्घटना", "event": "कार्यक्रम", "construction": "निर्माण कार्य",
           "flooding": "जलभराव", "other": None},
}  # fmt: skip


def _now() -> datetime:
    return datetime.now(UTC)


# --- who is calling ------------------------------------------------------------------


def verify(body: bytes, key: str | None, signature: str | None, timestamp: str | None) -> None:
    """X-Bridge-Key, X-Bridge-Signature (sha256=HMAC of the raw body) and a fresh
    X-Bridge-Timestamp (Unix seconds). Any failure -> 401 without saying which part."""
    settings = get_settings()
    secret = settings.bridge_api_key.encode()
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    try:
        fresh = abs(time.time() - float(timestamp or "")) <= settings.bridge_max_skew_seconds
    except ValueError:
        fresh = False
    ok = (
        key is not None
        and signature is not None
        and hmac.compare_digest(key.encode(), secret)
        and hmac.compare_digest(signature.encode(), expected.encode())
        and fresh
    )
    if not ok:
        raise APIError(
            401, "INVALID_BRIDGE_SIGNATURE", "Bridge key, signature or timestamp invalid"
        )


# --- events --------------------------------------------------------------------------


def _wards(db: Session, event: BridgeEventIn) -> list[int]:
    """Ward ids the event is about: the ones the police named, else the ward of the location."""
    if event.affected_ward_ids:
        known = set(db.scalars(select(Ward.id).where(Ward.id.in_(event.affected_ward_ids))))
        unknown = sorted(set(event.affected_ward_ids) - known)
        if unknown:
            raise APIError(400, "VALIDATION_ERROR", f"Unknown ward ids: {unknown}")
        return sorted(known)
    ward_id, _ = complaint_service.ward_at(db, event.location.lat, event.location.lng)
    return [ward_id] if ward_id else []


def _closure_text(event: BridgeEventIn) -> tuple[dict, dict]:
    area = event.location.area or "this area"
    until = None
    if event.details.until:
        until = event.details.until.astimezone(IST).strftime("%I:%M %p").lstrip("0")
    diversion = event.details.diversion
    reason = event.details.reason or "other"
    title = {"en": f"Road closed: {area}", "mr": f"रस्ता बंद: {area}", "hi": f"सड़क बंद: {area}"}

    en = f"Police notice: the road at {area} is closed"
    en += f" due to {REASON['en'][reason]}" if REASON["en"][reason] else ""
    en += f" until {until}." if until else "."
    en += f" {diversion}" if diversion else ""

    mr = f"पोलीस सूचना: {area} येथील रस्ता बंद आहे"
    mr += f" (कारण: {REASON['mr'][reason]})" if REASON["mr"][reason] else ""
    mr += f", {until} पर्यंत." if until else "."
    mr += f" पर्यायी मार्ग: {diversion}" if diversion else ""

    hi = f"पुलिस सूचना: {area} पर सड़क बंद है"
    hi += f" (कारण: {REASON['hi'][reason]})" if REASON["hi"][reason] else ""
    hi += f", {until} तक." if until else "."
    hi += f" वैकल्पिक मार्ग: {diversion}" if diversion else ""
    return title, {"en": en, "mr": mr, "hi": hi}


def _close_road(db: Session, event: BridgeEventIn) -> Announcement:
    wards = _wards(db, event)
    until = event.details.until
    target = _Targeting(
        priority="emergency",
        ward_ids=wards,
        city_wide=not wards,  # location outside every ward: tell everyone
        valid_until=until if until and until > _now() else None,
    )
    title, message = _closure_text(event)
    return announcements.create(db, None, target, title, message, source="police_bridge")


def _reopen_road(db: Session, event: BridgeEventIn) -> Announcement | None:
    """End the closure announcement: the one named by related_event_id, else the nearest
    active closure around the same place."""
    closures = select(BridgeEvent).where(
        BridgeEvent.type == "road_closure", BridgeEvent.announcement_id.is_not(None)
    )
    related = event.details.related_event_id
    if related:
        candidates = list(db.scalars(closures.where(BridgeEvent.event_id == related)))
    else:
        here = event.location
        candidates = []
        for closure in db.scalars(closures.order_by(BridgeEvent.id.desc())):
            there = closure.payload["location"]
            if distance_m(here.lat, here.lng, there["lat"], there["lng"]) <= SAME_PLACE_M:
                candidates.append(closure)
    for closure in candidates:
        announcement = db.get(Announcement, closure.announcement_id)
        if announcement is not None and announcements.is_active(announcement):
            announcement.valid_until = _now()
            return announcement
    return None


def _report_issue(db: Session, event: BridgeEventIn) -> Complaint:
    issue = event.details.issue
    if issue is None:
        raise APIError(400, "VALIDATION_ERROR", "infra_issue needs details.issue")
    if geo.locate(event.location.lat, event.location.lng) is None:
        raise APIError(400, "OUTSIDE_CITY_LIMITS", "This location is outside the city limits")
    category = ISSUE_CATEGORY[issue]
    severity = DEFAULT_SEVERITY.get(category, 50)
    summary = f"{ISSUE_TEXT[issue]} reported by the police control room"
    return complaint_service.create_complaint(
        db,
        reporter=None,
        category=category,
        lat=event.location.lat,
        lng=event.location.lng,
        description=summary,
        address=event.location.area,
        source="police_bridge",
        created_at=_now(),
        priority=compute_priority(severity=severity),
        # no "model": the complaint's source already says where it came from (API.md §3.4)
        ai={"summary": summary, "severity": severity},
    )


def handle_event(db: Session, event: BridgeEventIn) -> tuple[BridgeEvent, bool]:
    """Apply one event. Returns (record, created); a repeated event_id changes nothing.
    Caller commits."""
    existing = db.scalar(select(BridgeEvent).where(BridgeEvent.event_id == event.event_id))
    if existing is not None:
        return existing, False
    record = BridgeEvent(
        event_id=event.event_id,
        type=event.type,
        occurred_at=event.occurred_at,
        payload=event.model_dump(mode="json", exclude_none=True),
    )
    if event.type == "road_closure":
        record.announcement_id = _close_road(db, event).id
    elif event.type == "road_reopened":
        ended = _reopen_road(db, event)
        record.announcement_id = ended.id if ended else None
    else:
        record.complaint_id = _report_issue(db, event).id
    db.add(record)
    db.flush()
    return record, True


# --- statistics ----------------------------------------------------------------------


def store_stats(db: Session, stats: BridgeStatsIn) -> BridgeStats:
    """Keep the latest numbers per month (a resend replaces them). Caller commits."""
    record = db.scalar(select(BridgeStats).where(BridgeStats.period == stats.period))
    if record is None:
        record = BridgeStats(period=stats.period)
        db.add(record)
    record.accident_hotspots = [h.model_dump(exclude_none=True) for h in stats.accident_hotspots]
    record.congestion = [c.model_dump() for c in stats.congestion]
    record.received_at = _now()
    db.flush()
    return record
