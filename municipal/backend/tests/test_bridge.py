import hashlib
import hmac
import json
import time

from app.core.config import get_settings
from app.models import Announcement, BridgeEvent, BridgeStats, Complaint
from tests.conftest import auth_header
from tests.test_complaints import RAJARAMPURI, citizen_token, staff_token

KEY = get_settings().bridge_api_key
HERE = {"lat": float(RAJARAMPURI["lat"]), "lng": float(RAJARAMPURI["lng"]), "area": "Rajaram Road"}


def send(client, path, payload, *, key=KEY, secret=KEY, timestamp=None, tamper=False):
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if tamper:
        body = body.replace(b"Rajaram", b"Station")
    return client.post(
        f"/api/v1/bridge/{path}",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Bridge-Key": key,
            "X-Bridge-Signature": signature,
            "X-Bridge-Timestamp": str(timestamp if timestamp is not None else int(time.time())),
        },
    )


def ward_feed(client, ward_id):
    """What a citizen of that ward sees in the app."""
    response = client.get(
        "/api/v1/announcements",
        params={"ward_id": ward_id},
        headers=auth_header(citizen_token(client)),
    )
    return response.json()["items"]


def closure(event_id="pol-1", **details):
    return {
        "event_id": event_id,
        "type": "road_closure",
        "occurred_at": "2026-11-13T19:41:00+05:30",
        "location": HERE,
        "details": {"reason": "accident", "diversion": "Use Tarabai Park route", **details},
    }


# --- security --------------------------------------------------------------------------


def test_rejects_wrong_key_signature_or_old_timestamp(client, db):
    assert send(client, "events", closure(), key="wrong").status_code == 401
    assert send(client, "events", closure(), secret="other-secret").status_code == 401
    assert send(client, "events", closure(), tamper=True).status_code == 401
    assert send(client, "events", closure(), timestamp=int(time.time()) - 3600).status_code == 401
    assert client.post("/api/v1/bridge/events", json=closure()).status_code == 401
    assert db.query(BridgeEvent).count() == 0


def test_unknown_fields_are_rejected(client, db):
    for extra in ({"photo_url": "http://x/cctv.jpg"}, {"number_plate": "MH09AB1234"}):
        response = send(client, "events", {**closure(), **extra})
        assert response.status_code == 400
    nested = closure()
    nested["details"]["driver_name"] = "someone"
    assert send(client, "events", nested).status_code == 400
    assert db.query(BridgeEvent).count() == 0


# --- events ----------------------------------------------------------------------------


def test_road_closure_becomes_emergency_announcement_for_the_ward(client, db):
    response = send(client, "events", closure())
    assert response.status_code == 202
    assert response.json() == {"accepted": True, "event_id": "pol-1"}

    announcement = db.query(Announcement).one()
    assert announcement.priority == "emergency"
    assert announcement.source == "police_bridge"
    assert announcement.title["en"] == "Road closed: Rajaram Road"
    assert "accident" in announcement.message["en"]
    assert "Tarabai Park" in announcement.message["mr"]
    assert announcement.title["mr"] and announcement.title["hi"]

    assert [a["id"] for a in ward_feed(client, announcement.ward_ids[0])] == [announcement.id]


def test_same_event_twice_changes_nothing(client, db):
    assert send(client, "events", closure()).status_code == 202
    again = send(client, "events", closure())
    assert again.status_code == 200
    assert again.json()["event_id"] == "pol-1"
    assert db.query(Announcement).count() == 1


def test_road_reopened_ends_the_closure(client, db):
    send(client, "events", closure())
    reopened = {
        "event_id": "pol-2",
        "type": "road_reopened",
        "occurred_at": "2026-11-13T21:00:00+05:30",
        "location": HERE,
        "details": {"related_event_id": "pol-1"},
    }
    assert send(client, "events", reopened).status_code == 202

    announcement = db.query(Announcement).one()
    assert announcement.valid_until is not None
    assert ward_feed(client, announcement.ward_ids[0]) == []


def test_infra_issue_becomes_a_police_bridge_complaint(client, db):
    issue = {
        "event_id": "pol-3",
        "type": "infra_issue",
        "occurred_at": "2026-11-13T08:00:00+05:30",
        "location": HERE,
        "details": {"issue": "fallen_tree"},
    }
    assert send(client, "events", issue).status_code == 202

    complaint = db.query(Complaint).one()
    assert complaint.source == "police_bridge"
    assert complaint.category == "fallen_tree"
    assert complaint.reporter_id is None
    assert complaint.ward_id is not None

    roads = auth_header(staff_token(client, "officer.roads"))
    queue = client.get("/api/v1/staff/complaints", headers=roads).json()["items"]
    assert [c["source"] for c in queue] == ["police_bridge"]


def test_infra_issue_outside_the_city_is_refused(client, db):
    issue = {
        "event_id": "pol-4",
        "type": "infra_issue",
        "occurred_at": "2026-11-13T08:00:00+05:30",
        "location": {"lat": 18.52, "lng": 73.85},
        "details": {"issue": "pothole"},
    }
    assert send(client, "events", issue).status_code == 400
    assert db.query(Complaint).count() == 0


# --- statistics ------------------------------------------------------------------------


def test_stats_are_stored_and_replaced_per_month(client, db):
    stats = {
        "period": "2026-10",
        "accident_hotspots": [
            {"location_id": "dabholkar-corner", "name": "Dabholkar Corner", "lat": 16.70,
             "lng": 74.24, "accidents": 14, "peak_hours": "19-21"}
        ],
        "congestion": [{"road": "Station Road", "peak_windows": ["09-11"], "avg_speed_kmph": 8}],
    }  # fmt: skip
    assert send(client, "stats", stats).status_code == 202
    stats["accident_hotspots"][0]["accidents"] = 15
    assert send(client, "stats", stats).status_code == 202

    record = db.query(BridgeStats).one()
    assert record.accident_hotspots[0]["accidents"] == 15
    assert send(client, "stats", {**stats, "faces": []}).status_code == 400
