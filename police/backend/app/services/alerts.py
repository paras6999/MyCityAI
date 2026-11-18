"""Alerts: created by the camera threads (text only), handled by the control room."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.errors import APIError
from app.models import Alert, Camera, RoadClosure, User
from app.schemas import alert_out
from app.services import audit, bridge
from app.services.analytics import Frame
from app.services.evidence import holds
from app.services.realtime import hub

logger = logging.getLogger(__name__)
ACTIONS = {"acknowledge": "acknowledged", "dispatch": "dispatched", "dismiss": "dismissed"}
# session factory used by the camera threads (tests replace it)
session_factory = SessionLocal


def on_camera_alert(camera_id: str, kind: str, confidence: float, details: dict,
                    frames: list[Frame], simulated: bool) -> Alert:  # fmt: skip
    """Called from a camera thread: store the text alert, keep its frames in RAM, tell the room."""
    with session_factory() as db:
        alert = Alert(camera_id=camera_id, type=kind, confidence=confidence, details=details,
                      simulated=simulated)  # fmt: skip
        db.add(alert)
        db.commit()
        db.refresh(alert)
        if frames:
            holds.put(alert.id, frames)
        out = alert_out(alert)
    hub.publish("alert.created", out.model_dump(mode="json"))
    logger.info("Alert %s %s at %s (%.2f)%s", alert.id, kind, camera_id, confidence,
                " [simulated]" if simulated else "")  # fmt: skip
    return alert


def act(db: Session, alert: Alert, user: User, action: str, note: str | None) -> Alert:
    if action not in ACTIONS:
        raise APIError(400, "VALIDATION_ERROR", f"action must be one of {list(ACTIONS)}")
    if alert.status == "dismissed":
        raise APIError(409, "ALERT_CLOSED", "This alert was dismissed")
    alert.status = ACTIONS[action]
    alert.note = note or alert.note
    alert.handled_by_id = user.id
    alert.updated_at = datetime.now(UTC)
    if action == "dismiss" and alert.evidence == "none":
        holds.drop(alert.id)  # nothing will be requested: forget the video now
    audit.record(db, f"alert.{action}", actor=user, entity=f"alert:{alert.id}",
                 details={"note": note}, commit=False)  # fmt: skip
    db.commit()
    hub.publish("alert.updated", alert_out(alert).model_dump(mode="json"))
    return alert


def close_road(db: Session, user: User, *, camera: Camera, alert: Alert | None, reason: str,
               hours: float, diversion: str | None) -> RoadClosure:  # fmt: skip
    now = datetime.now(UTC)
    until = now + timedelta(hours=hours)
    event_id = bridge.new_event_id("pol-close")
    closure = RoadClosure(
        event_id=event_id, alert_id=alert.id if alert else None, area=camera.name,
        lat=camera.lat, lng=camera.lng, reason=reason, until=until, diversion=diversion,
        created_by_id=user.id,
    )  # fmt: skip
    db.add(closure)
    db.flush()
    audit.record(db, "road.close", actor=user, entity=f"closure:{closure.id}",
                 details={"area": camera.name, "reason": reason, "alert_id": closure.alert_id},
                 commit=False)  # fmt: skip
    if alert is not None and alert.status == "new":
        alert.status = "dispatched"
        alert.handled_by_id = user.id
    payload = bridge.road_closure(event_id, now, bridge.location(camera.lat, camera.lng, camera.name),
                                  reason, until, diversion)  # fmt: skip
    msg = bridge.send(db, "event", event_id, payload, user)
    closure.bridge_status = "sent" if msg.ok else "failed"
    db.commit()
    return closure


def reopen_road(db: Session, user: User, closure: RoadClosure) -> RoadClosure:
    if closure.status != "active":
        raise APIError(409, "ALREADY_REOPENED", "This road is already open")
    now = datetime.now(UTC)
    closure.status = "reopened"
    closure.reopened_at = now
    audit.record(db, "road.reopen", actor=user, entity=f"closure:{closure.id}", commit=False)
    event_id = bridge.new_event_id("pol-open")
    payload = bridge.road_reopened(event_id, now, bridge.location(closure.lat, closure.lng, closure.area),
                                   closure.event_id)  # fmt: skip
    msg = bridge.send(db, "event", event_id, payload, user)
    closure.bridge_status = "sent" if msg.ok else "failed"
    db.commit()
    return closure
