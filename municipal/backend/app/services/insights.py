"""Infrastructure insights (API.md §9): accident hotspots, congestion and what to improve,
from the anonymous monthly statistics the police bridge sends (services/bridge.py)."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.models import BridgeStats, Complaint, InsightRecommendation, User, Ward
from app.services import complaints as complaint_service
from app.services import geo

WINDOW_MONTHS = 3  # "14 accidents in 3 months"
MIN_ACCIDENTS = 5  # in the window, before a place gets a recommendation
MANY_ACCIDENTS = 10


def _now() -> datetime:
    return datetime.now(UTC)


def _stats(db: Session) -> list[BridgeStats]:
    return list(db.scalars(select(BridgeStats).order_by(BridgeStats.period)))


def _ward_ids(db: Session) -> dict[int, int]:
    return {number: ward_id for ward_id, number in db.execute(select(Ward.id, Ward.number))}


# --- hotspots & congestion ----------------------------------------------------------------


def hotspots(db: Session, period: str | None = None, ward_id: int | None = None) -> list[dict]:
    """Accidents per place: one month (`period`) or the last three months that have data."""
    records = _stats(db)
    records = [r for r in records if r.period == period] if period else records[-WINDOW_MONTHS:]
    wards = _ward_ids(db)
    places: dict[str, dict] = {}
    for record in records:  # oldest first, so name / position come from the newest month
        for spot in record.accident_hotspots:
            place = places.setdefault(spot["location_id"], {"accidents": 0, "months": 0, "peak": 0})
            hit = geo.locate(spot["lat"], spot["lng"])
            place.update(
                location_id=spot["location_id"],
                name=spot["name"],
                lat=spot["lat"],
                lng=spot["lng"],
                ward_id=wards.get(hit.number) if hit else None,
            )
            place["accidents"] += spot["accidents"]
            place["months"] += 1
            if spot.get("peak_hours") and spot["accidents"] >= place["peak"]:
                place["peak"], place["peak_hours"] = spot["accidents"], spot["peak_hours"]
    items = [
        {
            "location_id": p["location_id"],
            "name": p["name"],
            "lat": p["lat"],
            "lng": p["lng"],
            "ward_id": p["ward_id"],
            "accidents": p["accidents"],
            "months": p["months"],
            "peak_hours": p.get("peak_hours"),
        }
        for p in places.values()
        if ward_id is None or p["ward_id"] == ward_id
    ]
    return sorted(items, key=lambda h: (-h["accidents"], h["name"]))


def congestion(db: Session, period: str | None = None) -> list[dict]:
    """Slow roads in one month (default: the latest month with data), slowest first."""
    records = _stats(db)
    record = next((r for r in records if r.period == period), None) if period else None
    if period is None and records:
        record = records[-1]
    return sorted(record.congestion, key=lambda c: c["avg_speed_kmph"]) if record else []


# --- recommendations ----------------------------------------------------------------------


def _actions(spot: dict) -> list[str]:
    actions = []
    start = int(spot["peak_hours"].split("-")[0]) if spot.get("peak_hours") else None
    if start is not None and (start >= 18 or start < 6):
        actions.append("street lighting")
    if spot["accidents"] >= MANY_ACCIDENTS:
        actions.append("speed breaker")
    return [*actions, "zebra crossing", "warning signs"]


def _reason(spot: dict) -> str:
    months = "1 month" if spot["months"] == 1 else f"{spot['months']} months"
    reason = f"{spot['accidents']} accidents in {months}"
    if spot.get("peak_hours"):
        start, end = spot["peak_hours"].split("-")
        reason += f", most between {start}:00 and {end}:00"
    return reason


def refresh_recommendations(db: Session) -> None:
    """After new statistics: one open recommendation per hotspot with enough accidents.
    Recommendations already turned into a work order are left alone. Caller commits."""
    existing = {r.location_id: r for r in db.scalars(select(InsightRecommendation))}
    for spot in hotspots(db):
        if spot["accidents"] < MIN_ACCIDENTS:
            continue
        rec = existing.get(spot["location_id"])
        if rec is None:
            rec = InsightRecommendation(location_id=spot["location_id"])
            db.add(rec)
        elif rec.status != "open":
            continue
        rec.title = f"Accident hotspot: {spot['name']}"
        rec.reason = _reason(spot)
        rec.actions = _actions(spot)
        rec.updated_at = _now()
    db.flush()


def _place(db: Session, location_id: str) -> dict | None:
    """Latest known name / position of a place, over all months."""
    for record in reversed(_stats(db)):
        for spot in record.accident_hotspots:
            if spot["location_id"] == location_id:
                hit = geo.locate(spot["lat"], spot["lng"])
                return {**spot, "ward_id": _ward_ids(db).get(hit.number) if hit else None}
    return None


def recommendation_out(db: Session, rec: InsightRecommendation) -> dict:
    place = _place(db, rec.location_id) or {}
    return {
        "id": rec.id,
        "location_id": rec.location_id,
        "title": rec.title,
        "reason": rec.reason,
        "actions": rec.actions,
        "status": rec.status,
        "ward_id": place.get("ward_id"),
        "complaint_id": rec.complaint_id,
    }


def recommendations(db: Session, ward_id: int | None = None) -> list[dict]:
    """Open ones first, then the newest."""
    recs = db.scalars(select(InsightRecommendation).order_by(InsightRecommendation.id.desc()))
    items = [recommendation_out(db, r) for r in recs]
    items = [i for i in items if ward_id is None or i["ward_id"] == ward_id]
    return sorted(items, key=lambda i: i["status"] != "open")


def create_work_order(db: Session, rec: InsightRecommendation, user: User) -> Complaint:
    """Recommendation -> `staff` complaint for the department that does the first action
    (street lighting: electricity, everything else: roads). Caller commits."""
    if rec.status != "open":
        raise APIError(409, "RECOMMENDATION_CLOSED", "This recommendation already has a work order")
    place = _place(db, rec.location_id)
    if place is None or place["ward_id"] is None:
        raise APIError(400, "NO_WORK_ORDER", "This place is outside the city or no longer known")
    category = "streetlight" if rec.actions[:1] == ["street lighting"] else "road_damage"
    complaint = complaint_service.create_complaint(
        db,
        reporter=None,
        category=category,
        lat=place["lat"],
        lng=place["lng"],
        description=f"{rec.title}. {rec.reason}. Suggested: {', '.join(rec.actions)}.",
        address=place["name"],
        source="staff",
    )
    complaint_service.add_event(
        db, complaint, "comment", user, note=f"Work order from infrastructure insight #{rec.id}"
    )
    rec.status = "actioned"
    rec.complaint_id = complaint.id
    rec.actioned_period = _now().strftime("%Y-%m")
    rec.updated_at = _now()
    return complaint


# --- impact -------------------------------------------------------------------------------


def impact(db: Session, location_id: str) -> dict:
    """Accidents per month at one place, and the totals before / after its work order
    (the month of the work order itself counts as neither)."""
    monthly = [
        {"period": record.period, "accidents": spot["accidents"]}
        for record in _stats(db)
        for spot in record.accident_hotspots
        if spot["location_id"] == location_id
    ]
    place = _place(db, location_id)
    if place is None:
        raise APIError(404, "LOCATION_NOT_FOUND", f"No statistics for {location_id}")
    rec = db.scalar(
        select(InsightRecommendation).where(InsightRecommendation.location_id == location_id)
    )
    actioned = rec.actioned_period if rec else None

    def side(months: list[dict]) -> dict:
        return {"months": len(months), "accidents": sum(m["accidents"] for m in months)}

    return {
        "location_id": location_id,
        "name": place["name"],
        "actioned_period": actioned,
        "before": side([m for m in monthly if actioned is None or m["period"] < actioned]),
        "after": side([m for m in monthly if actioned is not None and m["period"] > actioned]),
        "monthly": monthly,
    }
