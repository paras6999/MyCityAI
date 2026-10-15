from sqlalchemy import JSON, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Ward(Base):
    __tablename__ = "wards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    number: Mapped[int] = mapped_column(Integer, unique=True)
    name: Mapped[str] = mapped_column(String(120))
    # Corporators elected in this ward (KMC 2025: 4 per prabhag, 5 in ward 20)
    seats: Mapped[int] = mapped_column(Integer, default=4, server_default="4")
    # Localities in the ward (approximate, for people who do not know ward numbers)
    areas: Mapped[list[str] | None] = mapped_column(JSON)
    # A point well inside the ward (map label). Complaints are assigned with the official
    # boundaries in app/data/kolhapur_wards.geojson (services/geo.py), not with this point.
    center_lat: Mapped[float | None] = mapped_column(Float)
    center_lng: Mapped[float | None] = mapped_column(Float)
