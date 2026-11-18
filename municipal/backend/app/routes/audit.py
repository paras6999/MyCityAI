"""Audit trail for the commissioner / chief officer and auditors (API.md §6.15)."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import require_role
from app.models import User
from app.schemas.audit import AuditEntryOut, AuditVerifyOut
from app.schemas.common import Page
from app.services import audit

router = APIRouter(prefix="/audit", tags=["audit"])
IST = timezone(timedelta(hours=5, minutes=30))
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_role("admin", "auditor"))]
MAX_CSV_ROWS = 100_000


def _range(since: date | None, until: date | None) -> tuple[datetime | None, datetime | None]:
    """Dates are Indian calendar days; `until` is inclusive."""
    start = datetime.combine(since, time.min, tzinfo=IST) if since else None
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=IST) if until else None
    return start, end


@router.get("/log", response_model=Page[AuditEntryOut])
def list_log(
    db: DB,
    user: Reader,
    actor: str | None = None,
    action: str | None = None,
    entity_id: str | None = None,
    since: date | None = None,
    until: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
):
    start, end = _range(since, until)
    stmt = audit.query(db, actor=actor, action=action, entity_id=entity_id, since=start, until=end)
    rows, total = audit.page(db, stmt, page, page_size)
    return Page[AuditEntryOut](
        items=[AuditEntryOut.model_validate(r) for r in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/log.csv")
def export_log(
    db: DB,
    user: Reader,
    actor: str | None = None,
    action: str | None = None,
    entity_id: str | None = None,
    since: date | None = None,
    until: date | None = None,
):
    """Oldest first, with the hashes, so an auditor can re-check the chain offline."""
    from app.models import AuditLog

    start, end = _range(since, until)
    stmt = audit.query(db, actor=actor, action=action, entity_id=entity_id, since=start, until=end)
    rows = db.scalars(stmt.order_by(AuditLog.id).limit(MAX_CSV_ROWS))
    name = f"mycityai-audit-{(since or 'all')}-{(until or 'now')}.csv"
    return Response(
        content="﻿" + audit.to_csv(rows),  # BOM: Excel opens Marathi text correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/verify", response_model=AuditVerifyOut)
def verify_log(db: DB, user: Reader):
    """Re-computes every hash. `ok: false` means a row was changed or deleted."""
    return audit.verify(db)
