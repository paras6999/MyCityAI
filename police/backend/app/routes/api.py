"""Police control-room API (API.md §12). Base /api/v1, used only by police/dashboard."""

import asyncio
import os
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import APIError
from app.core.security import (
    Admin,
    CurrentUser,
    Staff,
    Supervisor,
    create_token,
    user_from_token,
    verify_password,
)
from app.models import (
    Alert,
    AuditLog,
    BridgeMessage,
    Camera,
    EvidenceClip,
    EvidenceRequest,
    RoadClosure,
    User,
)
from app.schemas import (
    AlertAction,
    AuditOut,
    BridgeMessageOut,
    CameraOut,
    ClipOut,
    CloseRoadIn,
    ClosureOut,
    DecisionIn,
    EvidenceRequestIn,
    EvidenceRequestOut,
    InfraIssueIn,
    LoginIn,
    SimulateIn,
    StatsIn,
    TokenOut,
    UserOut,
    alert_out,
    request_out,
)
from app.services import alerts as alert_service
from app.services import audit, bridge, evidence
from app.services.analytics import DEMO_ID, cameras
from app.services.realtime import hub

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _get(db: Session, model, key, what: str):
    row = db.get(model, key)
    if row is None:
        raise APIError(404, "NOT_FOUND", f"{what} {key} not found")
    return row


# --- auth --------------------------------------------------------------------------------


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: DB, request: Request):
    settings = get_settings()
    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.username == body.username))
    ip = _ip(request)
    if user and user.is_active and user.locked_until:
        locked = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=UTC)
        if locked > now:
            audit.record(db, "login.locked", actor=user, ip=ip)
            raise APIError(423, "ACCOUNT_LOCKED", "Too many wrong passwords. Try again later.")
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        if user is not None and user.is_active:
            user.failed_logins += 1
            if user.failed_logins >= settings.login_max_failures:
                user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                user.failed_logins = 0
            db.commit()
        audit.record(db, "login.failed", actor_name=body.username[:60], ip=ip)
        raise APIError(401, "INVALID_CREDENTIALS", "Wrong username or password")
    user.failed_logins, user.locked_until = 0, None
    db.commit()
    audit.record(db, "login.success", actor=user, ip=ip)
    return TokenOut(access_token=create_token(user), user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


# --- cameras -----------------------------------------------------------------------------


def _camera_out(cam: Camera) -> CameraOut:
    worker = cameras.get(cam.id)
    obs = worker.observation if worker else None
    return CameraOut(
        id=cam.id, name=cam.name, lat=cam.lat, lng=cam.lng,
        online=bool(worker and worker.online and worker.latest),
        vehicles=obs.vehicles if obs else None, people=obs.people if obs else None,
        est_speed_kmph=round(obs.speed_kmph, 1) if obs and obs.speed_kmph is not None else None,
        stream_path=f"/api/v1/cameras/{cam.id}/stream",
    )  # fmt: skip


@router.get("/cameras", response_model=dict)
def list_cameras(db: DB, user: Staff):
    rows = db.scalars(select(Camera).where(Camera.enabled.is_(True)).order_by(Camera.id))
    return {"items": [_camera_out(c) for c in rows]}


VIDEO_TYPES = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v")


@router.post("/cameras/demo", status_code=201, response_model=CameraOut)
def upload_demo_video(db: DB, user: Supervisor, request: Request, video: Annotated[UploadFile, File()]):
    """'Test with your own video': analyse an uploaded clip live as camera DEMO (one at a time).
    Kept only for the demo; Remove deletes it. Its alerts are left out of municipal statistics."""
    import shutil
    import uuid

    import cv2

    from app.core.config import CameraConfig
    from app.services.alerts import on_camera_alert

    settings = get_settings()
    ext = os.path.splitext(video.filename or "")[1].lower()
    if ext not in VIDEO_TYPES:
        raise APIError(400, "VALIDATION_ERROR", f"Upload a video file ({', '.join(VIDEO_TYPES)})")
    folder = settings.path(settings.demo_dir)
    folder.mkdir(parents=True, exist_ok=True)
    cameras.stop_demo()
    for old_file in folder.glob("demo-*"):
        old_file.unlink(missing_ok=True)
    target = folder / f"demo-{uuid.uuid4().hex[:8]}{ext}"
    limit = settings.demo_max_mb * 1024 * 1024
    with target.open("wb") as out:
        shutil.copyfileobj(video.file, out, 1024 * 1024)
    if target.stat().st_size > limit:
        target.unlink(missing_ok=True)
        raise APIError(413, "FILE_TOO_LARGE", f"Videos up to {settings.demo_max_mb} MB")
    cap = cv2.VideoCapture(str(target))
    ok, _ = cap.read()
    cap.release()
    if not ok:
        target.unlink(missing_ok=True)
        raise APIError(400, "VALIDATION_ERROR", "This file could not be read as a video")
    first = settings.camera_list[0] if settings.camera_list else None
    lat, lng = (first.lat, first.lng) if first else (16.5776, 74.3160)
    row = db.get(Camera, DEMO_ID)
    if row is None:
        row = Camera(id=DEMO_ID, name="Uploaded demo video", lat=lat, lng=lng)
        db.add(row)
    row.enabled = True
    size_mb = round(target.stat().st_size / 1024 / 1024, 1)
    audit.record(db, "camera.demo_upload", actor=user, entity=f"camera:{DEMO_ID}",
                 details={"size_mb": size_mb}, ip=_ip(request), commit=False)  # fmt: skip
    db.commit()
    cameras.start_demo(CameraConfig(DEMO_ID, row.name, row.lat, row.lng, str(target)), on_camera_alert)
    return _camera_out(row)


@router.delete("/cameras/demo", status_code=204)
def remove_demo_video(db: DB, user: Supervisor, request: Request):
    """Stop the demo camera and delete the uploaded file."""
    settings = get_settings()
    cameras.stop_demo()
    for old_file in settings.path(settings.demo_dir).glob("demo-*"):
        old_file.unlink(missing_ok=True)
    row = db.get(Camera, DEMO_ID)
    if row is not None:
        row.enabled = False
    audit.record(db, "camera.demo_remove", actor=user, entity=f"camera:{DEMO_ID}", ip=_ip(request),
                 commit=False)  # fmt: skip
    db.commit()
    return Response(status_code=204)


@router.get("/cameras/{camera_id}/stream")
async def camera_stream(camera_id: str, token: str, db: DB):
    """Live view (MJPEG) for the dashboard <img>. Relayed from RAM, never recorded.
    `token` in the query because an <img> cannot send headers."""
    user_from_token(db, token)
    worker = cameras.get(camera_id)
    if worker is None:
        raise APIError(404, "NOT_FOUND", f"Camera {camera_id} not found")

    async def frames():
        last = None
        while True:
            worker.viewed_at = time.time()  # someone is watching: send smooth video
            shot = worker.latest
            if shot is not None and shot is not last:
                last = shot
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + shot.jpeg + b"\r\n"
            await asyncio.sleep(0.1)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})  # fmt: skip


