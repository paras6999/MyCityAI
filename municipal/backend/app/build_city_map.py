"""Draw an APPROXIMATE ward (prabhag) map and road file for a new council from OpenStreetMap roads.

For towns whose official prabhag map is not available yet. The result is clearly marked as
approximate and must be replaced with the council's official map before real use.

    python -m app.build_city_map --roads roads.json --name Gadhinglaj --key gadhinglaj \
        --center 16.2229 74.3479 --wards 11 --seats 2

`roads.json` is an Overpass API answer (`way["highway"](bbox); out geom tags;`).

How: road points are put on a 100 m grid; dense cells around the centre are the built-up town;
its convex outline (plus a 100 m margin) is the town limit. K-means on the road points inside
splits the town into `--wards` parts with a similar amount of streets; each ward is the part of
the town closer to its centre than to any other (a clipped Voronoi cell). Roads inside the limit
are written in the same format as `kagal_roads.geojson`.
"""

import argparse
import json
import math
from collections import deque
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull
from sklearn.cluster import KMeans

DATA = Path(__file__).resolve().parent / "data"
M_PER_DEG = 111_320.0
CELL_M = 100.0


def to_xy(lat, lng, lat0, lng0):
    return (lng - lng0) * M_PER_DEG * math.cos(math.radians(lat0)), (lat - lat0) * M_PER_DEG


def to_ll(x, y, lat0, lng0):
    return lat0 + y / M_PER_DEG, lng0 + x / (M_PER_DEG * math.cos(math.radians(lat0)))


def clip(poly, a, b, c):
    """Keep the part of convex polygon `poly` where a*x + b*y <= c (Sutherland–Hodgman)."""
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        fp, fq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if fp <= 0:
            out.append(p)
        if (fp < 0 < fq) or (fq < 0 < fp):
            t = fp / (fp - fq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def town_outline(points, min_per_cell, max_km):
    """Convex outline of the connected dense area around the centre (0, 0), with a margin."""
    cells: dict[tuple[int, int], int] = {}
    for x, y in points:
        if math.hypot(x, y) <= max_km * 1000:
            key = (math.floor(x / CELL_M), math.floor(y / CELL_M))
            cells[key] = cells.get(key, 0) + 1
    dense = {k for k, n in cells.items() if n >= min_per_cell}
    start = min(dense, key=lambda k: math.hypot(k[0] + 0.5, k[1] + 0.5))
    seen, todo = {start}, deque([start])
    while todo:  # flood fill, allowing one-cell gaps
        cx, cy = todo.popleft()
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                nb = (cx + dx, cy + dy)
                if nb in dense and nb not in seen:
                    seen.add(nb)
                    todo.append(nb)
    corners = np.array(
        [
            ((cx + ox) * CELL_M, (cy + oy) * CELL_M)
            for cx, cy in seen
            for ox in (0, 1)
            for oy in (0, 1)
        ]
    )
    hull = corners[ConvexHull(corners).vertices]
    centre = hull.mean(axis=0)
    grown = [tuple(centre + (p - centre) * (1 + CELL_M / np.linalg.norm(p - centre))) for p in hull]
    return grown, len(seen)


def inside(poly, x, y):
    hit = False
    for i, (x1, y1) in enumerate(poly):
        x2, y2 = poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--roads", required=True)
    ap.add_argument("--name", required=True, help="Town name, e.g. Gadhinglaj")
    ap.add_argument("--key", required=True, help="File prefix, e.g. gadhinglaj")
    ap.add_argument("--center", nargs=2, type=float, required=True, metavar=("LAT", "LNG"))
    ap.add_argument("--wards", type=int, required=True)
    ap.add_argument("--seats", type=int, default=2)
    ap.add_argument("--min-per-cell", type=int, default=4, help="road points per 100 m cell")
    ap.add_argument("--max-km", type=float, default=4.0)
    args = ap.parse_args()

    lat0, lng0 = args.center
    ways = json.loads(Path(args.roads).read_text(encoding="utf-8"))["elements"]
    points = [to_xy(p["lat"], p["lon"], lat0, lng0) for w in ways for p in w.get("geometry", [])]
    outline, n_cells = town_outline(points, args.min_per_cell, args.max_km)

    inner = np.array([p for p in points if inside(outline, *p)])
    km = KMeans(n_clusters=args.wards, n_init=20, random_state=7).fit(inner)
    seeds = km.cluster_centers_
    # number wards from north-west to south-east, row by row (roughly how prabhags are numbered)
    order = sorted(range(len(seeds)), key=lambda i: (-round(seeds[i][1] / 600), seeds[i][0]))

    features = []
    for number, i in enumerate(order, start=1):
        poly = list(outline)
        for j, other in enumerate(seeds):
            if j != i:  # keep points closer to seed i than to seed j
                a, b = other[0] - seeds[i][0], other[1] - seeds[i][1]
                c = (other[0] ** 2 + other[1] ** 2 - seeds[i][0] ** 2 - seeds[i][1] ** 2) / 2
                poly = clip(poly, a, b, c)
        ring = [list(reversed([round(v, 6) for v in to_ll(x, y, lat0, lng0)])) for x, y in poly]
        ring.append(ring[0])
        cx, cy = np.mean(poly, axis=0)
        clat, clng = to_ll(cx, cy, lat0, lng0)
        features.append({
            "type": "Feature",
            "properties": {"number": number, "name": f"Prabhag {number}", "seats": args.seats,
                           "areas": [], "center": [round(clat, 6), round(clng, 6)]},
            "geometry": {"type": "Polygon", "coordinates": [ring]},
        })  # fmt: skip
    wards = {
        "type": "FeatureCollection",
        "source": (
            "APPROXIMATE - not the official ward map. Town limit drawn around the built-up "
            f"area of {args.name} in OpenStreetMap (ODbL) and split into {args.wards} prabhags "
            f"of {args.seats} seats by the MyCityAI team. Replace with the council's official "
            "prabhag map before use."
        ),
        "features": features,
    }

    roads = []
    for w in ways:
        geom = w.get("geometry", [])
        xy = [to_xy(p["lat"], p["lon"], lat0, lng0) for p in geom]
        if len(geom) >= 2 and any(inside(outline, *p) for p in xy):
            roads.append({
                "type": "Feature",
                "properties": {"id": w["id"], "name": w.get("tags", {}).get("name"),
                               "highway": w.get("tags", {}).get("highway")},
                "geometry": {"type": "LineString",
                             "coordinates": [[round(p["lon"], 6), round(p["lat"], 6)]
                                             for p in geom]},
            })  # fmt: skip
    road_fc = {
        "type": "FeatureCollection",
        "source": f"OpenStreetMap contributors (ODbL), roads within the approximate "
        f"{args.name} limit",
        "features": roads,
    }

    (DATA / f"{args.key}_wards.geojson").write_text(
        json.dumps(wards, ensure_ascii=False), encoding="utf-8"
    )
    (DATA / f"{args.key}_roads.geojson").write_text(
        json.dumps(road_fc, ensure_ascii=False), encoding="utf-8"
    )
    edges = zip(outline, outline[1:] + outline[:1], strict=True)
    area = 0.5 * abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in edges))
    sizes = np.bincount(km.labels_, minlength=args.wards)
    print(f"town limit: {area / 1e6:.2f} km2 from {n_cells} dense cells; {len(roads)} roads")
    print(f"road points per ward: min {sizes.min()}, max {sizes.max()}")


if __name__ == "__main__":
    main()
