"""Stand-in for the police system until police/backend exists (Phase 9): sends signed sample
messages to the bridge (API.md §11). Run from municipal/backend with the backend running:

    python -m app.simulate_bridge stats            # 3 months of accident hotspots + congestion
    python -m app.simulate_bridge closure          # road closed at Dabholkar Corner (2 hours)
    python -m app.simulate_bridge reopen           # ... and open again
    python -m app.simulate_bridge issue --issue fallen_tree

All numbers are made up for the demo; nothing here comes from real police data.
"""

import argparse
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta

import httpx

from app.core.config import get_settings

# (location_id, name, lat, lng, accidents per month oldest -> newest, peak hours)
HOTSPOTS = [
    ("dabholkar-corner", "Dabholkar Corner", 16.7035, 74.2433, (4, 5, 5), "19-21"),
    ("rajaram-road", "Rajaram Road", 16.6967, 74.2275, (3, 2, 4), "18-20"),
    ("mahadwar-road", "Mahadwar Road", 16.6979, 74.2215, (2, 3, 1), "09-11"),
    ("tarabai-park", "Tarabai Park", 16.7105, 74.2335, (1, 2, 1), "17-19"),
    ("shivaji-university-road", "Shivaji University Road", 16.6795, 74.2545, (2, 1, 3), "21-23"),
]
CONGESTION = [
    ("Station Road", ["09-11", "18-20"], 8),
    ("Mahadwar Road", ["10-12", "17-20"], 10),
    ("Rajaram Road", ["18-20"], 14),
    ("Tarabai Road", ["09-10"], 18),
]
CLOSURE_ID = "sim-closure-dabholkar"


def send(base: str, path: str, payload: dict) -> None:
    body = json.dumps(payload).encode()
    key = get_settings().bridge_api_key
    headers = {
        "Content-Type": "application/json",
        "X-Bridge-Key": key,
        "X-Bridge-Signature": "sha256=" + hmac.new(key.encode(), body, hashlib.sha256).hexdigest(),
        "X-Bridge-Timestamp": str(int(time.time())),
    }
    response = httpx.post(f"{base}/api/v1/bridge/{path}", content=body, headers=headers, timeout=20)
    print(response.status_code, response.text[:200])
    response.raise_for_status()


def months_back(count: int) -> list[str]:
    """The last `count` finished months, oldest first: ["2026-08", "2026-09", "2026-10"]."""
    first = datetime.now(UTC).replace(day=1)
    periods = []
    for _ in range(count):
        first = (first - timedelta(days=1)).replace(day=1)
        periods.append(first.strftime("%Y-%m"))
    return periods[::-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("what", choices=["stats", "closure", "reopen", "issue"])
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--issue", default="fallen_tree")
    args = parser.parse_args()
    now = datetime.now(UTC)
    corner = {"lat": 16.7035, "lng": 74.2433, "area": "Dabholkar Corner"}

    if args.what == "stats":
        for index, period in enumerate(months_back(3)):
            send(args.url, "stats", {
                "period": period,
                "accident_hotspots": [
                    {"location_id": i, "name": n, "lat": lat, "lng": lng,
                     "accidents": counts[index], "peak_hours": peak}
                    for i, n, lat, lng, counts, peak in HOTSPOTS
                ],
                "congestion": [
                    {"road": road, "peak_windows": windows, "avg_speed_kmph": speed}
                    for road, windows, speed in CONGESTION
                ],
            })  # fmt: skip
    elif args.what == "closure":
        send(args.url, "events", {
            "event_id": f"{CLOSURE_ID}-{now:%Y%m%d%H%M}",
            "type": "road_closure",
            "occurred_at": now.isoformat(),
            "location": corner,
            "details": {"reason": "accident", "until": (now + timedelta(hours=2)).isoformat(),
                        "diversion": "Use Tarabai Park route"},
        })  # fmt: skip
    elif args.what == "reopen":
        send(args.url, "events", {
            "event_id": f"sim-reopen-{now:%Y%m%d%H%M%S}",
            "type": "road_reopened",
            "occurred_at": now.isoformat(),
            "location": corner,
            "details": {},
        })  # fmt: skip
    else:
        send(args.url, "events", {
            "event_id": f"sim-issue-{now:%Y%m%d%H%M%S}",
            "type": "infra_issue",
            "occurred_at": now.isoformat(),
            "location": {"lat": 16.6967, "lng": 74.2275, "area": "Rajaram Road"},
            "details": {"issue": args.issue},
        })  # fmt: skip


if __name__ == "__main__":
    main()
