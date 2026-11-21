"""Official ward boundaries, outside-city rejection, the 4-rep shared inbox (API.md §6.14)."""

import pytest

from app.services import geo
from tests.conftest import auth_header
from tests.test_complaints import citizen_token, staff_token, submit
from tests.test_notifications import bell

GANDHINAGAR = {"lat": "16.6955", "lng": "74.3005"}  # just east of KMC limits
NEAR_WARD_LINE = {"lat": "16.703668", "lng": "74.225775"}  # ward 12, ~8 m from its edge


@pytest.fixture(autouse=True)
def media_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.media.media_root", lambda: tmp_path)


def staff(client, username):
    return auth_header(staff_token(client, username))


def queue(client, username, **params):
    response = client.get(
        "/api/v1/staff/complaints", params=params, headers=staff(client, username)
    )
    return [c["id"] for c in response.json()["items"]]


# --- boundaries -------------------------------------------------------------------


def test_boundaries_cover_the_official_20_wards():
    numbers = [s.number for s in geo.load_shapes()]
    assert numbers == list(range(1, 21))
    assert sum(s.seats for s in geo.load_shapes()) == 81
    # every ward's own label point is inside it
    for shape in geo.load_shapes():
        assert geo.locate(*shape.center).number == shape.number


@pytest.mark.parametrize(
    ("place", "lat", "lng", "ward"),
    [
        # read off the official map (label positions), around the 9 / 19 / 20 boundaries
        ("Apradh Colony", 16.674768, 74.207886, 20),
        ("Manohar Kotwal Nagar", 16.677544, 74.208405, 20),
        ("Salokhe Nagar", 16.670216, 74.21057, 20),
        ("Shirgaonkar Colony", 16.67854, 74.20314, 9),
        ("Topovan", 16.675939, 74.219025, 19),
    ],
)
def test_localities_are_in_their_official_ward(place, lat, lng, ward):
    assert geo.locate(lat, lng).number == ward, place


def test_public_boundaries_and_locate(client):
    data = client.get("/api/v1/wards/boundaries").json()
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 20

    inside = client.get("/api/v1/wards/locate", params={"lat": 16.6967, "lng": 74.2275}).json()
    assert inside["ward"] == 12 and inside["inside_city"] is True
    outside = client.get("/api/v1/wards/locate", params=GANDHINAGAR).json()
    assert outside == {"ward": None, "inside_city": False}


# --- citizens ---------------------------------------------------------------------


def test_complaint_outside_city_is_rejected(client):
    token = citizen_token(client)
    for path in ("/api/v1/citizen/complaints", "/api/v1/citizen/complaints/analyze"):
        response = client.post(
            path,
            data=GANDHINAGAR,
            files={"photo": ("p.jpg", b"x", "image/jpeg")},
            headers=auth_header(token),
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "OUTSIDE_CITY_LIMITS"


def test_demo_mode_files_an_outside_report_under_the_nearest_ward(client, monkeypatch):
    from app.core.config import get_settings

    far_away = {"lat": "18.5204", "lng": "73.8567"}  # Pune, ~200 km away
    assert geo.locate(18.5204, 73.8567) is None
    monkeypatch.setattr(get_settings(), "demo_any_location", True)
    hit = geo.locate(18.5204, 73.8567)
    assert hit is not None and hit.inside is False
    created = submit(client, citizen_token(client), category="pothole", **far_away)
    detail = client.get(
        f"/api/v1/staff/complaints/{created['id']}", headers=staff(client, "officer.roads")
    ).json()
    assert detail["location"]["ward_id"] is not None and detail["ward_check"]["near_border"] is True


def test_complaint_gets_ward_from_boundaries_and_border_flag(client):
    token = citizen_token(client)
    middle = submit(client, token, category="pothole")
    edge = submit(
        client, citizen_token(client, "+919822222222"), category="garbage", **NEAR_WARD_LINE
    )
    roads = staff(client, "officer.roads")

    detail = client.get(f"/api/v1/staff/complaints/{middle['id']}", headers=roads).json()
    assert detail["location"]["ward_id"] == 12
    assert detail["ward_check"]["near_border"] is False

    detail = client.get(
        f"/api/v1/staff/complaints/{edge['id']}", headers=staff(client, "officer.waste")
    ).json()
    assert detail["location"]["ward_id"] == 12
    assert detail["ward_check"]["near_border"] is True
    assert detail["ward_check"]["border_distance_m"] < 30


# --- four reps, one inbox -------------------------------------------------------


def test_all_reps_of_the_ward_see_escalations_but_the_head_gets_them(client):
    complaint = submit(client, citizen_token(client), category="pothole")
    client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Needs budget"},
        headers=staff(client, "officer.roads"),
    )
    for rep in ("wardrep.12", "wardrep.12.2", "wardrep.12.3", "wardrep.12.4"):
        assert complaint["id"] in queue(client, rep)  # they can follow it
        assert bell(client, rep)["unread"] == 0  # but it is not theirs to act on
    assert bell(client, "head.roads")["unread"] == 1
    assert complaint["id"] not in queue(client, "wardrep.13")


