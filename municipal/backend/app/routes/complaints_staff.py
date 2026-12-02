"""Staff complaint endpoints (API.md §6.2–6.7)."""

import time
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.verification import verify_fix
from app.core.db import get_db
from app.core.errors import APIError
from app.core.security import require_role
from app.models import Complaint, TimelineEvent, User
from app.schemas.common import Department, ItemList, Page
from app.schemas.complaint import (
    BlockIn,
    Category,
    CommentCreate,
    ComplaintOut,
    ComplaintUpdate,
    EscalateIn,
    MergeIn,
    MoveWardIn,
    PriorityLevel,
    ProofResponse,
    ProofReviewIn,
    RemindIn,
    ReviewDecisionIn,
    RoadGroupOut,
    Status,
    TimelineEventOut,
    TrustOut,
    VerificationOut,
)
from app.schemas.user import AvailabilityIn, UserOut
from app.services import complaints as service
from app.services import escalation, fairness, leave, live_photo, notifications, push, roads
from app.services.media import media_root, mime_for, read_image, save_complaint_photo
from app.services.realtime import hub

router = APIRouter(prefix="/staff", tags=["staff"])
DB = Annotated[Session, Depends(get_db)]
# Read access. `auditor` (Local Fund Audit / internal audit) reads everything, changes nothing.
Staff = Annotated[
    User,
    Depends(require_role("officer", "dept_head", "ward_rep", "mayor", "admin", "auditor")),
]
# Comments: the administration, plus follow-up notes from ward reps and the mayor
Commenter = Annotated[
    User, Depends(require_role("officer", "dept_head", "ward_rep", "mayor", "admin"))
]
# Changes to the work itself: the administration only (API.md §6). Ward reps and the mayor
# watch and add follow-up notes, they do not direct the staff.
Editor = Annotated[User, Depends(require_role("officer", "dept_head", "admin"))]
Head = Annotated[User, Depends(require_role("dept_head", "admin"))]


