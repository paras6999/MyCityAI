"""Same-road complaints (API.md §6.16): find open complaints of the same problem on the same road
and SUGGEST grouping them; an officer decides and merges them into one work order.

Roads come from the city's offline road map (app/core/city.py, OpenStreetMap). Ways that touch
and have the same name (or are both unnamed and of the same class) form one road. A complaint
belongs to the nearest road within SNAP_M. Without a road map (KMC today) complaints of the same
type within FALLBACK_GAP_M of each other are suggested instead.
"""

import json
import math
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import city
from app.core.errors import APIError
from app.models import Complaint, User

SNAP_M = 35  # GPS accuracy limit is 30 m
JUNCTION_M = 3
GROUP_GAP_M = 500  # along one road, reports further apart than this are separate jobs
FALLBACK_GAP_M = 250
OPEN = ("new", "assigned", "in_progress", "reopened")
MAX_MERGE = 50
M = 111_320


@dataclass(frozen=True)
class Segment:
    key: str
    name: str | None
    a: tuple[float, float]  # lng, lat
    b: tuple[float, float]


@dataclass(frozen=True)
class RoadHit:
    key: str
    name: str | None
    distance_m: float


def _norm(name: str) -> str:
    return " ".join(name.lower().replace("galli", "gali").split())


@lru_cache
def load_segments() -> tuple[Segment, ...]:
    """Split the road map into straight segments, each tagged with its road key."""
    path = city.current().roads_file
    if path is None or not path.exists():
        return ()
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    parent = {i: i for i in range(len(features))}

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def identity(f: dict) -> str:
        name = f["properties"].get("name")
        return f"n:{_norm(name)}" if name else f"h:{f['properties'].get('highway')}"

    # ways that share a point and the same identity are one road
    by_point: dict[tuple[float, float], list[int]] = {}
    for i, f in enumerate(features):
        for x, y in f["geometry"]["coordinates"]:
            by_point.setdefault((x, y), []).append(i)
    for members in by_point.values():
        for j in members[1:]:
            if identity(features[j]) == identity(features[members[0]]):
                parent[find(j)] = find(members[0])
    # named roads: every part with the same name is one road, even if not drawn connected
    first_named: dict[str, int] = {}
    for i, f in enumerate(features):
        ident = identity(f)
        if ident.startswith("n:"):
            if ident in first_named:
                parent[find(i)] = find(first_named[ident])
            else:
                first_named[ident] = i

    segments = []
    for i, f in enumerate(features):
        root = features[find(i)]
        key = f"osm:{root['properties']['id']}"
        name = f["properties"].get("name")
        coords = [tuple(p) for p in f["geometry"]["coordinates"]]
        for a, b in zip(coords, coords[1:], strict=False):
            segments.append(Segment(key, name, a, b))
    return tuple(segments)


def _segment_distance_m(lng: float, lat: float, s: Segment) -> float:
    kx = M * math.cos(math.radians(lat))
    ax, ay = (s.a[0] - lng) * kx, (s.a[1] - lat) * M
    bx, by = (s.b[0] - lng) * kx, (s.b[1] - lat) * M
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length2))
    return math.hypot(ax + t * dx, ay + t * dy)


def nearest_road(lat: float, lng: float) -> RoadHit | None:
    """The road a point is on (within SNAP_M), or None (no road map / off the roads)."""
    margin = SNAP_M / M * 1.5
    best: tuple[float, Segment] | None = None
    for s in load_segments():
        if not (
            min(s.a[0], s.b[0]) - margin <= lng <= max(s.a[0], s.b[0]) + margin
            and min(s.a[1], s.b[1]) - margin <= lat <= max(s.a[1], s.b[1]) + margin
        ):
            continue
        d = _segment_distance_m(lng, lat, s)
        # at a junction (about the same distance) prefer the named road
        if (
            best is None
            or d < best[0] - JUNCTION_M
            or (d <= best[0] + JUNCTION_M and s.name and not best[1].name)
        ):
            best = (d, s)
    if best is None or best[0] > SNAP_M:
        return None
    # a road's name may only be on some of its parts
    name = best[1].name or next(
        (s.name for s in load_segments() if s.key == best[1].key and s.name), None
    )
    return RoadHit(best[1].key, name, best[0])


