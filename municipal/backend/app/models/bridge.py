from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class BridgeEvent(Base):
    """Text-only event received from the police system (API.md §11.1). Never images or video."""

    __tablename__ = "bridge_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Police-side id; unique so a resent event is not applied twice
    event_id: Mapped[str] = mapped_column(String(64), unique=True)
    type: Mapped[str] = mapped_column(String(20))  # road_closure | road_reopened | infra_issue
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    # What the event caused here
    announcement_id: Mapped[int | None] = mapped_column(ForeignKey("announcements.id"))
    complaint_id: Mapped[int | None] = mapped_column(ForeignKey("complaints.id"))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BridgeStats(Base):
    """Aggregated, anonymous monthly statistics from the police system (API.md §11.2)."""

    __tablename__ = "bridge_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period: Mapped[str] = mapped_column(String(7), unique=True)  # "2026-09"; resend replaces
    accident_hotspots: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    congestion: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class InsightRecommendation(Base):
    """What to improve at an accident hotspot (API.md §9), derived from bridge statistics."""

    __tablename__ = "insight_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(String(300))
    actions: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | actioned
    # Work order created from it, and the month that happened (for before / after counts)
    complaint_id: Mapped[int | None] = mapped_column(ForeignKey("complaints.id"))
    actioned_period: Mapped[str | None] = mapped_column(String(7))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
