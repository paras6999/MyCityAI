from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditEntryOut(BaseModel):
    """One audit-trail row (API.md §6.15)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    at: datetime
    actor_id: int | None
    actor_role: str | None
    actor_name: str | None
    action: str
    method: str | None
    route: str | None
    entity_type: str | None
    entity_id: str | None
    status_code: int | None
    ip: str | None
    user_agent: str | None
    details: dict | None
    prev_hash: str
    hash: str


class AuditVerifyOut(BaseModel):
    ok: bool
    checked: int
    first_bad_id: int | None = None
    last_hash: str | None = None
