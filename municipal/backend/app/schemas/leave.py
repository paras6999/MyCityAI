"""Officer leave requests (API.md §6.18)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import AwareDatetime, Department

LeaveStatus = Literal["pending", "approved", "rejected", "cancelled"]


class LeaveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date  # inclusive
    reason: str = Field(min_length=3, max_length=500)


class LeaveDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=500)


class PersonRef(BaseModel):
    id: int
    name: str | None


class LeaveOut(BaseModel):
    id: int
    officer: PersonRef
    department: Department | None
    start_date: date
    end_date: date
    days: int
    reason: str
    status: LeaveStatus
    decided_by: PersonRef | None
    decided_at: AwareDatetime | None
    decision_note: str | None
    created_at: AwareDatetime
