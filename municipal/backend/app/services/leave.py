"""Officer leave (API.md §6.18).

The officer asks for leave (dates + reason); the head of their department approves or rejects
it. While an approved leave covers today (IST), the daily auto-assignment skips the officer.
The head of department can still assign by hand.
"""

from datetime import UTC, date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.models import LeaveRequest, User
from app.services import notifications

IST = timezone(timedelta(hours=5, minutes=30))
MAX_DAYS = 60  # one request
MAX_AHEAD_DAYS = 180  # how far ahead leave can start
OPEN = ("pending", "approved")


def _now() -> datetime:
    return datetime.now(UTC)


def today_ist(now: datetime | None = None) -> date:
    return (now or _now()).astimezone(IST).date()


def _fmt(d: date) -> str:
    return d.strftime("%d %b %Y")


def _span(leave: LeaveRequest) -> str:
    if leave.start_date == leave.end_date:
        return _fmt(leave.start_date)
    return f"{_fmt(leave.start_date)} – {_fmt(leave.end_date)}"


def _deciders(db: Session, department: str | None) -> list[User]:
    """Head(s) of the officer's department; the Chief Officer when the department has none."""
    active = select(User).where(User.is_active.is_(True))
    heads = list(db.scalars(active.where(User.role == "dept_head", User.department == department)))
    return heads or list(db.scalars(active.where(User.role == "admin")))


def request(db: Session, officer: User, start: date, end: date, reason: str) -> LeaveRequest:
    today = today_ist()
    if end < start:
        raise APIError(400, "BAD_DATES", "The leave must end on or after the day it starts")
    if start < today:
        raise APIError(400, "BAD_DATES", "Leave cannot start in the past")
    if start > today + timedelta(days=MAX_AHEAD_DAYS):
        raise APIError(400, "BAD_DATES", f"Leave can start at most {MAX_AHEAD_DAYS} days ahead")
    if (end - start).days + 1 > MAX_DAYS:
        raise APIError(400, "BAD_DATES", f"One request can cover at most {MAX_DAYS} days")
    clash = db.scalar(
        select(LeaveRequest).where(
            LeaveRequest.officer_id == officer.id,
            LeaveRequest.status.in_(OPEN),
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        )
    )
    if clash is not None:
        raise APIError(409, "LEAVE_OVERLAP", f"You already asked for leave on {_span(clash)}")
    leave = LeaveRequest(
        officer_id=officer.id,
        department=officer.department,
        start_date=start,
        end_date=end,
        reason=reason.strip(),
        status="pending",
        created_at=_now(),
    )
    db.add(leave)
    db.flush()
    notifications.notify_leave(
        db,
        _deciders(db, officer.department),
        f"Leave request: {officer.name or 'Officer'}",
        f"{_span(leave)} — {leave.reason}",
    )
    return leave


def can_decide(actor: User, leave: LeaveRequest) -> bool:
    if actor.role == "admin":
        return True
    return actor.role == "dept_head" and actor.department == leave.department


def decide(
    db: Session, leave: LeaveRequest, actor: User, decision: str, note: str | None
) -> LeaveRequest:
    if not can_decide(actor, leave):
        raise APIError(403, "FORBIDDEN", "Only the head of the officer's department decides")
    if leave.status != "pending":
        raise APIError(409, "LEAVE_NOT_PENDING", f"This request is already {leave.status}")
    note = (note or "").strip() or None
    if decision == "reject" and not note:
        raise APIError(400, "NOTE_REQUIRED", "Give a reason for rejecting the leave")
    leave.status = "approved" if decision == "approve" else "rejected"
    leave.decided_by_id = actor.id
    leave.decided_at = _now()
    leave.decision_note = note
    officer = db.get(User, leave.officer_id)
    if officer is not None:
        verb = "approved" if decision == "approve" else "rejected"
        who = actor.name or actor.role.replace("_", " ")
        body = f"{who}: {note}" if note else f"{who} {verb} it."
        if decision == "approve":
            body += " You get no automatic complaints on these days."
        notifications.notify_leave(db, [officer], f"Leave {verb}: {_span(leave)}", body)
    return leave


def cancel(db: Session, leave: LeaveRequest, officer: User) -> LeaveRequest:
    if leave.officer_id != officer.id:
        raise APIError(403, "FORBIDDEN", "You can cancel only your own leave")
    if leave.status not in OPEN or leave.end_date < today_ist():
        raise APIError(409, "LEAVE_NOT_CANCELLABLE", "This leave cannot be cancelled any more")
    was_approved = leave.status == "approved"
    leave.status = "cancelled"
    if was_approved:
        notifications.notify_leave(
            db,
            _deciders(db, leave.department),
            f"Leave cancelled: {officer.name or 'Officer'}",
            f"{_span(leave)} — back on duty, gets automatic complaints again.",
        )
    return leave


def on_leave(db: Session, day: date | None = None) -> dict[int, date]:
    """Officer id → last day of the approved leave that covers `day` (default: today, IST)."""
    day = day or today_ist()
    rows = db.execute(
        select(LeaveRequest.officer_id, LeaveRequest.end_date).where(
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= day,
            LeaveRequest.end_date >= day,
        )
    ).all()
    out: dict[int, date] = {}
    for officer_id, end in rows:
        out[officer_id] = max(end, out.get(officer_id, end))
    return out
