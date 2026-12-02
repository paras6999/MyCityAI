"""Periodic background jobs: SLA escalation, auto-close and the daily auto-assignment.

Runs inside the API process: fine for one backend worker. With several workers, run the jobs
in exactly one of them (or a separate process) to avoid doing the work twice.
"""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.constants import limit
from app.core.db import SessionLocal
from app.services import complaints as service
from app.services import escalation, notifications, push
from app.services.realtime import hub

logger = logging.getLogger(__name__)


def auto_close_job() -> int:
    """Close complaints resolved too long ago without citizen feedback."""
    with SessionLocal() as db:
        closed = service.close_stale_resolved(db, limit("auto_close_after_resolved_hours"))
        db.commit()
        for complaint in closed:
            db.refresh(complaint)
            _push_status(db, complaint)
            hub.publish(
                "complaint.updated",
                service.to_staff_out(complaint).model_dump(mode="json"),
                department=complaint.department,
                ward_id=complaint.ward_id,
            )
    if closed:
        logger.info("Auto-closed %d resolved complaint(s)", len(closed))
    return len(closed)


def escalation_job() -> int:
    """Escalation Agent: complaints past their deadline move up one level."""
    with SessionLocal() as db:
        escalated = escalation.escalate_overdue(db)
        db.commit()
        for complaint in escalated:
            db.refresh(complaint)
            hub.publish(
                "complaint.escalated",
                service.to_staff_out(complaint).model_dump(mode="json"),
                department=complaint.department,
                ward_id=complaint.ward_id,
            )
    if escalated:
        logger.info("Escalated %d overdue complaint(s)", len(escalated))
    return len(escalated)


def _push_status(db, complaint) -> None:
    """Tell the citizen (and merged reporters) about a status change made by a job."""
    try:
        notification = push.build_status_push(db, complaint, complaint.status, None)
        if notification:
            push.deliver(notification)
    except Exception:  # a push problem must not stop the job
        logger.exception("Push for %s failed", complaint.code)


IST = timezone(timedelta(hours=5, minutes=30))
_last_auto_assign: date | None = None


def auto_assign_job(now: datetime | None = None) -> int:
    """Once a day, from AUTO_ASSIGN_AT (IST) until noon: complaints no officer took are assigned
    to the least busy available officer of the department (API.md §6.4)."""
    global _last_auto_assign
    at = get_settings().auto_assign_at
    if not at:
        return 0
    local = (now or datetime.now(UTC)).astimezone(IST)
    hour, minute = (int(x) for x in at.split(":"))
    start = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if _last_auto_assign == local.date() or not (start <= local < start.replace(hour=12, minute=0)):
        return 0
    with SessionLocal() as db:
        assigned = service.auto_assign_unclaimed(db)
        for complaint, officer in assigned:
            notifications.notify_auto_assigned(db, complaint, officer)
        db.commit()
        # Marked done only after it worked: a failed run is tried again 5 minutes later.
        _last_auto_assign = local.date()
        for complaint, _ in assigned:
            db.refresh(complaint)
            _push_status(db, complaint)
            hub.publish(
                "complaint.updated",
                service.to_staff_out(complaint).model_dump(mode="json"),
                department=complaint.department,
                ward_id=complaint.ward_id,
            )
    if assigned:
        logger.info("Auto-assigned %d complaint(s) nobody took", len(assigned))
    return len(assigned)


JOBS = [escalation_job, auto_close_job, auto_assign_job]


async def _run_forever(interval_seconds: int) -> None:
    while True:
        for job in JOBS:
            try:
                await asyncio.to_thread(job)
            except Exception:
                logger.exception("Scheduled job %s failed", job.__name__)
        await asyncio.sleep(interval_seconds)


def start() -> asyncio.Task | None:
    settings = get_settings()
    if not settings.scheduler_enabled:
        return None
    return asyncio.create_task(_run_forever(settings.scheduler_interval_seconds), name="scheduler")
