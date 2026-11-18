"""Dashboard bell: saved reminders and escalations for the signed-in staff member (API.md §6.12)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import require_role
from app.models import User
from app.schemas.notification import StaffNotificationList, StaffNotificationOut
from app.services import notifications as service

router = APIRouter(prefix="/staff/notifications", tags=["staff"])
DB = Annotated[Session, Depends(get_db)]
Staff = Annotated[User, Depends(require_role("officer", "dept_head", "ward_rep", "mayor", "admin"))]


@router.get("", response_model=StaffNotificationList)
def list_notifications(db: DB, user: Staff, unread: bool = False):
    """Newest first (max 50) plus the number still unread."""
    items = service.for_user(db, user, unread_only=unread)
    return StaffNotificationList(
        items=[StaffNotificationOut.model_validate(n) for n in items],
        unread=service.unread_count(db, user),
    )


@router.post("/{notification_id}/read", status_code=204)
def read_one(notification_id: int, db: DB, user: Staff):
    service.mark_read(db, user, notification_id)
    db.commit()
    return Response(status_code=204)


@router.post("/read-all", status_code=204)
def read_all(db: DB, user: Staff):
    service.mark_read(db, user)
    db.commit()
    return Response(status_code=204)
