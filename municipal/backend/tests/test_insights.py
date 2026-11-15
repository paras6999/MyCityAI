from app.models import Complaint, InsightRecommendation
from tests.conftest import auth_header
from tests.test_bridge import send
from tests.test_complaints import staff_token

RAJARAM = {"location_id": "rajaram-road", "name": "Rajaram Road", "lat": 16.6967, "lng": 74.2275}
MAHADWAR = {"location_id": "mahadwar", "name": "Mahadwar Road", "lat": 16.6979, "lng": 74.2215}


def stats(period, rajaram, mahadwar=2, speed=8):
    return {
        "period": period,
        "accident_hotspots": [
            {**RAJARAM, "accidents": rajaram, "peak_hours": "19-21"},
            {**MAHADWAR, "accidents": mahadwar, "peak_hours": "09-11"},
        ],
        "congestion": [
            {"road": "Station Road", "peak_windows": ["09-11", "18-20"], "avg_speed_kmph": speed},
            {"road": "Tarabai Road", "peak_windows": ["18-20"], "avg_speed_kmph": 15},
        ],
    }


def three_months(client):
    for period, count in (("2026-08", 4), ("2026-09", 5), ("2026-10", 5)):
        assert send(client, "stats", stats(period, count)).status_code == 202


def get(client, username, path, **params):
    headers = auth_header(staff_token(client, username))
    return client.get(f"/api/v1/insights/{path}", params=params, headers=headers)


def test_hotspots_add_up_the_last_three_months(client):
    three_months(client)
    items = get(client, "mayor", "hotspots").json()["items"]

    assert [h["location_id"] for h in items] == ["rajaram-road", "mahadwar"]
    assert items[0]["accidents"] == 14
    assert items[0]["months"] == 3
    assert items[0]["peak_hours"] == "19-21"
    assert items[0]["ward_id"] is not None

    one_month = get(client, "mayor", "hotspots", period="2026-09").json()["items"]
    assert one_month[0]["accidents"] == 5
    assert one_month[0]["months"] == 1


def test_ward_rep_sees_only_own_ward_and_officers_nothing(client):
    three_months(client)
    mine = get(client, "wardrep.12", "hotspots").json()["items"]
    assert [h["location_id"] for h in mine] == ["rajaram-road"]
    assert [
        r["location_id"] for r in get(client, "wardrep.12", "recommendations").json()["items"]
    ] == ["rajaram-road"]
    assert get(client, "officer.roads", "hotspots").status_code == 403


def test_congestion_shows_the_latest_month_slowest_first(client):
    send(client, "stats", stats("2026-09", 5, speed=20))
    send(client, "stats", stats("2026-10", 5, speed=8))
    roads = get(client, "mayor", "congestion").json()["items"]
    assert [(r["road"], r["avg_speed_kmph"]) for r in roads] == [
        ("Station Road", 8),
        ("Tarabai Road", 15),
    ]
    older = get(client, "mayor", "congestion", period="2026-09").json()["items"]
    assert older[0]["road"] == "Tarabai Road"


def test_recommendation_for_places_with_enough_accidents(client):
    three_months(client)
    items = get(client, "mayor", "recommendations").json()["items"]

    assert len(items) == 2  # Rajaram Road: 14, Mahadwar Road: 6
    top = next(i for i in items if i["location_id"] == "rajaram-road")
    assert top["title"] == "Accident hotspot: Rajaram Road"
    assert top["reason"] == "14 accidents in 3 months, most between 19:00 and 21:00"
    assert top["actions"] == ["street lighting", "speed breaker", "zebra crossing", "warning signs"]
    assert top["status"] == "open"


def test_work_order_goes_to_the_right_department_once(client, db):
    three_months(client)
    rec = db.query(InsightRecommendation).filter_by(location_id="rajaram-road").one()
    mayor = auth_header(staff_token(client, "mayor"))
    url = f"/api/v1/insights/recommendations/{rec.id}/work-order"

    assert (
        client.post(url, headers=auth_header(staff_token(client, "wardrep.12"))).status_code == 403
    )
    created = client.post(url, headers=mayor)
    assert created.status_code == 201
    body = created.json()
    assert body["source"] == "staff"
    assert body["department"] == "electricity"  # first action: street lighting
    assert db.query(Complaint).count() == 1

    assert client.post(url, headers=mayor).status_code == 409
    listed = get(client, "mayor", "recommendations").json()["items"]
    done = next(i for i in listed if i["location_id"] == "rajaram-road")
    assert done["status"] == "actioned"
    assert done["complaint_id"] == body["id"]

    # newer statistics do not reopen or rewrite it
    send(client, "stats", stats("2026-11", 9))
    db.expire_all()
    assert db.get(InsightRecommendation, rec.id).status == "actioned"


def test_impact_compares_before_and_after_the_work_order(client, db):
    three_months(client)
    before_only = get(client, "mayor", "impact/rajaram-road").json()
    assert before_only["before"] == {"months": 3, "accidents": 14}
    assert before_only["after"] == {"months": 0, "accidents": 0}

    rec = db.query(InsightRecommendation).filter_by(location_id="rajaram-road").one()
    rec.status, rec.actioned_period = "actioned", "2026-09"
    db.commit()
    result = get(client, "mayor", "impact/rajaram-road").json()
    assert result["before"] == {"months": 1, "accidents": 4}
    assert result["after"] == {"months": 1, "accidents": 5}
    assert [m["period"] for m in result["monthly"]] == ["2026-08", "2026-09", "2026-10"]
    assert get(client, "mayor", "impact/nowhere").status_code == 404
