"""Police → Municipal bridge payloads (API.md §11, shared/bridge-schema/).

Strict on purpose: unknown fields are rejected, so images, video, faces, number plates or
personal data cannot be slipped in under a new name.
"""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BridgeLocation(_Strict):
    lat: Annotated[float, Field(ge=-90, le=90)]
    lng: Annotated[float, Field(ge=-180, le=180)]
    area: Annotated[str, Field(max_length=120)] | None = None


class BridgeDetails(_Strict):
    reason: Literal["accident", "event", "construction", "flooding", "other"] | None = None
    until: AwareDatetime | None = None
    diversion: Annotated[str, Field(max_length=200)] | None = None
    related_event_id: Annotated[str, Field(max_length=64)] | None = None
    issue: (
        Literal["waterlogging", "fallen_tree", "broken_signal", "pothole", "road_damage"] | None
    ) = None


class BridgeEventIn(_Strict):
    event_id: Annotated[str, Field(min_length=1, max_length=64)]
    type: Literal["road_closure", "road_reopened", "infra_issue"]
    occurred_at: AwareDatetime
    location: BridgeLocation
    affected_ward_ids: Annotated[list[int], Field(max_length=20)] = []
    details: BridgeDetails


class Hotspot(_Strict):
    location_id: Annotated[str, Field(max_length=64)]
    name: Annotated[str, Field(max_length=120)]
    lat: float
    lng: float
    accidents: Annotated[int, Field(ge=0)]
    peak_hours: Annotated[str, Field(pattern=r"^[0-9]{2}-[0-9]{2}$")] | None = None


class Congestion(_Strict):
    road: Annotated[str, Field(max_length=120)]
    peak_windows: list[Annotated[str, Field(pattern=r"^[0-9]{2}-[0-9]{2}$")]]
    avg_speed_kmph: Annotated[float, Field(ge=0)]


class BridgeStatsIn(_Strict):
    period: Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}$")]
    accident_hotspots: list[Hotspot]
    congestion: list[Congestion]


class EventAccepted(BaseModel):
    accepted: bool = True
    event_id: str


class StatsAccepted(BaseModel):
    accepted: bool = True