def test_first_rep_to_act_is_shown_and_counted(client):
    complaint = submit(client, citizen_token(client), category="pothole")
    client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Needs budget"},
        headers=staff(client, "officer.roads"),
    )
    assert queue(client, "wardrep.12", handled="false") == [complaint["id"]]

    out = client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/comments",
        json={"note": "I will talk to the roads department today"},
        headers=staff(client, "wardrep.12.3"),
    ).json()
    assert out["rep_handled_by"]["name"] == "Prabhag 12 Corporator 3"
    assert queue(client, "wardrep.12", handled="false") == []
    assert queue(client, "wardrep.12", handled="true") == [complaint["id"]]

    items = client.get("/api/v1/staff/summary/reps", headers=staff(client, "wardrep.12")).json()[
        "items"
    ]
    assert len(items) == 4  # only their own ward
    third = next(i for i in items if i["name"] == "Prabhag 12 Corporator 3")
    assert third["actions"] == 1
    assert third["escalations_answered"] == 1
    assert third["avg_response_hours"] is not None
    city = client.get("/api/v1/staff/summary/reps", headers=staff(client, "mayor")).json()
    assert len(city["items"]) == 81


def test_officer_moves_complaint_to_the_right_ward(client):
    complaint = submit(client, citizen_token(client), category="garbage", **NEAR_WARD_LINE)
    rep = staff(client, "officer.waste")
    url = f"/api/v1/staff/complaints/{complaint['id']}/ward"

    assert client.post(url, json={"ward_id": 12, "note": "same"}, headers=rep).status_code == 409
    out = client.post(
        url, json={"ward_id": 6, "note": "Shop is across the road, in Prabhag 6"}, headers=rep
    ).json()
    assert out["location"]["ward_id"] == 6
    assert out["ward_check"]["moved"] is True
    assert out["rep_handled_by"] is None  # the new ward has not acted yet
    assert complaint["id"] in queue(client, "wardrep.6")
    assert complaint["id"] not in queue(client, "wardrep.12")

    timeline = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}/timeline", headers=staff(client, "mayor")
    ).json()["items"]
    moved = next(e for e in timeline if e["type"] == "ward_changed")
    assert moved["note"].startswith("Prabhag 12 → Prabhag 6")


def test_reassign_moves_sensors_into_their_ward(db):
    from sqlalchemy import select

    from app.models import Sensor, Ward
    from app.reassign_wards import move_sensors

    ward = db.scalar(select(Ward).where(Ward.number == 12))
    # placed at the old sample "ward 12 centre", which is in ward 16 on the official map
    sensor = Sensor(
        code="W12-FLOW", name="Water flow", kind="water_flow", unit="m3/h", department="water",
        ward_id=ward.id, lat=16.6968, lng=74.2530, capacity=300.0,
    )  # fmt: skip
    db.add(sensor)
    db.commit()

    assert move_sensors(db) == 1
    assert geo.locate(sensor.lat, sensor.lng).number == 12
    assert move_sensors(db) == 0  # already inside: left alone
