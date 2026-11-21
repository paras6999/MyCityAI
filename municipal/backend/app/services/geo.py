"""Which ward (prabhag) a GPS point is in, from the ward map of this deployment's city
(app/core/city.py).

KMC: `app/data/kolhapur_wards.geojson`, digitised from the State Election Commission's final
ward formation map and aligned to satellite imagery (about 20-40 m accurate).
Kagal: `app/data/kagal_wards.geojson`, APPROXIMATE prabhags drawn by the team until the council
gives its official map. Plain point-in-polygon, no GIS library needed.
"""

import json
import math
from dataclasses import dataclass
from functools import lru_cache

from app.core import city

# A point this close outside the city line still counts (digitising error, GPS drift).
OUTSIDE_TOLERANCE_M = 60
EARTH_M_PER_DEG = 111_320


@dataclass(frozen=True)
class WardShape:
    number: int
    name: str
    seats: int
    areas: tuple[str, ...]
    center: tuple[float, float]  # lat, lng
    ring: tuple[tuple[float, float], ...]  # (lng, lat), closed
    bbox: tuple[float, float, float, float]  # min lng, min lat, max lng, max lat


@dataclass(frozen=True)
class WardHit:
    number: int
    # Distance from the point to the nearest ward line; small = maybe the next ward
    border_distance_m: float
    inside: bool  # False = just outside the city line, within the tolerance


@lru_cache
def load_shapes() -> tuple[WardShape, ...]:
    data = json.loads(city.current().wards_file.read_text(encoding="utf-8"))
    shapes = []
    for feature in data["features"]:
        props = feature["properties"]
        ring = tuple((float(x), float(y)) for x, y in feature["geometry"]["coordinates"][0])
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        shapes.append(
            WardShape(
                number=int(props["number"]),
                name=props["name"],
                seats=int(props["seats"]),
                areas=tuple(props.get("areas", [])),
                center=(float(props["center"][0]), float(props["center"][1])),
                ring=ring,
                bbox=(min(xs), min(ys), max(xs), max(ys)),
            )
        )
    return tuple(sorted(shapes, key=lambda s: s.number))


@lru_cache
def geojson() -> dict:
    """The boundaries as served by GET /wards/boundaries."""
    return json.loads(city.current().wards_file.read_text(encoding="utf-8"))


def _inside(lng: float, lat: float, ring) -> bool:
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        if (y1 > lat) != (y2 > lat) and lng < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def _edge_distance_m(lng: float, lat: float, ring) -> float:
    """Shortest distance (m) from the point to the polygon outline (local flat projection)."""
    kx = EARTH_M_PER_DEG * math.cos(math.radians(lat))
    ky = EARTH_M_PER_DEG
    best = math.inf
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        ax, ay = (x1 - lng) * kx, (y1 - lat) * ky
        bx, by = (x2 - lng) * kx, (y2 - lat) * ky
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        t = 0.0 if length2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length2))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def locate(lat: float, lng: float) -> WardHit | None:
    """Ward containing the point; None when it is outside the city limits (beyond the tolerance)."""
    shapes = load_shapes()
    for shape in shapes:
        x0, y0, x1, y1 = shape.bbox
        if x0 <= lng <= x1 and y0 <= lat <= y1 and _inside(lng, lat, shape.ring):
            return WardHit(shape.number, _edge_distance_m(lng, lat, shape.ring), True)
    # Not inside any ward: accept it if it is right next to the city line
    margin = OUTSIDE_TOLERANCE_M / EARTH_M_PER_DEG * 1.1
    nearest: tuple[float, WardShape] | None = None
    for shape in shapes:
        x0, y0, x1, y1 = shape.bbox
        if x0 - margin <= lng <= x1 + margin and y0 - margin <= lat <= y1 + margin:
            distance = _edge_distance_m(lng, lat, shape.ring)
            if nearest is None or distance < nearest[0]:
                nearest = (distance, shape)
    if nearest and nearest[0] <= OUTSIDE_TOLERANCE_M:
        return WardHit(nearest[1].number, nearest[0], False)
    from app.core.config import get_settings

    if get_settings().demo_any_location and shapes:
        # Demo only (DEMO_ANY_LOCATION=true): a report from anywhere goes to the nearest ward,
        # flagged as outside (inside=False), so the app can be shown away from the city.
        distance, shape = min(((_edge_distance_m(lng, lat, s.ring), s) for s in shapes),
                              key=lambda pair: pair[0])  # fmt: skip
        return WardHit(shape.number, distance, False)
    return None
