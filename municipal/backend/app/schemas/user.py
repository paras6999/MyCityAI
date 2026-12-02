from datetime import date

from pydantic import BaseModel, ConfigDict

from app.schemas.common import AwareDatetime, Department, Language, Role


class UserOut(BaseModel):
    """API.md §3.1 User"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None
    phone: str | None
    role: Role
    department: Department | None
    ward_id: int | None
    language: Language
    created_at: AwareDatetime
    blocked_at: AwareDatetime | None = None
    blocked_reason: str | None = None
    # Staff list (API.md §6.7), officers only: on leave = false; complaints they still have open
    available: bool | None = None
    open_complaints: int | None = None
    # last day of the approved leave covering today (API.md §6.18), else null
    on_leave_until: date | None = None


class AvailabilityIn(BaseModel):
    """PATCH /staff/users/{id} (API.md §6.7): mark an officer on leave / back."""

    model_config = ConfigDict(extra="forbid")

    available: bool


class UserUpdate(BaseModel):
    """PATCH /auth/me — every field optional."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    language: Language | None = None
    ward_id: int | None = None


class WardRepOut(BaseModel):
    id: int
    name: str | None


class WardOut(BaseModel):
    """API.md §3.2 Ward (KMC 2025 prabhag)"""

    id: int
    number: int
    name: str
    # First ward rep; kept for older clients. Use `reps` (4 per ward, 5 in ward 20).
    rep_user_id: int | None
    seats: int = 4
    areas: list[str] = []
    center: dict[str, float] | None = None
    reps: list[WardRepOut] = []
