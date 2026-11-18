"""Reports for RTS and audit (API.md §6.17)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import require_role
from app.models import Complaint, User
from app.services import rts
from app.services.complaints import staff_scope

router = APIRouter(prefix="/staff/reports", tags=["reports"])
DB = Annotated[Session, Depends(get_db)]
# officer / head: own department; admin and auditor: all
Reader = Annotated[User, Depends(require_role("officer", "dept_head", "admin", "auditor"))]
Month = Annotated[str, Query(pattern=r"^\d{4}-\d{2}$", examples=["2026-11"])]


@router.get("/rts-register")
def rts_register(db: DB, user: Reader, month: Month) -> dict:
    return rts.register(db, staff_scope(select(Complaint), user), month)


@router.get("/rts-register.csv")
def rts_register_csv(db: DB, user: Reader, month: Month) -> Response:
    data = rts.register(db, staff_scope(select(Complaint), user), month)
    return Response(
        content="﻿" + rts.to_csv(data),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="rts-register-{month}.csv"'},
    )
