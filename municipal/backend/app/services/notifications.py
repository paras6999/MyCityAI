"""Saved notifications for staff (dashboard bell, API.md §6.12).

Live pop-ups only reach people who have the dashboard open at that moment; these rows keep
reminders and escalations until the person has seen them.

Who is notified:
- reminder        → active officers of the complaint's department
- escalation to 1 → head(s) of the complaint's department, and the department's officers
- escalation to 2 → Chief Officer / Commissioner (admin), the head(s), and the officers
Escalations follow the administration only; ward reps and the mayor see them on the dashboard.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Complaint, StaffNotification, User

LIST_LIMIT = 50


def _now() -> datetime:
    return datetime.now(UTC)


def _label(complaint: Complaint) -> str:
    return f"{complaint.category.replace('_', ' ').capitalize()} {complaint.code}"


def _active(db: Session, *conditions) -> list[User]:
    return list(db.scalars(select(User).where(User.is_active.is_(True), *conditions)))


def _officers(db: Session, complaint: Complaint) -> list[User]:
    return _active(db, User.role == "officer", User.department == complaint.department)


def _heads(db: Session, complaint: Complaint) -> list[User]:
    return _active(db, User.role == "dept_head", User.department == complaint.department)


def _add(
    db: Session,
    users: list[User],
    kind: str,
    complaint: Complaint | None,
    title: str,
    body: str | None,
    skip: User | None = None,
) -> int:
    seen: set[int] = set()
    for user in users:
        if user.id in seen or (skip is not None and user.id == skip.id):
            continue
        seen.add(user.id)
        db.add(
            StaffNotification(
                user_id=user.id,
                type=kind,
                complaint_id=complaint.id if complaint is not None else None,
                title=title,
                body=body,
                created_at=_now(),
            )
        )
    return len(seen)


def notify_reminder(db: Session, complaint: Complaint, actor: User, note: str | None) -> int:
    who = actor.name or actor.role.replace("_", " ")
    body = f"{who}: {note}" if note else f"{who} asked the department to act on this complaint."
    return _add(
        db, _officers(db, complaint), "reminder", complaint, f"Reminder: {_label(complaint)}", body
    )


def notify_escalation(db: Session, complaint: Complaint, actor: User | None, note: str) -> int:
    """Call after the level was raised. The person who escalated is not notified."""
    level = complaint.escalation_level
    if level >= 2:
        top = _active(db, User.role == "admin")
        count = _add(
            db,
            top,
            "escalation",
            complaint,
            f"Escalated to you: {_label(complaint)}",
            note,
            skip=actor,
        )
        others = _heads(db, complaint) + _officers(db, complaint)
        count += _add(
            db,
            others,
            "escalation",
            complaint,
            f"Escalated to the Chief Officer: {_label(complaint)}",
            note,
            skip=actor,
        )
        return count
    count = _add(
        db, _heads(db, complaint), "escalation", complaint,
        f"Escalated to you: {_label(complaint)}", note, skip=actor,
    )  # fmt: skip
    count += _add(
        db, _officers(db, complaint), "escalation", complaint,
        f"Escalated to the head of department: {_label(complaint)}", note, skip=actor,
    )  # fmt: skip
    return count


def notify_review_request(
    db: Session, complaint: Complaint, reason: str, why: str, level: int = 1
) -> int:
    """The head(s) of the department decide reviews (without one, the Chief Officer); second
    appeals go to the Chief Officer / Commissioner (admin) only."""
    admins = _active(db, User.role == "admin")
    deciders = admins if level == 2 else (_heads(db, complaint) or admins)
    kind = "appeal" if reason == "appeal" else "review"
    title = {
        "appeal": f"Appeal to decide: {_label(complaint)}",
        "audit": f"Check this rejection: {_label(complaint)}",
        "re_reported": f"Reported again after rejection: {_label(complaint)}",
    }[reason]
    return _add(db, deciders, kind, complaint, title, why)


def notify_review_decided(
    db: Session, complaint: Complaint, actor: User, decision: str, note: str
) -> int:
    """Tell the officer who rejected it (and the department) what was decided."""
    officers = _officers(db, complaint)
    if complaint.rejected_by_id:
        rejecter = db.get(User, complaint.rejected_by_id)
        if rejecter is not None:
            officers = [rejecter, *officers]
    title = (
        f"Rejection overturned, complaint reopened: {_label(complaint)}"
        if decision == "overturned"
        else f"Rejection upheld: {_label(complaint)}"
    )
    return _add(db, officers, "review", complaint, title, note, skip=actor)


def notify_auto_assigned(db: Session, complaint: Complaint, officer: User) -> int:
    """Daily auto-assignment: the officer gets the work, the head of department is told."""
    count = _add(
        db, [officer], "assignment", complaint, f"Assigned to you: {_label(complaint)}",
        "No officer took this complaint, so it was assigned to you automatically.",
    )  # fmt: skip
    count += _add(
        db, _heads(db, complaint), "assignment", complaint,
        f"Auto-assigned to {officer.name}: {_label(complaint)}",
        "No officer took this complaint by the morning.",
    )  # fmt: skip
    return count


def notify_rework(db: Session, complaint: Complaint, actor: User, note: str) -> int:
    """The head of department / admin sent the proof back: tell the assigned officer."""
    officer = db.get(User, complaint.assigned_to_id) if complaint.assigned_to_id else None
    who = actor.name or actor.role.replace("_", " ")
    targets = [officer] if officer is not None else _officers(db, complaint)
    return _add(
        db, targets, "rework", complaint, f"Sent back for rework: {_label(complaint)}",
        f"{who}: {note}", skip=actor,
    )  # fmt: skip


def notify_leave(db: Session, users: list[User], title: str, body: str | None) -> int:
    """Leave requests (API.md §6.18): not tied to a complaint."""
    return _add(db, users, "leave", None, title, body)


# --- reading -------------------------------------------------------------------------


def for_user(db: Session, user: User, unread_only: bool = False) -> list[StaffNotification]:
    stmt = select(StaffNotification).where(StaffNotification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(StaffNotification.read_at.is_(None))
    stmt = stmt.order_by(StaffNotification.created_at.desc(), StaffNotification.id.desc())
    return list(db.scalars(stmt.limit(LIST_LIMIT)))


def unread_count(db: Session, user: User) -> int:
    return (
        db.scalar(
            select(func.count(StaffNotification.id)).where(
                StaffNotification.user_id == user.id, StaffNotification.read_at.is_(None)
            )
        )
        or 0
    )


def mark_read(db: Session, user: User, notification_id: int | None = None) -> int:
    """Mark one (or, without an id, all) of the user's notifications as read."""
    stmt = update(StaffNotification).where(
        StaffNotification.user_id == user.id, StaffNotification.read_at.is_(None)
    )
    if notification_id is not None:
        stmt = stmt.where(StaffNotification.id == notification_id)
    return db.execute(stmt.values(read_at=_now())).rowcount or 0


def mark_read_for_complaint(db: Session, user: User, complaint_id: int) -> None:
    """Opening a complaint counts as having seen its notifications."""
    db.execute(
        update(StaffNotification)
        .where(
            StaffNotification.user_id == user.id,
            StaffNotification.complaint_id == complaint_id,
            StaffNotification.read_at.is_(None),
        )
        .values(read_at=_now())
    )
