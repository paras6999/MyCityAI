"""Staff notifications (API.md §6.12)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.common import AwareDatetime


class StaffNotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: Literal["reminder", "escalation", "appeal", "review", "assignment", "rework", "leave"]
    complaint_id: int | None
    title: str
    body: str | None
    read_at: AwareDatetime | None
    created_at: AwareDatetime


class StaffNotificationList(BaseModel):
    items: list[StaffNotificationOut]
    unread: int
