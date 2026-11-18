"""Fairness & abuse protection (API.md §6.13).

Officers cannot quietly bury complaints, and citizens cannot flood the system:
- every rejection can be appealed by the citizen and is decided by the ward rep, not the officer
- a share of rejections is checked at random, and a new report near a rejected one flags it
- overturned rejections count against the officer; only confirmed ones against the citizen
- citizens have a trust score, a daily complaint limit, and can be blocked for repeated abuse
"""

import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.duplicates import CLOSED, distance_m, related_categories
from app.core.config import get_settings
from app.core.constants import limit
from app.core.errors import APIError
from app.models import Complaint, TimelineEvent, User
from app.services import notifications
from app.services.complaints import _aware, _transition, add_event, mark_rep_handled, merge_into

TRUST_WINDOW_DAYS = 90
TRUST_START = 70  # a new citizen
LOW_TRUST = 40  # below this: lower priority, shown to staff
# Appeals and rejection checks are decided inside the administration, never by the officer who
# rejected: the head of department (own department), else the Chief Officer / Commissioner.
DECIDERS = ("dept_head", "admin")


def _now() -> datetime:
    return datetime.now(UTC)


def is_pending(complaint: Complaint) -> bool:
    return complaint.review_pending


# --- rejections, audits and re-reports ------------------------------------------------


def request_review(
    db: Session,
    complaint: Complaint,
    reason: str,
    *,
    appeal_reason: str | None = None,
    related_code: str | None = None,
    level: int = 1,
) -> None:
    """Put a rejected / appealed complaint in front of the deciders. Caller commits.
    Level 1 = head of department (first appellate authority), level 2 = Chief Officer /
    Commissioner (second appellate authority, RTS Act 2015 s.9)."""
    previous = complaint.review or {}
    appealed_before = previous.get("appealed", False)
    complaint.review = {
        "level": level,
        # the first appeal's decision stays on record when the citizen appeals again
        "first_appeal": (
            {k: previous.get(k) for k in ("appeal_reason", "decision", "decided_at", "note")}
            if level == 2
            else None
        ),
        "reason": reason,  # appeal | audit | re_reported
        "appealed": appealed_before or reason == "appeal",  # one appeal per rejection
        "appeal_reason": appeal_reason,
        "related_code": related_code,
        "requested_at": _now().isoformat(),
        "decision": None,
        "decided_by_id": None,
        "decided_at": None,
        "note": None,
    }
    complaint.review_pending = True
    why = {
        "appeal": (
            f"Second appeal to the Chief Officer: {appeal_reason}"
            if level == 2
            else f"Citizen appealed the rejection: {appeal_reason}"
        ),
        "audit": "Random check of a rejection",
        "re_reported": f"Reported again after rejection ({related_code})",
    }[reason]
    if reason != "appeal":  # the appeal itself is already on the timeline
        add_event(db, complaint, "review_requested", note=why)
    notifications.notify_review_request(db, complaint, reason, why, level)


def on_rejected(db: Session, complaint: Complaint, actor: User) -> None:
    """Remember who rejected it; send a share of rejections to the ward rep at random."""
    complaint.rejected_by_id = actor.id
    complaint.rejected_at = _now()
    complaint.review = None
    complaint.review_pending = False
    if random.random() < get_settings().rejection_audit_rate:
        request_review(db, complaint, "audit")


def check_rereports(db: Session, new: Complaint) -> list[Complaint]:
    """A new report of the same problem near a recently rejected complaint suggests the
    rejection was wrong: flag that complaint for the ward rep. Caller commits."""
    since = _now() - timedelta(days=get_settings().rereport_days)
    radius = limit("duplicate_radius_m")
    candidates = db.scalars(
        select(Complaint).where(
            Complaint.id != new.id,
            Complaint.status == "rejected",
            Complaint.category.in_(related_categories(new.category)),
            Complaint.rejected_at >= since,
        )
    )
    flagged = []
    for old in candidates:
        if is_pending(old) or distance_m(new.lat, new.lng, old.lat, old.lng) > radius:
            continue
        request_review(db, old, "re_reported", related_code=new.code)
        flagged.append(old)
    return flagged


