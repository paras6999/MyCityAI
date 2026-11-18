"""Monthly Right to Public Services register (API.md §6.17, docs/Compliance.md §2).

For every complaint received in a month: the time limit, when it was disposed of (resolved or
rejected), whether that was within the limit, delay, escalation and appeals. Plus a summary per
department, which is what an RTS / audit report asks for. Merged reports are counted under the
complaint they were merged into.
"""

import csv
import io
from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import Select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.models import Complaint, Ward

IST = timezone(timedelta(hours=5, minutes=30))
DISPOSED = {"resolved": "resolved", "closed": "resolved", "rejected": "rejected"}


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def month_range(month: str) -> tuple[datetime, datetime]:
    """'2026-11' -> [1 Nov 00:00 IST, 1 Dec 00:00 IST)."""
    try:
        start = datetime.strptime(month, "%Y-%m").replace(tzinfo=IST)
    except ValueError as exc:
        raise APIError(400, "VALIDATION_ERROR", "month must look like 2026-11") from exc
    end = (start + timedelta(days=32)).replace(day=1)
    return start, end


def _row(c: Complaint, wards: dict[int, Ward], now: datetime) -> dict:
    created = _aware(c.created_at)
    due = created + timedelta(hours=c.sla_hours)  # the notified limit, before any escalation
    outcome = DISPOSED.get(c.status, "pending")
    disposed = None
    if outcome == "resolved":
        disposed = _aware(c.resolved_at)
    elif outcome == "rejected":
        disposed = _aware(c.rejected_at)
    reference = disposed or now
    in_time = reference <= due
    review = c.review or {}
    appeal_level = review.get("level", 1) if review.get("appealed") else 0
    ward = wards.get(c.ward_id) if c.ward_id else None
    return {
        "code": c.code,
        "received_at": created,
        "category": c.category,
        "department": c.department,
        "ward": ward.number if ward else None,
        "designated_officer": c.assigned_to.name if c.assigned_to else None,
        "time_limit_hours": c.sla_hours,
        "due_at": due,
        "outcome": outcome,
        "disposed_at": disposed,
        "within_time_limit": in_time,
        "hours_taken": round((reference - created).total_seconds() / 3600, 1),
        "delay_hours": max(0.0, round((reference - due).total_seconds() / 3600, 1)),
        "escalation_level": c.escalation_level,
        "reports": c.duplicate_count + 1,
        "appeal_level": appeal_level,
        "appeal_decision": review.get("decision") if appeal_level else None,
    }


def register(db: Session, scoped: Select, month: str) -> dict:
    start, end = month_range(month)
    now = datetime.now(UTC)
    complaints = db.scalars(
        scoped.where(
            Complaint.created_at >= start,
            Complaint.created_at < end,
            Complaint.status != "merged",
        ).order_by(Complaint.created_at)
    ).all()
    wards = {w.id: w for w in db.query(Ward).all()}
    rows = [_row(c, wards, now) for c in complaints]

    summary: dict[str, dict] = {}
    for r in rows:
        s = summary.setdefault(
            r["department"],
            {
                "department": r["department"],
                "received": 0,
                "disposed_in_time": 0,
                "disposed_late": 0,
                "pending_in_time": 0,
                "pending_late": 0,
                "rejected": 0,
                "first_appeals": 0,
                "second_appeals": 0,
                "appeals_accepted": 0,
            },
        )
        s["received"] += 1
        state = "disposed" if r["outcome"] != "pending" else "pending"
        s[f"{state}_{'in_time' if r['within_time_limit'] else 'late'}"] += 1
        s["rejected"] += r["outcome"] == "rejected"
        s["first_appeals"] += r["appeal_level"] >= 1
        s["second_appeals"] += r["appeal_level"] == 2
        s["appeals_accepted"] += r["appeal_decision"] == "overturned"
    for s in summary.values():
        disposed = s["disposed_in_time"] + s["disposed_late"]
        s["in_time_rate"] = round(s["disposed_in_time"] / disposed, 3) if disposed else None
    return {
        "month": month,
        "generated_at": now,
        "summary": sorted(summary.values(), key=lambda s: s["department"]),
        "items": rows,
    }


COLUMNS = [
    "code", "received_at", "category", "department", "ward", "designated_officer",
    "time_limit_hours", "due_at", "outcome", "disposed_at", "within_time_limit", "hours_taken",
    "delay_hours", "escalation_level", "reports", "appeal_level", "appeal_decision",
]  # fmt: skip


SUMMARY_COLUMNS = [
    "department", "received", "disposed_in_time", "disposed_late", "pending_in_time",
    "pending_late", "rejected", "first_appeals", "second_appeals", "appeals_accepted",
    "in_time_rate",
]  # fmt: skip


def to_csv(data: dict) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [f"RTS register {data['month']}", f"generated {data['generated_at']:%Y-%m-%d %H:%M} UTC"]
    )
    writer.writerow(COLUMNS)
    for r in data["items"]:
        writer.writerow([
            v.astimezone(IST).strftime("%Y-%m-%d %H:%M") if isinstance(v, datetime)
            else ("yes" if v is True else "no" if v is False else v)
            for v in (r[c] for c in COLUMNS)
        ])  # fmt: skip
    writer.writerow([])
    writer.writerow(SUMMARY_COLUMNS)
    for s in data["summary"]:
        writer.writerow([s[k] for k in SUMMARY_COLUMNS])
    return out.getvalue()
