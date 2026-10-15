from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import User, Ward
from app.schemas.user import WardOut, WardRepOut
from app.services import geo

router = APIRouter(prefix="/wards", tags=["wards"])


@router.get("")
def list_wards(db: Annotated[Session, Depends(get_db)]) -> dict[str, list[WardOut]]:
    """Public list of wards (citizen app ward picker, dashboard filters)."""
    reps: dict[int, list[WardRepOut]] = {}
    for user in db.scalars(
        select(User)
        .where(User.role == "ward_rep", User.is_active.is_(True))
        .order_by(User.username)
    ):
        reps.setdefault(user.ward_id, []).append(WardRepOut(id=user.id, name=user.name))
    wards = db.scalars(select(Ward).order_by(Ward.number)).all()
    return {
        "items": [
            WardOut(
                id=w.id,
                number=w.number,
                name=w.name,
                rep_user_id=reps[w.id][0].id if reps.get(w.id) else None,
                seats=w.seats,
                areas=w.areas or [],
                center={"lat": w.center_lat, "lng": w.center_lng} if w.center_lat else None,
                reps=reps.get(w.id, []),
            )
            for w in wards
        ]
    }


@router.get("/boundaries")
def ward_boundaries() -> dict:
    """Official KMC 2025 ward boundaries as GeoJSON (public; maps in the app and dashboard).
    Feature properties: number, name, seats, areas, center [lat, lng]."""
    return geo.geojson()


@router.get("/locate")
def locate_point(lat: float, lng: float) -> dict:
    """Which ward a point is in (citizen app: "You are in Prabhag 12"). `ward: null` outside
    KMC limits."""
    hit = geo.locate(lat, lng)
    if hit is None:
        return {"ward": None, "inside_city": False}
    return {
        "ward": hit.number,
        "inside_city": True,
        "border_distance_m": round(hit.border_distance_m, 1),
    }