def assign_road(complaint: Complaint) -> None:
    hit = nearest_road(complaint.lat, complaint.lng)
    complaint.road_key = hit.key if hit else None
    complaint.road_name = hit.name if hit else None


def distance_m(a: Complaint, b: Complaint) -> float:
    kx = M * math.cos(math.radians(a.lat))
    return math.hypot((a.lat - b.lat) * M, (a.lng - b.lng) * kx)


def _chains(items: list[Complaint], gap: float) -> list[list[Complaint]]:
    """Single-link clusters: complaints closer than `gap` (directly or through others)."""
    groups: list[list[Complaint]] = []
    for c in sorted(items, key=lambda x: x.id):
        joined = [g for g in groups if any(distance_m(c, o) <= gap for o in g)]
        merged = [c]
        for g in joined:
            merged.extend(g)
            groups.remove(g)
        groups.append(merged)
    return groups


def suggestions(db: Session, scope_stmt) -> list[dict]:
    """Groups of 2+ open complaints, same category, same road (or close together without a road
    map). `scope_stmt` is the staff-scoped complaint query. Biggest groups first."""
    rows = list(
        db.scalars(scope_stmt.where(Complaint.status.in_(OPEN), Complaint.merged_into_id.is_(None)))
    )
    buckets: dict[tuple[str, str], list[Complaint]] = {}
    for c in rows:
        if c.road_key:
            buckets.setdefault((c.category, c.road_key), []).append(c)
        elif not load_segments():
            buckets.setdefault((c.category, "near"), []).append(c)
    groups = []
    for (category, road_key), items in buckets.items():
        gap = FALLBACK_GAP_M if road_key == "near" else GROUP_GAP_M
        for chain in _chains(items, gap):
            if len(chain) < 2:
                continue
            chain.sort(key=lambda c: (-c.priority_score, c.created_at))
            span = max(distance_m(a, b) for a in chain for b in chain)
            groups.append(
                {
                    "road_key": None if road_key == "near" else road_key,
                    "road_name": next((c.road_name for c in chain if c.road_name), None),
                    "category": category,
                    "department": chain[0].department,
                    "span_m": round(span),
                    "complaints": chain,
                }
            )
    groups.sort(key=lambda g: (-len(g["complaints"]), g["span_m"]))
    return groups


def merge(db: Session, main: Complaint, others: list[Complaint], actor: User, note: str) -> None:
    """The officer's decision: `others` become reports of `main` (one work order). Their citizens
    follow `main` (status pushes, API.md §10.2) and keep their own complaint numbers. Caller
    commits."""
    from app.services.complaints import _now, add_event, rescore

    if main.status not in OPEN:
        raise APIError(409, "INVALID_STATUS_TRANSITION", "The main complaint must be open")
    if not others:
        raise APIError(400, "VALIDATION_ERROR", "Choose at least one other complaint")
    if len(others) > MAX_MERGE:
        raise APIError(400, "VALIDATION_ERROR", f"At most {MAX_MERGE} complaints at once")
    for other in others:
        if other.id == main.id:
            raise APIError(400, "VALIDATION_ERROR", "A complaint cannot be merged into itself")
        if other.status not in OPEN or other.merged_into_id is not None:
            raise APIError(409, "INVALID_STATUS_TRANSITION", f"{other.code} is not open")
        if other.department != main.department:
            raise APIError(400, "VALIDATION_ERROR", f"{other.code} belongs to another department")
    road = main.road_name or "the same road"
    for other in others:
        other.status = "merged"
        other.merged_into_id = main.id
        other.updated_at = _now()
        add_event(
            db, other, "merged", actor, to_status="merged",
            note=f"Grouped into {main.code} ({road}) by the department: {note}",
        )  # fmt: skip
        main.duplicate_count += 1
    rescore(main)
    main.updated_at = _now()
    codes = ", ".join(o.code for o in others)
    add_event(
        db, main, "merged", actor,
        note=f"{len(others)} report(s) on {road} grouped into this work order ({codes}): {note}",
    )  # fmt: skip


def backfill(db: Session) -> int:
    """Set the road of complaints that have none (after adding a road map)."""
    changed = 0
    for c in db.scalars(select(Complaint).where(Complaint.road_key.is_(None))):
        assign_road(c)
        changed += c.road_key is not None
    db.commit()
    return changed
