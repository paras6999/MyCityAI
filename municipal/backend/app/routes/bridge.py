"""Bridge API (API.md §11): called only by the police backend, never by a browser or app."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import APIError
from app.models import Announcement, Complaint
from app.routes.announcements import _published
from app.schemas.bridge import BridgeEventIn, BridgeStatsIn, EventAccepted, StatsAccepted
from app.services import bridge as service
from app.services import complaints as complaint_service
from app.services import insights
from app.services.realtime import hub

router = APIRouter(prefix="/bridge", tags=["bridge"])
DB = Annotated[Session, Depends(get_db)]
BridgeHeader = Annotated[str | None, Header()]


async def _signed[T: BaseModel](
    request: Request, model: type[T], key: str | None, signature: str | None, timestamp: str | None
) -> T:
    """Check the signature over the raw body first, then the strict schema."""
    body = await request.body()
    service.verify(body, key, signature, timestamp)
    try:
        return model.model_validate_json(body)
    except ValidationError as exc:
        details = [
            {"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()
        ]
        raise APIError(400, "VALIDATION_ERROR", "Invalid bridge payload", details) from exc


@router.post("/events", status_code=202, response_model=EventAccepted)
async def receive_event(
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: DB,
    x_bridge_key: BridgeHeader = None,
    x_bridge_signature: BridgeHeader = None,
    x_bridge_timestamp: BridgeHeader = None,
):
    """road_closure -> emergency announcement · road_reopened -> ends it ·
    infra_issue -> complaint with source "police_bridge"."""
    event = await _signed(
        request, BridgeEventIn, x_bridge_key, x_bridge_signature, x_bridge_timestamp
    )
    record, created = service.handle_event(db, event)
    if not created:
        response.status_code = 200  # same event_id again: nothing changes
        return EventAccepted(event_id=record.event_id)
    db.commit()
    if record.announcement_id and event.type == "road_closure":
        _published(db, db.get(Announcement, record.announcement_id), background)
    if record.complaint_id:
        complaint = db.get(Complaint, record.complaint_id)
        hub.publish(
            "complaint.created",
            complaint_service.to_staff_out(complaint).model_dump(mode="json"),
            department=complaint.department,
            ward_id=complaint.ward_id,
        )
    return EventAccepted(event_id=record.event_id)


@router.post("/stats", status_code=202, response_model=StatsAccepted)
async def receive_stats(
    request: Request,
    db: DB,
    x_bridge_key: BridgeHeader = None,
    x_bridge_signature: BridgeHeader = None,
    x_bridge_timestamp: BridgeHeader = None,
):
    """Monthly accident hotspots and congestion (aggregated, anonymous)."""
    stats = await _signed(
        request, BridgeStatsIn, x_bridge_key, x_bridge_signature, x_bridge_timestamp
    )
    service.store_stats(db, stats)
    insights.refresh_recommendations(db)
    db.commit()
    return StatsAccepted()
