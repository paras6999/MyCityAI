"""Complaint schemas — field names match docs/API.md §3.4–3.6."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import AwareDatetime, Department, Role

Category = Literal[
    "pothole",
    "road_damage",
    "garbage",
    "illegal_dumping",
    "water_leakage",
    "no_water_supply",
    "pipeline_burst",
    "contaminated_water",
    "streetlight",
    "power_outage",
    "drainage_overflow",
    "waterlogging",
    "fallen_tree",
    "stray_animals",
    "other",
]
Status = Literal[
    "new",
    "merged",
    "assigned",
    "in_progress",
    "resolved",
    "closed",
    "reopened",
    "rejected",
    "appealed",
]
PriorityLevel = Literal["low", "medium", "high", "critical"]
Source = Literal["citizen_app", "police_bridge", "sensor", "staff"]


class Location(BaseModel):
    lat: float
    lng: float
    address: str | None
    ward_id: int | None


class DetectionOut(BaseModel):
    """One object found by the YOLO model. `box` = [x1, y1, x2, y2] as fractions of the photo."""

    label: Category
    confidence: float
    box: list[float]


class AiInfo(BaseModel):
    category_confidence: float | None = None
    detected_objects: list[str] = []
    summary: str | None = None
    severity: int | None = None
    sensitive_location: bool = False
    model: Literal["yolo", "gemini", "clip", "keywords", "utilities"] | None = None
    detections: list[DetectionOut] = []
    # 0-1 from the Utilities agent (water / electricity only): open anomaly or forecast near
    # capacity in this ward. Adds up to +10 to the priority score.
    forecast_risk: float = 0.0
    # False = no AI saw a civic problem in the photo (a document, selfie, screenshot, ...).
    # None = not checked (older complaints, or no photo model available).
    is_civic_issue: bool | None = None
    # Offline CLIP check, only when YOLO found nothing: {civic, civic_score, label}
    scene: dict[str, Any] | None = None


class PersonRef(BaseModel):
    id: int
    name: str | None


class ReporterRef(BaseModel):
    id: int
    name: str | None
    phone_masked: str | None
    blocked: bool = False


class TrustOut(BaseModel):
    """Reporter trust score (API.md §6.13) — only on GET /staff/complaints/{id}."""

    score: int
    level: Literal["good", "watch", "low"]
    confirmed_false: int
    resolved: int


class ReviewOut(BaseModel):
    """Review of a rejection by the head of department / Chief Officer (API.md §6.13)."""

    model_config = ConfigDict(extra="ignore")

    reason: Literal["appeal", "audit", "re_reported"]
    # 1 = first appeal / review (head of department), 2 = second appeal (Chief Officer)
    level: int = 1
    appeal_reason: str | None = None
    related_code: str | None = None
    requested_at: AwareDatetime
    decision: Literal["upheld", "overturned"] | None = None
    decided_at: AwareDatetime | None = None
    note: str | None = None


class CitizenAppealOut(BaseModel):
    reason: str
    status: Literal["pending", "accepted", "rejected"]
    note: str | None = None
    # 1 = first appeal (head of department), 2 = second appeal (Chief Officer / Commissioner)
    level: int = 1


class AppealIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)


class ProofReviewIn(BaseModel):
    """POST /staff/complaints/{id}/proof-review (API.md §6.5a)."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["accept", "send_back"]
    note: str | None = Field(default=None, max_length=500)


class ReviewDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["upheld", "overturned"]
    note: str = Field(min_length=3, max_length=500)


class WardCheckOut(BaseModel):
    """Where the GPS point is relative to the ward lines (API.md §6.14)."""

    border_distance_m: float
    # Within ~30 m (or the GPS accuracy) of a ward line: the next ward is possible
    near_border: bool
    # A ward rep / officer moved the complaint to another ward
    moved: bool = False


class MoveWardIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ward_id: int
    note: str = Field(min_length=3, max_length=300)


class BlockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=300)


class PhotoCheckOut(BaseModel):
    """Was the photo taken on the spot, just now? (API.md §3.4 `photo_check`)"""

    live: bool
    source: Literal["exif", "app", "none"]
    captured_at: AwareDatetime | None
    accuracy_m: float | None
    distance_m: float | None
    problems: list[str]


class ProofReviewOut(BaseModel):
    """Head of department / admin check of the proof (API.md §6.5a)."""

    decision: Literal["accept", "send_back"]
    by_id: int
    by_name: str | None
    note: str | None
    at: AwareDatetime


class ProofOut(BaseModel):
    """API.md §3.7 — latest resolution proof."""

    after_photo_url: str | None
    note: str | None
    ai_verified: bool | None  # None = AI could not check
    ai_confidence: float | None
    reason: str
    method: Literal["identical", "yolo", "gemini", "none"]
    photo_check: PhotoCheckOut | None = None
    uploaded_at: AwareDatetime
    review: ProofReviewOut | None = None