@router.get("/complaints", response_model=Page[ComplaintOut])
def list_complaints(
    db: DB,
    user: Staff,
    status: Status | None = None,
    category: Category | None = None,
    department: Department | None = None,
    ward_id: int | None = None,
    priority_level: PriorityLevel | None = None,
    escalation_level: Annotated[int | None, Query(ge=0, le=2)] = None,
    escalated: bool | None = None,
    reminded: bool | None = None,
    review: Literal["pending"] | None = None,
    handled: bool | None = None,
    sla: service.SlaFilter | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    open: bool = False,  # noqa: A002 — query parameter name from API.md §6.2
    assigned: Literal["me", "unassigned"] | None = None,
    sort: service.SortOption = "priority",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    stmt = service.staff_scope(select(Complaint), user)
    stmt = service.apply_staff_filters(
        stmt,
        status=status,
        category=category,
        department=department,
        ward_id=ward_id,
        level=priority_level,
        escalation_level=escalation_level,
        escalated=escalated,
        reminded=reminded,
        review_pending=review == "pending",
        handled=handled,
        sla=sla,
        q=q,
        open_only=open,
        assigned=assigned,
        user=user,
    )
    items, total = service.paginate(db, service.apply_sort(stmt, sort), page, page_size)
    return Page(
        items=[service.to_staff_out(c) for c in items], page=page, page_size=page_size, total=total
    )


@router.get("/complaints/{complaint_id}", response_model=ComplaintOut)
def get_complaint(complaint_id: int, db: DB, user: Staff):
    complaint = service.get_for_staff(db, complaint_id, user)
    # Opening a complaint counts as having seen its reminders / escalation notifications.
    notifications.mark_read_for_complaint(db, user, complaint.id)
    db.commit()
    out = service.to_staff_out(complaint)
    if complaint.reporter_id:
        out.reporter_trust = TrustOut(**fairness.trust(db, complaint.reporter_id))
    return out


@router.get("/complaints/{complaint_id}/timeline", response_model=ItemList[TimelineEventOut])
def get_timeline(complaint_id: int, db: DB, user: Staff):
    complaint = service.get_for_staff(db, complaint_id, user)
    events = db.scalars(
        select(TimelineEvent)
        .where(TimelineEvent.complaint_id == complaint.id)
        .order_by(TimelineEvent.created_at, TimelineEvent.id)
    ).all()
    return ItemList(items=[TimelineEventOut.model_validate(e) for e in events])


def publish_update(complaint: Complaint, out: ComplaintOut) -> None:
    hub.publish(
        "complaint.updated",
        out.model_dump(mode="json"),
        department=complaint.department,
        ward_id=complaint.ward_id,
    )


def publish_escalated(complaint: Complaint, out: ComplaintOut) -> None:
    hub.publish(
        "complaint.escalated",
        out.model_dump(mode="json"),
        department=complaint.department,
        ward_id=complaint.ward_id,
    )


@router.get("/complaints/{complaint_id}/duplicates", response_model=ItemList[ComplaintOut])
def get_duplicates(complaint_id: int, db: DB, user: Staff):
    """Reports merged into this complaint (API.md §6.3)."""
    complaint = service.get_for_staff(db, complaint_id, user)
    merged = db.scalars(
        select(Complaint)
        .where(Complaint.merged_into_id == complaint.id)
        .order_by(Complaint.created_at)
    )
    return ItemList(items=[service.to_staff_out(c) for c in merged])


@router.patch("/complaints/{complaint_id}", response_model=ComplaintOut)
def update_complaint(
    complaint_id: int, body: ComplaintUpdate, db: DB, user: Editor, background: BackgroundTasks
):
    complaint = service.get_for_staff(db, complaint_id, user)
    previous_department = complaint.department
    previous_status = complaint.status
    service.update_complaint(db, complaint, user, body)
    if complaint.status == "rejected" and previous_status != "rejected":
        fairness.on_rejected(db, complaint, user)  # who rejected + random audit
    db.commit()
    db.refresh(complaint)
    out = service.to_staff_out(complaint)

    publish_update(complaint, out)
    if complaint.department != previous_department:
        # Let the old department's dashboards drop the complaint from their queue.
        hub.publish(
            "complaint.updated",
            out.model_dump(mode="json"),
            department=previous_department,
            ward_id=None,
        )
    if complaint.status != previous_status:
        notification = push.build_status_push(db, complaint, complaint.status, body.note)
        if notification:
            background.add_task(push.deliver, notification)
    return out


@router.post("/complaints/{complaint_id}/proof", response_model=ProofResponse)
def upload_proof(
    complaint_id: int,
    db: DB,
    user: Editor,
    background: BackgroundTasks,
    after_photo: Annotated[UploadFile, File()],
    note: Annotated[str | None, Form(max_length=1000)] = None,
    lat: Annotated[float | None, Form(ge=-90, le=90)] = None,
    lng: Annotated[float | None, Form(ge=-180, le=180)] = None,
    captured_at: Annotated[datetime | None, Form()] = None,
    location_accuracy_m: Annotated[float | None, Form(ge=0)] = None,
    capture_source: Annotated[Literal["camera", "gallery"] | None, Form()] = None,
):
    """After-photo of the repair, taken at the complaint location; AI checks it before the
    complaint becomes resolved."""
    complaint = service.get_for_staff(db, complaint_id, user)
    if user.role != "officer" or complaint.assigned_to_id != user.id:
        raise APIError(
            403,
            "FORBIDDEN",
            "Only the officer this complaint is assigned to uploads the proof (heads verify it)",
        )
    if complaint.status != "in_progress":
        raise APIError(
            409, "INVALID_STATUS_TRANSITION", "Start work on the complaint before uploading proof"
        )
    data, extension = read_image(after_photo)
    check = live_photo.check_live_photo(
        data,
        lat=lat,
        lng=lng,
        captured_at=captured_at,
        accuracy_m=location_accuracy_m,
        capture_source=capture_source,
        expected_lat=complaint.lat,
        expected_lng=complaint.lng,
    )
    live_photo.enforce(check)
    before = media_root() / complaint.photo_path if complaint.photo_path else None
    before_bytes = before.read_bytes() if before and before.exists() else None
    before_mime = mime_for(before.suffix.lstrip(".")) if before_bytes else None
    verification = verify_fix(
        complaint.category,
        before_bytes,
        before_mime,
        data,
        mime_for(extension),
        at_location=check.live,
    )

    # Every attempt keeps its own file, so a rejected proof stays visible in history.
    # Stored and served without EXIF (exact GPS, phone model): privacy.
    stored = live_photo.strip_metadata(data, extension)
    path = save_complaint_photo(complaint.id, f"after-{int(time.time())}", stored, extension)
    previous_status = complaint.status
    service.record_proof(
        db,
        complaint,
        user,
        photo_path=path,
        note=(note or "").strip() or None,
        verification=verification,
    )
    complaint.proof = {**complaint.proof, "photo_check": check.to_json()}
    db.commit()
    db.refresh(complaint)
    out = service.to_staff_out(complaint)
    publish_update(complaint, out)
    if complaint.status != previous_status:
        notification = push.build_status_push(db, complaint, complaint.status, None)
        if notification:
            background.add_task(push.deliver, notification)
    return ProofResponse(
        complaint=out,
        verification=VerificationOut(
            ai_verified=verification.ai_verified,
            ai_confidence=verification.confidence,
            reason=verification.reason,
            method=verification.method,
            photo_check=check.to_json(),
        ),
    )


@router.post("/complaints/{complaint_id}/proof-review", response_model=ComplaintOut)
def review_proof(
    complaint_id: int, body: ProofReviewIn, db: DB, user: Head, background: BackgroundTasks
):
    """Head of department / admin: accept the officer's proof or send it back (API.md §6.5a)."""
    complaint = service.get_for_staff(db, complaint_id, user)
    note = (body.note or "").strip() or None
    service.review_proof(db, complaint, user, body.decision, note)
    if body.decision == "send_back":
        notifications.notify_rework(db, complaint, user, note or "")
    db.commit()
    db.refresh(complaint)
    out = service.to_staff_out(complaint)
    publish_update(complaint, out)
    if body.decision == "send_back":
        notification = push.build_status_push(db, complaint, complaint.status, None)
        if notification:
            background.add_task(push.deliver, notification)
    return out


@router.post("/complaints/{complaint_id}/comments", response_model=ComplaintOut)
def add_comment(complaint_id: int, body: CommentCreate, db: DB, user: Commenter):
    complaint = service.get_for_staff(db, complaint_id, user)
    service.add_event(db, complaint, "comment", user, note=body.note)
    if user.role in ("officer", "dept_head", "admin"):  # the department answered the reminder
        complaint.last_reminded_at = None
    service.mark_rep_handled(complaint, user)
    db.commit()
    out = service.to_staff_out(complaint)
    publish_update(complaint, out)
    return out


@router.post("/complaints/{complaint_id}/escalate", response_model=ComplaintOut)
def escalate_complaint(
    complaint_id: int,
    body: EscalateIn,
    db: DB,
    user: Annotated[User, Depends(require_role("officer", "dept_head"))],
):
    """Send a complaint one level up: officer → head of department → Chief Officer (§6.6)."""
    complaint = service.get_for_staff(db, complaint_id, user)
    escalation.escalate_manually(db, complaint, user, body.reason.strip())
    db.commit()
    db.refresh(complaint)
    out = service.to_staff_out(complaint)
    publish_escalated(complaint, out)
    return out


@router.post("/complaints/{complaint_id}/remind", response_model=ComplaintOut)
def remind_department(
    complaint_id: int,
    body: RemindIn,
    db: DB,
    user: Head,
):
    """Head of department / Chief Officer nudges the officers; they get a live alert."""
    complaint = service.get_for_staff(db, complaint_id, user)
    escalation.remind(db, complaint, user, (body.note or "").strip() or None)
    db.commit()
    db.refresh(complaint)
    out = service.to_staff_out(complaint)
    hub.publish(
        "complaint.reminder",
        out.model_dump(mode="json"),
        department=complaint.department,
        ward_id=complaint.ward_id,
    )
    return out


@router.post("/complaints/{complaint_id}/review", response_model=ComplaintOut)
def decide_review(
    complaint_id: int,
    body: ReviewDecisionIn,
    db: DB,
    user: Head,
    background: BackgroundTasks,
):
    """Head of department / Chief Officer: uphold a rejection or overturn it (reopens it)."""
    complaint = service.get_for_staff(db, complaint_id, user)
    previous_status = complaint.status
    fairness.decide(db, complaint, user, body.decision, body.note.strip())
    db.commit()
    db.refresh(complaint)
    out = service.to_staff_out(complaint)
    publish_update(complaint, out)
    if complaint.status != previous_status:
        notification = push.build_status_push(db, complaint, complaint.status, body.note)
        if notification:
            background.add_task(push.deliver, notification)
    return out


@router.get("/road-suggestions", response_model=ItemList[RoadGroupOut])
def road_suggestions(db: DB, user: Editor):
    """Open complaints of the same problem on the same road (API.md §6.16). Suggestions only:
    the officer reviews them and merges with POST /complaints/{id}/merge."""
    groups = roads.suggestions(db, service.staff_scope(select(Complaint), user))
    return ItemList(
        items=[
            RoadGroupOut(**{**g, "complaints": [service.to_staff_out(c) for c in g["complaints"]]})
            for g in groups
        ]
    )


@router.post("/complaints/{complaint_id}/merge", response_model=ComplaintOut)
def merge_complaints(
    complaint_id: int, body: MergeIn, db: DB, user: Editor, background: BackgroundTasks
):
    """Officer's decision: the listed complaints become reports of this one (one work order)."""
    main = service.get_for_staff(db, complaint_id, user)
    others = [service.get_for_staff(db, cid, user) for cid in dict.fromkeys(body.complaint_ids)]
    roads.merge(db, main, others, user, body.note.strip())
    db.commit()
    db.refresh(main)
    out = service.to_staff_out(main)
    publish_update(main, out)
    for other in others:
        publish_update(other, service.to_staff_out(other))
        notification = push.build_status_push(db, other, "merged", None)
        if notification:
            background.add_task(push.deliver, notification)
    return out


@router.post("/complaints/{complaint_id}/ward", response_model=ComplaintOut)
def move_complaint_ward(complaint_id: int, body: MoveWardIn, db: DB, user: Editor):
    """Correct the ward of a complaint reported near a ward line (API.md §6.14)."""
    complaint = service.get_for_staff(db, complaint_id, user)
    previous_ward = complaint.ward_id
    service.move_ward(db, complaint, user, body.ward_id, body.note.strip())
    db.commit()
    db.refresh(complaint)
    out = service.to_staff_out(complaint)
    data = out.model_dump(mode="json")
    hub.publish("complaint.updated", data, department=complaint.department, ward_id=previous_ward)
    hub.publish(
        "complaint.created", data, department=complaint.department, ward_id=complaint.ward_id
    )
    return out


@router.post("/citizens/{user_id}/block", response_model=UserOut)
def block_citizen(
    user_id: int,
    body: BlockIn,
    db: DB,
    user: Head,
):
    """Stop a citizen filing new complaints (repeated false reports). They can still log in."""
    citizen = db.get(User, user_id)
    if citizen is None:
        raise APIError(404, "USER_NOT_FOUND", f"User {user_id} not found")
    fairness.set_blocked(db, user, citizen, body.reason.strip())
    db.commit()
    return UserOut.model_validate(citizen)


@router.post("/citizens/{user_id}/unblock", response_model=UserOut)
def unblock_citizen(
    user_id: int,
    db: DB,
    user: Head,
):
    citizen = db.get(User, user_id)
    if citizen is None:
        raise APIError(404, "USER_NOT_FOUND", f"User {user_id} not found")
    fairness.set_blocked(db, user, citizen, None)
    db.commit()
    return UserOut.model_validate(citizen)


@router.get("/users", response_model=ItemList[UserOut])
def list_staff(
    db: DB,
    user: Staff,
    department: Department | None = None,
    role: Annotated[
        str | None, Query(pattern="^(officer|dept_head|ward_rep|mayor|admin|auditor)$")
    ] = None,
):
    """Staff list for the assignment dropdown (API.md §6.7). Officers come with availability and
    the number of complaints they still have open."""
    stmt = select(User).where(User.role != "citizen", User.is_active.is_(True))
    if department:
        stmt = stmt.where(User.department == department)
    if role:
        stmt = stmt.where(User.role == role)
    users = list(db.scalars(stmt.order_by(User.name)))
    load = dict(
        db.execute(
            select(Complaint.assigned_to_id, func.count())
            .where(
                Complaint.assigned_to_id.in_([u.id for u in users]),
                Complaint.status.in_(("assigned", "in_progress", "reopened")),
            )
            .group_by(Complaint.assigned_to_id)
        ).all()
    )
    away = leave.on_leave(db)
    items = []
    for u in users:
        out = UserOut.model_validate(u)
        if u.role == "officer":
            out.available = u.available
            out.open_complaints = load.get(u.id, 0)
            out.on_leave_until = away.get(u.id)
        else:
            out.available = None
        items.append(out)
    return ItemList(items=items)


@router.patch("/users/{user_id}", response_model=UserOut)
def set_availability(user_id: int, body: AvailabilityIn, db: DB, user: Head):
    """Mark an officer on leave (skipped by auto-assignment) or back (API.md §6.7)."""
    officer = db.get(User, user_id)
    if officer is None or officer.role != "officer" or not officer.is_active:
        raise APIError(404, "NOT_FOUND", "Officer not found")
    if user.role == "dept_head" and officer.department != user.department:
        raise APIError(403, "FORBIDDEN", "Only officers of your own department")
    officer.available = body.available
    db.commit()
    db.refresh(officer)
    out = UserOut.model_validate(officer)
    out.open_complaints = db.scalar(
        select(func.count()).where(
            Complaint.assigned_to_id == officer.id,
            Complaint.status.in_(("assigned", "in_progress", "reopened")),
        )
    )
    return out
