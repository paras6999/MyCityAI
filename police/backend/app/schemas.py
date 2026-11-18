"""Response and request shapes (API.md §12). Alerts are text only."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @field_serializer("*", when_used="json")
    def _dates(self, value):
        return _aware(value).isoformat() if isinstance(value, datetime) else value


class Person(Out):
    id: int
    name: str


class UserOut(Out):
    id: int
    username: str
    name: str
    role: str


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class Location(BaseModel):
    lat: float
    lng: float
    area: str


class CameraOut(Out):
    id: str
    name: str
    lat: float
    lng: float
    online: bool
    recording: bool = False  # never: live view is relayed, not recorded
    vehicles: int | None = None
    people: int | None = None
    est_speed_kmph: float | None = None
    stream_path: str


class AlertOut(Out):
    id: int
    camera_id: str
    type: str
    confidence: float
    location: Location
    status: str
    evidence: str
    simulated: bool
    details: dict | None
    note: str | None
    handled_by: Person | None
    evidence_in_memory: bool = False
    created_at: datetime
    updated_at: datetime


def alert_out(a) -> AlertOut:
    from app.services.evidence import holds

    return AlertOut(
        id=a.id, camera_id=a.camera_id, type=a.type, confidence=a.confidence,
        location=Location(lat=a.camera.lat, lng=a.camera.lng, area=a.camera.name),
        status=a.status, evidence=a.evidence, simulated=a.simulated, details=a.details,
        note=a.note, handled_by=Person.model_validate(a.handled_by) if a.handled_by else None,
        evidence_in_memory=holds.get(a.id) is not None,
        created_at=_aware(a.created_at), updated_at=_aware(a.updated_at),
    )  # fmt: skip


class AlertAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["acknowledge", "dispatch", "dismiss"]
    note: Annotated[str, Field(max_length=500)] | None = None


class SimulateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_id: str
    type: Literal["accident", "congestion", "crowd"]


class EvidenceRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=5, max_length=500)


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Annotated[str, Field(max_length=500)] | None = None


class EvidenceRequestOut(Out):
    id: int
    alert_id: int
    reason: str
    status: str
    requested_by: Person
    decided_by: Person | None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime
    alert: AlertOut | None = None


def request_out(r, with_alert: bool = False) -> EvidenceRequestOut:
    return EvidenceRequestOut(
        id=r.id, alert_id=r.alert_id, reason=r.reason, status=r.status,
        requested_by=Person.model_validate(r.requested_by),
        decided_by=Person.model_validate(r.decided_by) if r.decided_by else None,
        decided_at=_aware(r.decided_at), decision_note=r.decision_note,
        created_at=_aware(r.created_at), alert=alert_out(r.alert) if with_alert else None,
    )  # fmt: skip


class ClipOut(Out):
    id: int
    alert_id: int
    request_id: int
    sha256: str
    size_bytes: int
    frames: int
    created_at: datetime
    expires_at: datetime
    deleted_at: datetime | None


class CloseRoadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_id: str | None = None  # default: the alert's camera
    reason: Literal["accident", "event", "construction", "flooding", "other"] = "accident"
    hours: float = Field(default=2, gt=0, le=72)
    diversion: Annotated[str, Field(max_length=200)] | None = None


class ClosureOut(Out):
    id: int
    event_id: str
    alert_id: int | None
    area: str
    lat: float
    lng: float
    reason: str
    until: datetime | None
    diversion: str | None
    status: str
    bridge_status: str
    created_at: datetime
    reopened_at: datetime | None


class InfraIssueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_id: str
    issue: Literal["waterlogging", "fallen_tree", "broken_signal", "pothole", "road_damage"]


class BridgeMessageOut(Out):
    id: int
    kind: str
    ref: str
    payload: dict
    status_code: int | None
    ok: bool
    error: str | None
    created_at: datetime


class StatsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    include_simulated: bool = False


class AuditOut(Out):
    id: int
    at: datetime
    actor_name: str | None
    actor_role: str | None
    action: str
    entity: str | None
    details: dict | None
    ip: str | None
    hash: str
