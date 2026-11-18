"""Infrastructure insights (API.md §9): the city for everyone, a ward rep their ward.
Work orders from recommendations: the Chief Officer / Commissioner (admin) only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import APIError
from app.core.security import require_role
from app.models import InsightRecommendation, User
from app.schemas.complaint import ComplaintOut
from app.services import complaints as complaint_service
from app.services import insights as service
from app.services.realtime import hub

router = APIRouter(prefix="/insights", tags=["insights"])
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[
    User, Depends(require_role("dept_head", "ward_rep", "mayor", "admin", "auditor"))
]
# Work orders from recommendations go to any department: the Chief Officer / Commissioner
CityWide = Annotated[User, Depends(require_role("admin"))]
Period = Annotated[str | None, Query(pattern=r"^[0-9]{4}-[0-9]{2}$")]


def _ward(user: User) -> int | None:
    return user.ward_id if user.role == "ward_rep" else None


@router.get("/hotspots")
def hotspots(db: DB, user: Reader, period: Period = None) -> dict:
    """Accident hotspots: one month, or the last three months with data."""
    return {"items": service.hotspots(db, period, _ward(user))}


@router.get("/congestion")
def congestion(db: DB, user: Reader, period: Period = None) -> dict:
    """Slow roads (city-wide: roads are not tied to one ward)."""
    return {"items": service.congestion(db, period)}


@router.get("/recommendations")
def recommendations(db: DB, user: Reader) -> dict:
    return {"items": service.recommendations(db, _ward(user))}


@router.post(
    "/recommendations/{recommendation_id}/work-order", status_code=201, response_model=ComplaintOut
)
def create_work_order(recommendation_id: int, db: DB, user: CityWide):
    """Creates a `staff`-source complaint for the right department."""
    rec = db.get(InsightRecommendation, recommendation_id)
    if rec is None:
        raise APIError(
            404, "RECOMMENDATION_NOT_FOUND", f"Recommendation {recommendation_id} not found"
        )
    complaint = service.create_work_order(db, rec, user)
    db.commit()
    db.refresh(complaint)
    out = complaint_service.to_staff_out(complaint)
    hub.publish(
        "complaint.created",
        out.model_dump(mode="json"),
        department=complaint.department,
        ward_id=complaint.ward_id,
    )
    return out


@router.get("/impact/{location_id}")
def impact(location_id: str, db: DB, user: Reader) -> dict:
    """Accident counts before and after the work order at one place."""
    return service.impact(db, location_id)