def _merge_rereport(db: Session, original: Complaint, review: dict) -> None:
    """The re-report that triggered this review describes the same problem: now that the
    original is open again, file the re-report under it instead of keeping two complaints."""
    if review.get("reason") != "re_reported" or not review.get("related_code"):
        return
    rereport = db.scalar(select(Complaint).where(Complaint.code == review["related_code"]))
    if rereport is not None and rereport.id != original.id and rereport.status not in CLOSED:
        merge_into(db, rereport, original)


# --- appeal & decision ---------------------------------------------------------------


def appeal(db: Session, complaint: Complaint, citizen: User, reason: str) -> None:
    """Citizen challenges a rejection (RTS Act 2015 s.9). First appeal: the head of department.
    If the head upholds it, one second appeal: the Chief Officer / Commissioner. Never back to
    the officer who rejected it."""
    if complaint.reporter_id != citizen.id:
        raise APIError(403, "FORBIDDEN", "Only the citizen who reported this can appeal")
    if complaint.status != "rejected":
        raise APIError(
            409, "INVALID_STATUS_TRANSITION", "Only a rejected complaint can be appealed"
        )
    level, since = appeal_stage(complaint)
    if level is None:
        raise APIError(409, "ALREADY_APPEALED", "Both appeals have already been used")
    days = get_settings().appeal_days
    if since and _now() - _aware(since) > timedelta(days=days):
        raise APIError(409, "APPEAL_WINDOW_CLOSED", f"Appeals are possible for {days} days")
    _transition(db, complaint, citizen, "appealed", None)
    prefix = "Second appeal: " if level == 2 else ""
    add_event(db, complaint, "appealed", citizen, note=f"{prefix}{reason}")
    request_review(db, complaint, "appeal", appeal_reason=reason, level=level)
    complaint.updated_at = _now()


def appeal_stage(complaint: Complaint):
    """(next appeal level, window start) for a rejected complaint; (None, None) when no appeal
    is left. 1 = first appeal from the rejection, 2 = second appeal after the first was upheld."""
    review = complaint.review or {}
    if not review.get("appealed"):
        return 1, complaint.rejected_at
    if (
        review.get("reason") == "appeal"
        and review.get("level", 1) == 1
        and review.get("decision") == "upheld"
    ):
        decided = review.get("decided_at")
        return 2, datetime.fromisoformat(decided) if decided else None
    return None, None


def decide(db: Session, complaint: Complaint, actor: User, decision: str, note: str) -> None:
    """Head of department / Chief Officer: uphold the rejection or overturn it (reopens it).
    Caller commits."""
    if actor.role not in DECIDERS:
        raise APIError(
            403, "FORBIDDEN", "Only the head of department or the Chief Officer decides reviews"
        )
    if not is_pending(complaint):
        raise APIError(409, "NO_PENDING_REVIEW", "There is nothing to review for this complaint")
    review = complaint.review
    if review.get("level", 1) == 2 and actor.role != "admin":
        raise APIError(
            403, "FORBIDDEN", "A second appeal is decided by the Chief Officer / Commissioner"
        )
    now = _now()
    complaint.review = {
        **review,
        "decision": decision,
        "decided_by_id": actor.id,
        "decided_at": now.isoformat(),
        "note": note,
    }
    complaint.review_pending = False
    mark_rep_handled(complaint, actor)
    is_appeal = review["reason"] == "appeal"
    if decision == "overturned":
        _transition(db, complaint, actor, "reopened", f"Reopened after review: {note}")
        # the department gets the full SLA again from now
        complaint.sla_due_at = now + timedelta(hours=complaint.sla_hours)
        complaint.sla_breached_at = None
        if is_appeal:
            label = "Second appeal" if review.get("level", 1) == 2 else "Appeal"
            add_event(db, complaint, "review_decided", actor, note=f"{label} accepted: {note}")
        _merge_rereport(db, complaint, review)
    elif is_appeal:
        _transition(db, complaint, actor, "rejected", None)
        if review.get("level", 1) == 2:
            text = f"Second appeal rejected by the Chief Officer (final): {note}"
        else:
            text = f"Appeal rejected: {note}. You can appeal once more to the Chief Officer."
        add_event(db, complaint, "review_decided", actor, note=text)
    else:  # audit / re-report upheld: internal, the citizen already saw the rejection
        add_event(db, complaint, "comment", actor, note=f"Rejection checked and upheld: {note}")
    complaint.updated_at = now
    notifications.notify_review_decided(db, complaint, actor, decision, note)


# --- citizens: trust score, blocking, daily limit -----------------------------------