class FeedbackOut(BaseModel):
    """API.md §3.8"""

    action: Literal["confirm", "reopen", "auto_closed"]
    rating: int | None
    comment: str | None
    created_at: AwareDatetime


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["confirm", "reopen"]
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class RoadRef(BaseModel):
    key: str
    name: str | None = None


class ComplaintOut(BaseModel):
    """Full complaint as seen by staff (API.md §3.4)."""

    id: int
    code: str
    source: Source
    description: str | None
    category: Category
    department: Department
    location: Location
    photo_url: str | None
    photo_check: PhotoCheckOut | None = None
    status: Status
    priority_score: int
    priority_level: PriorityLevel
    ai: AiInfo | None
    duplicate_count: int
    merged_into_id: int | None
    assigned_to: PersonRef | None
    sla_hours: int
    sla_due_at: AwareDatetime
    escalation_level: int
    # Set while a ward rep / mayor reminder is waiting for the department to act
    last_reminded_at: AwareDatetime | None = None
    rejected_by: PersonRef | None = None
    review: ReviewOut | None = None
    review_pending: bool = False
    reporter_trust: TrustOut | None = None
    ward_check: WardCheckOut | None = None
    # Road from the city's road map (API.md §6.16); null without a road map or off the roads
    road: RoadRef | None = None
    # Ward reps share one inbox (API.md §6.14): the last rep who acted on this complaint
    rep_handled_by: PersonRef | None = None
    rep_handled_at: AwareDatetime | None = None
    proof: ProofOut | None = None
    feedback: FeedbackOut | None = None
    resolved_at: AwareDatetime | None = None
    reporter: ReporterRef | None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class CitizenAiInfo(BaseModel):
    category_confidence: float | None = None
    summary: str | None = None


class CitizenAssignee(BaseModel):
    name: str | None


class CitizenComplaintOut(BaseModel):
    """Complaint as seen by its reporter (API.md §3.5)."""

    id: int
    code: str
    source: Source
    description: str | None
    category: Category
    department: Department
    location: Location
    photo_url: str | None
    photo_check: PhotoCheckOut | None = None
    status: Status
    priority_score: int
    priority_level: PriorityLevel
    ai: CitizenAiInfo | None
    duplicate_count: int
    merged_into_id: int | None
    assigned_to: CitizenAssignee | None
    sla_hours: int
    sla_due_at: AwareDatetime
    proof: ProofOut | None = None
    feedback: FeedbackOut | None = None
    resolved_at: AwareDatetime | None = None
    # Rejected and not yet appealed: the citizen may appeal until this time (API.md §5.7)
    appeal_until: AwareDatetime | None = None
    appeal: CitizenAppealOut | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class ActorRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None
    role: Role


class TimelineEventOut(BaseModel):
    """API.md §3.6"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    complaint_id: int
    type: str
    from_status: Status | None
    to_status: Status | None
    note: str | None
    actor: ActorRef | None
    created_at: AwareDatetime


class ComplaintUpdate(BaseModel):
    """PATCH /staff/complaints/{id} (API.md §6.4) — all fields optional."""

    model_config = ConfigDict(extra="forbid")

    status: Status | None = None
    assigned_to_id: int | None = None
    note: str | None = Field(default=None, max_length=1000)
    category: Category | None = None
    department: Department | None = None


class CommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=1, max_length=1000)


class RoadGroupOut(BaseModel):
    """Suggested same-road group (API.md §6.16). The officer decides whether to merge."""

    road_key: str | None
    road_name: str | None
    category: str
    department: str
    span_m: int
    complaints: list[ComplaintOut]


class MergeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    complaint_ids: list[int] = Field(min_length=1, max_length=50)
    note: str = Field(min_length=3, max_length=500)


class EscalateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)


class RemindIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)


class DuplicateHint(BaseModel):
    id: int
    code: str
    category: Category
    distance_m: float
    status: Status


class AnalyzeOut(BaseModel):
    """POST /citizen/complaints/analyze (API.md §5.1)."""

    suggested_category: Category
    department: Department
    confidence: float
    priority_level: PriorityLevel
    summary: str | None
    is_civic_issue: bool
    photo_check: PhotoCheckOut
    detections: list[DetectionOut]
    nearby_duplicates: list[DuplicateHint]
    active_announcement: dict[str, Any] | None = None  # Phase 6


class VerificationOut(BaseModel):
    ai_verified: bool | None
    ai_confidence: float | None
    reason: str
    method: Literal["identical", "yolo", "gemini", "none"]
    photo_check: PhotoCheckOut


class ProofResponse(BaseModel):
    """POST /staff/complaints/{id}/proof (API.md §6.5)."""

    complaint: ComplaintOut
    verification: VerificationOut
