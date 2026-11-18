"""Escalation Agent (API.md §6.6): missed deadlines move a complaint up the administration:
officer → head of department → Chief Officer / Commissioner.

Level 0 = department officer, 1 = head of department, 2 = Chief Officer / Commissioner (admin)
(shared/constants.json). Elected members (ward rep, mayor) are never part of the chain.
Each step gives the next level `escalation_extra_hours` before the next automatic step.
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import limit
from app.core.errors import APIError
from app.models import Complaint, TimelineEvent, User
from app.services import notifications
from app.services.complaints import SLA_STOPPED, _aware, _now, add_event, mark_rep_handled

MAX_LEVEL = 2
LEVEL_NAMES = {1: "head of department", 2: "Chief Officer"}
# The level a staff member works at; they may push a complaint one step above it.
ROLE_LEVEL = {"officer": 0, "dept_head": 1}
REMINDER_GAP = timedelta(hours=1)


def _raise_level(
    db: Session, complaint: Complaint, actor: User | None, note: str, level: int | None = None
) -> None:
    """Move the complaint to `level` (default: one step up)."""
    now = _now()
    complaint.escalation_level = level if level is not None else complaint.escalation_level + 1
    # The new level gets at least `escalation_extra_hours` to act.
    extra = now + timedelta(hours=limit("escalation_extra_hours"))
    complaint.sla_due_at = max(_aware(complaint.sla_due_at), extra)
    complaint.updated_at = now
    add_event(db, complaint, "escalated", actor, note=note)
    mark_rep_handled(complaint, actor)
    notifications.notify_escalation(db, complaint, actor, note)


def escalate_overdue(db: Session) -> list[Complaint]:
    """Raise every open complaint whose deadline has passed by one level. Caller commits."""
    now = _now()
    overdue = list(
        db.scalars(
            select(Complaint).where(
                Complaint.status.not_in(SLA_STOPPED),
                Complaint.sla_due_at < now,
                Complaint.escalation_level < MAX_LEVEL,
            )
        )
    )
    for complaint in overdue:
        if complaint.sla_breached_at is None:
            complaint.sla_breached_at = now
        level = LEVEL_NAMES[complaint.escalation_level + 1]
        _raise_level(db, complaint, None, f"Deadline missed: escalated to the {level}")
    return overdue


def escalate_manually(db: Session, complaint: Complaint, actor: User, reason: str) -> None:
    """Send the complaint one level above the person escalating: officer → head of department,
    head of department → Chief Officer (even if the complaint is still at officer level)."""
    if complaint.status in SLA_STOPPED:
        raise APIError(409, "INVALID_STATUS_TRANSITION", "Only open complaints can be escalated")
    if complaint.escalation_level >= MAX_LEVEL:
        raise APIError(409, "ALREADY_AT_TOP", "This complaint is already with the Chief Officer")
    if complaint.escalation_level > ROLE_LEVEL.get(actor.role, -1):
        raise APIError(409, "ALREADY_ESCALATED", "This complaint is already above your level")
    target = ROLE_LEVEL[actor.role] + 1
    _raise_level(db, complaint, actor, f"Escalated to the {LEVEL_NAMES[target]}: {reason}", target)


def remind(db: Session, complaint: Complaint, actor: User, note: str | None) -> None:
    """Head of department / Chief Officer chases the officers. One reminder per hour."""
    if complaint.status in SLA_STOPPED:
        raise APIError(409, "INVALID_STATUS_TRANSITION", "This complaint is no longer open")
    last = db.scalar(
        select(TimelineEvent.created_at)
        .where(TimelineEvent.complaint_id == complaint.id, TimelineEvent.type == "reminder")
        .order_by(TimelineEvent.created_at.desc())
        .limit(1)
    )
    if last is not None and _now() - _aware(last) < REMINDER_GAP:
        raise APIError(429, "REMINDED_RECENTLY", "A reminder was already sent in the last hour")
    add_event(db, complaint, "reminder", actor, note=note)
    mark_rep_handled(complaint, actor)
    complaint.last_reminded_at = _now()
    notifications.notify_reminder(db, complaint, actor, note)