def trust(db: Session, user_id: int) -> dict:
    """0-100. Starts at 70; +3 per resolved complaint, -20 per *confirmed* false complaint
    (rejection upheld after appeal or review, or not appealed within the appeal window) in the
    last 90 days. Rejections still open to appeal / review, or overturned, do not count."""
    since = _now() - timedelta(days=TRUST_WINDOW_DAYS)
    window = timedelta(days=get_settings().appeal_days)
    rows = db.scalars(
        select(Complaint).where(Complaint.reporter_id == user_id, Complaint.created_at >= since)
    ).all()
    confirmed = 0
    resolved = 0
    for c in rows:
        if c.status in ("resolved", "closed"):
            resolved += 1
        elif c.status == "rejected" and not is_pending(c):
            upheld = (c.review or {}).get("decision") == "upheld"
            expired = c.rejected_at is not None and _now() - _aware(c.rejected_at) > window
            if upheld or expired:
                confirmed += 1
    score = max(0, min(100, TRUST_START + 3 * resolved - 20 * confirmed))
    level = "good" if score >= 70 else "watch" if score >= LOW_TRUST else "low"
    return {"score": score, "level": level, "confirmed_false": confirmed, "resolved": resolved}


def check_can_submit(db: Session, user: User) -> None:
    """Blocked citizens and the daily limit (raises APIError)."""
    if user.blocked_at is not None:
        raise APIError(
            403, "ACCOUNT_BLOCKED",
            "Your account cannot file new complaints. Contact your ward office.",
        )  # fmt: skip
    cap = get_settings().daily_complaint_limit
    since = _now() - timedelta(hours=24)
    count = (
        db.scalar(
            select(func.count(Complaint.id)).where(
                Complaint.reporter_id == user.id, Complaint.created_at >= since
            )
        )
        or 0
    )
    if count >= cap:
        oldest = db.scalar(
            select(func.min(Complaint.created_at)).where(
                Complaint.reporter_id == user.id, Complaint.created_at >= since
            )
        )
        retry = max(1, int((_aware(oldest) + timedelta(hours=24) - _now()).total_seconds() // 60))
        raise APIError(
            429, "DAILY_LIMIT_REACHED",
            f"You can file {cap} complaints per day. Try again later.",
            {"limit": cap, "retry_after_minutes": retry},
        )  # fmt: skip


def set_blocked(db: Session, actor: User, citizen: User, reason: str | None) -> None:
    """Block (with a reason) or unblock (reason None) a citizen. Caller commits."""
    if actor.role not in DECIDERS:
        raise APIError(
            403, "FORBIDDEN", "Only the head of department or the Chief Officer can block citizens"
        )
    if citizen.role != "citizen":
        raise APIError(400, "VALIDATION_ERROR", "Only citizen accounts can be blocked")
    if actor.role == "dept_head":
        reported_here = db.scalar(
            select(Complaint.id).where(
                Complaint.reporter_id == citizen.id, Complaint.department == actor.department
            )
        )
        if reported_here is None:
            raise APIError(
                403, "FORBIDDEN", "You can only block citizens who reported to your department"
            )
    citizen.blocked_at = _now() if reason else None
    citizen.blocked_reason = reason


# --- officer accountability --------------------------------------------------------


def officer_stats(db: Session, viewer: User, ward_id: int | None = None) -> list[dict]:
    """Per officer: resolved, rejected, rejection rate, appeals, overturned rejections."""
    stmt = select(Complaint)
    if viewer.role in ("officer", "dept_head"):
        stmt = stmt.where(Complaint.department == viewer.department)
    elif viewer.role == "ward_rep":
        stmt = stmt.where(Complaint.ward_id == viewer.ward_id)
    if ward_id is not None:
        stmt = stmt.where(Complaint.ward_id == ward_id)
    rows = db.scalars(stmt).all()
    officers = {
        u.id: u
        for u in db.scalars(select(User).where(User.role == "officer", User.is_active.is_(True)))
    }
    stats: dict[int, dict] = {}

    def entry(officer_id: int) -> dict:
        officer = officers[officer_id]
        return stats.setdefault(
            officer_id,
            {
                "officer_id": officer_id,
                "name": officer.name,
                "department": officer.department,
                "resolved": 0,
                "rejected": 0,
                "appealed": 0,
                "overturned": 0,
                "pending_reviews": 0,
            },
        )

    for c in rows:
        if c.assigned_to_id in officers and c.status in ("resolved", "closed"):
            entry(c.assigned_to_id)["resolved"] += 1
        if c.rejected_by_id in officers:
            e = entry(c.rejected_by_id)
            e["rejected"] += 1
            review = c.review or {}
            if review.get("reason") == "appeal":
                e["appealed"] += 1
            if review.get("decision") == "overturned":
                e["overturned"] += 1
            if is_pending(c):
                e["pending_reviews"] += 1
    for e in stats.values():
        decided = e["resolved"] + e["rejected"]
        e["rejection_rate"] = round(e["rejected"] / decided, 3) if decided else 0.0
        e["overturn_rate"] = round(e["overturned"] / e["rejected"], 3) if e["rejected"] else 0.0
    # Most worrying first: overturned rejections, then rejection rate
    return sorted(
        stats.values(), key=lambda e: (-e["overturned"], -e["rejection_rate"], e["name"] or "")
    )


# --- ward rep accountability (shared inbox, API.md §6.14) -----------------------------

REP_ACTIONS = ("comment", "reminder", "escalated", "review_decided", "ward_changed")


def rep_stats(db: Session, viewer: User, ward_id: int | None = None) -> list[dict]:
    """Per ward rep: actions taken, escalations they answered first and how fast.

    An escalation to a ward is "answered" by the first rep of that ward who acts on the
    complaint after it (comment, reminder, escalation to the mayor, review, ward change)."""
    if viewer.role == "ward_rep":
        ward_id = viewer.ward_id
    rep_query = select(User).where(User.role == "ward_rep", User.is_active.is_(True))
    if ward_id is not None:
        rep_query = rep_query.where(User.ward_id == ward_id)
    reps = {u.id: u for u in db.scalars(rep_query)}
    if not reps:
        return []
    stats = {
        rep.id: {
            "user_id": rep.id,
            "name": rep.name,
            "ward_id": rep.ward_id,
            "actions": 0,
            "reminders": 0,
            "escalated_to_mayor": 0,
            "reviews_decided": 0,
            "escalations_answered": 0,
            "avg_response_hours": None,
            "_hours": [],
        }
        for rep in reps.values()
    }
    complaint_query = select(Complaint.id, Complaint.ward_id)
    if ward_id is not None:
        complaint_query = complaint_query.where(Complaint.ward_id == ward_id)
    ward_of = dict(db.execute(complaint_query).all())
    events = db.scalars(
        select(TimelineEvent)
        .where(TimelineEvent.complaint_id.in_(ward_of.keys()))
        .where(TimelineEvent.type.in_(REP_ACTIONS))
        .order_by(TimelineEvent.complaint_id, TimelineEvent.created_at, TimelineEvent.id)
    ).all()
    escalated_at: dict[int, datetime] = {}
    answered: set[int] = set()
    for event in events:
        rep = stats.get(event.actor_id)
        if event.type == "escalated" and (rep is None):
            # by an officer or the scheduler: the ward reps now have to act
            escalated_at.setdefault(event.complaint_id, _aware(event.created_at))
            continue
        if rep is None:
            continue
        rep["actions"] += 1
        if event.type == "reminder":
            rep["reminders"] += 1
        elif event.type == "escalated":
            rep["escalated_to_mayor"] += 1
        elif event.type == "review_decided":
            rep["reviews_decided"] += 1
        start = escalated_at.get(event.complaint_id)
        if start and event.complaint_id not in answered:
            answered.add(event.complaint_id)
            rep["escalations_answered"] += 1
            rep["_hours"].append((_aware(event.created_at) - start).total_seconds() / 3600)
    # Audit / re-report decisions are not on the citizen timeline: count them from the review
    for complaint in db.scalars(
        select(Complaint).where(Complaint.id.in_(ward_of.keys()), Complaint.review.is_not(None))
    ):
        review = complaint.review or {}
        decided_by = stats.get(review.get("decided_by_id"))
        if decided_by and review.get("reason") != "appeal":
            decided_by["reviews_decided"] += 1
    out = []
    for entry in stats.values():
        hours = entry.pop("_hours")
        entry["avg_response_hours"] = round(sum(hours) / len(hours), 1) if hours else None
        out.append(entry)
    return sorted(out, key=lambda e: (e["ward_id"] or 0, e["name"] or ""))