# --- alerts ------------------------------------------------------------------------------


@router.get("/alerts", response_model=dict)
def list_alerts(
    db: DB, user: Staff, status: str | None = None, type: str | None = None,
    camera_id: str | None = None, page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 30,
):  # fmt: skip
    stmt = select(Alert)
    if status:
        stmt = stmt.where(Alert.status.in_(status.split(",")))
    if type:
        stmt = stmt.where(Alert.type == type)
    if camera_id:
        stmt = stmt.where(Alert.camera_id == camera_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Alert.id.desc()).offset((page - 1) * page_size).limit(page_size))
    return {
        "items": [alert_out(a) for a in rows],
        "page": page,
        "page_size": page_size,
        "total": total,
    }


@router.get("/alerts/{alert_id}")
def get_alert(alert_id: int, db: DB, user: Staff):
    return alert_out(_get(db, Alert, alert_id, "Alert"))


@router.patch("/alerts/{alert_id}")
def update_alert(alert_id: int, body: AlertAction, db: DB, user: Staff):
    alert = _get(db, Alert, alert_id, "Alert")
    return alert_out(alert_service.act(db, alert, user, body.action, body.note))


@router.post("/alerts/simulate", status_code=201)
def simulate_alert(body: SimulateIn, db: DB, user: Supervisor):
    """Demo / drill: raise an alert from a camera's current view, marked `simulated`."""
    _get(db, Camera, body.camera_id, "Camera")
    worker = cameras.get(body.camera_id)
    if worker is not None:
        frames, obs = worker.snapshot(), worker.observation
        details = {"vehicles": obs.vehicles, "people": obs.people} if obs else {}
    else:
        frames, details = [], {}
    alert = alert_service.on_camera_alert(body.camera_id, body.type, 0.9, details, frames, True)
    audit.record(db, "alert.simulate", actor=user, entity=f"alert:{alert.id}",
                 details={"type": body.type, "camera": body.camera_id})  # fmt: skip
    return alert_out(_get(db, Alert, alert.id, "Alert"))


@router.post("/alerts/{alert_id}/evidence-request", status_code=201, response_model=EvidenceRequestOut)
def request_evidence(alert_id: int, body: EvidenceRequestIn, db: DB, user: Staff):
    alert = _get(db, Alert, alert_id, "Alert")
    req = evidence.request_clip(db, alert, user, body.reason.strip())
    hub.publish("evidence.requested", {"id": req.id, "alert_id": alert.id})
    return request_out(req)


@router.post("/alerts/{alert_id}/close-road", status_code=201, response_model=ClosureOut)
def close_road_from_alert(alert_id: int, body: CloseRoadIn, db: DB, user: Supervisor):
    alert = _get(db, Alert, alert_id, "Alert")
    camera = _get(db, Camera, body.camera_id or alert.camera_id, "Camera")
    closure = alert_service.close_road(db, user, camera=camera, alert=alert, reason=body.reason,
                                       hours=body.hours, diversion=body.diversion)  # fmt: skip
    hub.publish("road.closed", ClosureOut.model_validate(closure).model_dump(mode="json"))
    return closure


# --- evidence ----------------------------------------------------------------------------


