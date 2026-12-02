"""Officer leave requests (API.md §6.18)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import APIError
from app.core.security import require_role
from app.models import LeaveRequest, User
from app.schemas.common import ItemList
from app.schemas.leave import LeaveDecisionIn, LeaveIn, LeaveOut, LeaveStatus, PersonRef
from app.services import leave as service

router = APIRouter(prefix="/staff/leave", tags=["staff"])
DB = Annotated[Session, Depends(get_db)]
Officer = Annotated[User, Depends(require_role("officer"))]
Reader = Annotated[User, Depends(require_role("officer", "dept_head", "admin"))]
Head = Annotated[User, Depends(require_role("dept_head", "admin"))]
LIST_LIMIT = 100


def _ref(db: Session, user_id: int | None) -> PersonRef | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return PersonRef(id=user_id, name=user.name if user else None)


def _out(db: Session, leave: LeaveRequest) -> LeaveOut:
    return LeaveOut(
        id=leave.id,
        officer=_ref(db, leave.officer_id),
        department=leave.department,
        start_date=leave.start_date,
        end_date=leave.end_date,
        days=(leave.end_date - leave.start_date).days + 1,
        reason=leave.reason,
        status=leave.status,
        decided_by=_ref(db, leave.decided_by_id),
        decided_at=leave.decided_at,
        decision_note=leave.decision_note,
        created_at=leave.created_at,
    )


def _get(db: Session, leave_id: int) -> LeaveRequest:
    leave = db.get(LeaveRequest, leave_id)
    if leave is None:
        raise APIError(404, "NOT_FOUND", "Leave request not found")
    return leave


@router.post("", response_model=LeaveOut, status_code=201)
def request_leave(body: LeaveIn, db: DB, user: Officer):
    leave = service.request(db, user, body.start_date, body.end_date, body.reason)
    db.commit()
    return _out(db, leave)


@router.get("", response_model=ItemList[LeaveOut])
def list_leave(db: DB, user: Reader, status: LeaveStatus | None = None):
    """Officer: their own. Head of department: their department. Admin: everyone."""
    stmt = select(LeaveRequest)
    if user.role == "officer":
        stmt = stmt.where(LeaveRequest.officer_id == user.id)
    elif user.role == "dept_head":
        stmt = stmt.where(LeaveRequest.department == user.department)
    if status:
        stmt = stmt.where(LeaveRequest.status == status)
    stmt = stmt.order_by(LeaveRequest.start_date.desc(), LeaveRequest.id.desc()).limit(LIST_LIMIT)
    return ItemList(items=[_out(db, leave) for leave in db.scalars(stmt)])


@router.post("/{leave_id}/decide", response_model=LeaveOut)
def decide_leave(leave_id: int, body: LeaveDecisionIn, db: DB, user: Head):
    leave = service.decide(db, _get(db, leave_id), user, body.decision, body.note)
    db.commit()
    return _out(db, leave)


@router.post("/{leave_id}/cancel", response_model=LeaveOut)
def cancel_leave(leave_id: int, db: DB, user: Officer):
    leave = service.cancel(db, _get(db, leave_id), user)
    db.commit()
    return _out(db, leave)
