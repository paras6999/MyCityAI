"""Same-road suggestions and officer-decided merging (API.md §6.16), city profiles (§4.5)."""

import pytest

from app.core import city
from app.services import geo, roads
from tests.conftest import auth_header
from tests.test_complaints import citizen_token, staff_token, submit

# ~150 m apart in ward 12: too far for duplicate merging (50 m), close enough for a road job
NORTH = {"lat": "16.6980", "lng": "74.2276"}
SOUTH = {"lat": "16.6967", "lng": "74.2275"}


@pytest.fixture
def kagal(monkeypatch):
    monkeypatch.setattr(city, "current", lambda: city.CITIES["kagal"])
    roads.load_segments.cache_clear()
    geo.load_shapes.cache_clear()
    geo.geojson.cache_clear()
    yield
    roads.load_segments.cache_clear()
    geo.load_shapes.cache_clear()
    geo.geojson.cache_clear()


@pytest.fixture
def gadhinglaj(monkeypatch):
    monkeypatch.setattr(city, "current", lambda: city.CITIES["gadhinglaj"])
    roads.load_segments.cache_clear()
    geo.load_shapes.cache_clear()
    geo.geojson.cache_clear()
    yield
    roads.load_segments.cache_clear()
    geo.load_shapes.cache_clear()
    geo.geojson.cache_clear()


def suggestions(client, username="officer.roads"):
    return client.get(
        "/api/v1/staff/road-suggestions", headers=auth_header(staff_token(client, username))
    )


def test_nearby_potholes_are_suggested_then_merged_by_the_officer(client):
    first = submit(client, citizen_token(client), category="pothole", **SOUTH)
    second_citizen = citizen_token(client, "+919822222222")
    second = submit(client, second_citizen, category="pothole", **NORTH)
    submit(client, citizen_token(client, "+919833333333"), category="garbage", **NORTH)

    groups = suggestions(client).json()["items"]
    assert len(groups) == 1  # garbage is another department / problem
    group = groups[0]
    assert group["category"] == "pothole" and 100 < group["span_m"] < 250
    assert {c["id"] for c in group["complaints"]} == {first["id"], second["id"]}
    assert first["status"] == "new"  # nothing happens until the officer decides

    roads_head = auth_header(staff_token(client, "officer.roads"))
    merged = client.post(
        f"/api/v1/staff/complaints/{first['id']}/merge",
        json={"complaint_ids": [second["id"]], "note": "Same stretch, one resurfacing job"},
        headers=roads_head,
    )
    assert merged.status_code == 200
    assert merged.json()["duplicate_count"] == 1
    assert suggestions(client).json()["items"] == []

    # the second citizen keeps their number and follows the main complaint
    mine = client.get(
        f"/api/v1/citizen/complaints/{second['id']}", headers=auth_header(second_citizen)
    ).json()
    assert mine["status"] == "merged" and mine["merged_into_id"] == first["id"]
    main = client.get(
        f"/api/v1/citizen/complaints/{first['id']}", headers=auth_header(second_citizen)
    )
    assert main.status_code == 200


def test_merge_rules(client):
    a = submit(client, citizen_token(client), category="pothole", **SOUTH)
    b = submit(client, citizen_token(client, "+919822222222"), category="garbage", **NORTH)
    url = f"/api/v1/staff/complaints/{a['id']}/merge"
    admin = auth_header(staff_token(client, "admin"))

    other_dept = client.post(url, json={"complaint_ids": [b["id"]], "note": "same"}, headers=admin)
    assert other_dept.status_code == 400
    itself = client.post(url, json={"complaint_ids": [a["id"]], "note": "same"}, headers=admin)
    assert itself.status_code == 400
    # elected members do not decide work orders
    for username in ("wardrep.12", "mayor"):
        token = auth_header(staff_token(client, username))
        assert (
            client.post(
                url, json={"complaint_ids": [b["id"]], "note": "x y"}, headers=token
            ).status_code
            == 403
        )
        assert suggestions(client, username).status_code == 403


def test_kagal_profile_roads_and_wards(kagal, client):
    assert client.get("/api/v1/city").json()["code"] == "KGL"
    shapes = geo.load_shapes()
    assert len(shapes) == 10 and all(s.seats == 2 for s in shapes)
    for shape in shapes:
        assert geo.locate(*shape.center).number == shape.number

    # two points on Bazar Line Road, one on Bramhpuri Road (OpenStreetMap)
    bazar_a = roads.nearest_road(16.576294, 74.314646)
    bazar_b = roads.nearest_road(16.575464, 74.317182)
    brahmpuri = roads.nearest_road(16.576649, 74.31525)
    assert bazar_a.name == bazar_b.name == "Bazar Line Road"
    assert bazar_a.key == bazar_b.key  # separate OSM ways, one road
    assert brahmpuri.key != bazar_a.key
    assert roads.nearest_road(16.70, 74.20) is None  # far from Kagal's roads


def test_kagal_complaints_get_kgl_numbers_and_road(kagal, client):
    # `kagal` comes first, so the test database is seeded with Kagal's prabhags
    out = submit(
        client, citizen_token(client), category="pothole", lat="16.576294", lng="74.314646"
    )
    assert out["code"].startswith("KGL-")
    detail = client.get(
        f"/api/v1/staff/complaints/{out['id']}", headers=auth_header(staff_token(client, "admin"))
    ).json()
    assert detail["road"]["name"] == "Bazar Line Road"
    assert detail["location"]["ward_id"] is not None


def test_gadhinglaj_profile_roads_and_wards(gadhinglaj, client):
    body = client.get("/api/v1/city").json()
    assert body["code"] == "GDJ" and body["town"] == "Gadhinglaj"
    shapes = geo.load_shapes()
    assert len(shapes) == 11 and sum(s.seats for s in shapes) == 22  # 2025 seat count
    for shape in shapes:
        assert geo.locate(*shape.center).number == shape.number

    # two separate OpenStreetMap ways of Ranilaxmibai Peth are one road; Main Road is another
    peth_a = roads.nearest_road(16.224252, 74.34712)
    peth_b = roads.nearest_road(16.224224, 74.34799)
    main = roads.nearest_road(16.223403, 74.350105)
    assert peth_a.name == peth_b.name == "Ranilaxmibai Peth" and peth_a.key == peth_b.key
    assert main.name == "Main Road" and main.key != peth_a.key
    assert roads.nearest_road(16.5776, 74.3160) is None  # Kagal is far away


def test_gadhinglaj_complaints_get_gdj_numbers(gadhinglaj, client):
    out = submit(client, citizen_token(client), category="pothole", lat="16.224252", lng="74.34712")
    assert out["code"].startswith("GDJ-")