@router.get("/evidence-requests", response_model=dict)
def list_requests(db: DB, user: Staff, status: str | None = None):
    stmt = select(EvidenceRequest).order_by(EvidenceRequest.id.desc()).limit(100)
    if status:
        stmt = stmt.where(EvidenceRequest.status == status)
    return {"items": [request_out(r, with_alert=True) for r in db.scalars(stmt)]}


@router.post("/evidence-requests/{request_id}/approve")
def approve(request_id: int, body: DecisionIn, db: DB, user: Supervisor):
    req = _get(db, EvidenceRequest, request_id, "Evidence request")
    clip = evidence.decide(db, req, user, True, body.note)
    return ClipOut.model_validate(clip)


@router.post("/evidence-requests/{request_id}/reject", response_model=EvidenceRequestOut)
def reject(request_id: int, body: DecisionIn, db: DB, user: Supervisor):
    req = _get(db, EvidenceRequest, request_id, "Evidence request")
    evidence.decide(db, req, user, False, body.note)
    return request_out(req)


@router.get("/evidence", response_model=dict)
def list_clips(db: DB, user: Supervisor):
    rows = db.scalars(select(EvidenceClip).order_by(EvidenceClip.id.desc()).limit(100))
    return {"items": [ClipOut.model_validate(c) for c in rows]}


@router.get("/evidence/{clip_id}")
def view_clip(clip_id: int, db: DB, user: Supervisor, request: Request):
    """Decrypted for viewing only; every view is in the audit trail."""
    clip = _get(db, EvidenceClip, clip_id, "Clip")
    data = evidence.read_clip(db, clip, user, _ip(request))
    headers = {
        "Cache-Control": "no-store",
        "Content-Disposition": f'inline; filename="evidence-{clip.id}.mp4"',
    }
    return Response(data, media_type="video/mp4", headers=headers)


# --- roads & municipal bridge ---------------------------------------------------------------


@router.get("/road-closures", response_model=dict)
def list_closures(db: DB, user: Staff):
    rows = db.scalars(select(RoadClosure).order_by(RoadClosure.id.desc()).limit(100))
    return {"items": [ClosureOut.model_validate(c) for c in rows]}


@router.post("/road-closures/{closure_id}/reopen", response_model=ClosureOut)
def reopen(closure_id: int, db: DB, user: Supervisor):
    closure = alert_service.reopen_road(db, user, _get(db, RoadClosure, closure_id, "Closure"))
    hub.publish("road.reopened", ClosureOut.model_validate(closure).model_dump(mode="json"))
    return closure


@router.post("/infra-issues", status_code=201, response_model=BridgeMessageOut)
def report_infra_issue(body: InfraIssueIn, db: DB, user: Staff):
    """E.g. a broken signal seen on camera -> a complaint in the municipal system."""
    cam = _get(db, Camera, body.camera_id, "Camera")
    event_id = bridge.new_event_id("pol-issue")
    payload = bridge.infra_issue(event_id, datetime.now(UTC), bridge.location(cam.lat, cam.lng, cam.name),
                                 body.issue)  # fmt: skip
    return bridge.send(db, "event", event_id, payload, user)


@router.get("/bridge/messages", response_model=dict)
def bridge_messages(db: DB, user: Supervisor):
    rows = db.scalars(select(BridgeMessage).order_by(BridgeMessage.id.desc()).limit(100))
    return {"items": [BridgeMessageOut.model_validate(m) for m in rows]}


@router.get("/bridge/stats-preview")
def stats_preview(db: DB, user: Admin, period: str, include_simulated: bool = False):
    """Exactly what would be sent: anonymous counts only."""
    return bridge.monthly_stats(db, period, include_simulated)


@router.post("/bridge/stats", response_model=BridgeMessageOut)
def send_stats(body: StatsIn, db: DB, user: Admin):
    payload = bridge.monthly_stats(db, body.period, body.include_simulated)
    return bridge.send(db, "stats", body.period, payload, user)


# --- audit -------------------------------------------------------------------------------


@router.get("/audit-log", response_model=dict)
def audit_log(db: DB, user: Supervisor, page: Annotated[int, Query(ge=1)] = 1):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).offset((page - 1) * 50).limit(50))
    total = db.scalar(select(func.count(AuditLog.id)))
    return {"items": [AuditOut.model_validate(r) for r in rows], "page": page, "total": total}


@router.get("/audit-log/verify")
def audit_verify(db: DB, user: Supervisor):
    return audit.verify(db)


# --- live --------------------------------------------------------------------------------

ws_router = APIRouter()


@ws_router.websocket("/ws/alerts")
async def alerts_socket(websocket: WebSocket, token: str):
    db = next(get_db())
    try:
        user_from_token(db, token)
    except APIError:
        await websocket.close(code=4401)
        return
    finally:
        db.close()
    await hub.connect(websocket)
    try:
        while True:
            await websocket.receive_text()  # keep-alive pings from the client
    except WebSocketDisconnect:
        hub.disconnect(websocket)


@router.get("/health")
def health():
    return {"status": "ok", "time": time.time(),
            "cameras": {k: w.online for k, w in cameras.workers.items()}}  # fmt: skip
