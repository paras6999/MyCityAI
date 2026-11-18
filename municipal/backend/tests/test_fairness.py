from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.models import Complaint
from tests.conftest import auth_header
from tests.test_complaints import citizen_token, staff_token, submit
from tests.test_notifications import bell


@pytest.fixture(autouse=True)
def media_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.media.media_root", lambda: tmp_path)
    monkeypatch.setattr("app.services.fairness.random.random", lambda: 0.99)  # no random audit


def staff(client, username):
    return auth_header(staff_token(client, username))


def reject(client, complaint_id, username="officer.roads", note="Private road, not ours"):
    return client.patch(
        f"/api/v1/staff/complaints/{complaint_id}",
        json={"status": "rejected", "note": note},
        headers=staff(client, username),
    )


def appeal(client, token, complaint_id, reason="It is a public road, see the bus stop"):
    return client.post(
        f"/api/v1/citizen/complaints/{complaint_id}/appeal",
        json={"reason": reason},
        headers=auth_header(token),
    )


def decide(client, complaint_id, decision, username="head.roads", note="Checked the site"):
    return client.post(
        f"/api/v1/staff/complaints/{complaint_id}/review",
        json={"decision": decision, "note": note},
        headers=staff(client, username),
    )


def review_queue(client, username="head.roads"):
    response = client.get(
        "/api/v1/staff/complaints", params={"review": "pending"}, headers=staff(client, username)
    )
    return [c["id"] for c in response.json()["items"]]


def citizen_view(client, token, complaint_id):
    return client.get(
        f"/api/v1/citizen/complaints/{complaint_id}", headers=auth_header(token)
    ).json()


def bare_submit(client, token):
    return client.post(
        "/api/v1/citizen/complaints",
        data={"lat": "16.69", "lng": "74.24"},
        files={"photo": ("p.jpg", b"x", "image/jpeg")},
        headers=auth_header(token),
    )


# --- appeal ----------------------------------------------------------------------


def test_citizen_appeal_goes_to_head_of_department_and_overturn_reopens(client):
    token = citizen_token(client)
    complaint = submit(client, token, category="pothole")
    reject(client, complaint["id"])

    mine = citizen_view(client, token, complaint["id"])
    assert mine["appeal_until"] is not None
    assert mine["appeal"] is None

    body = appeal(client, token, complaint["id"]).json()
    assert body["status"] == "appealed"
    assert body["appeal"]["status"] == "pending"
    assert review_queue(client) == [complaint["id"]]
    assert bell(client, "head.roads")["items"][0]["type"] == "appeal"

    # the officer cannot touch it while the head of department decides
    again = client.patch(
        f"/api/v1/staff/complaints/{complaint['id']}",
        json={"status": "rejected", "note": "Still private"},
        headers=staff(client, "officer.roads"),
    )
    assert again.status_code == 409
    assert decide(client, complaint["id"], "overturned", "officer.roads").status_code == 403

    out = decide(client, complaint["id"], "overturned").json()
    assert out["status"] == "reopened"
    assert out["review"]["decision"] == "overturned"
    assert out["review_pending"] is False
    assert review_queue(client) == []
    assert bell(client, "officer.roads")["unread"] >= 1

    assert citizen_view(client, token, complaint["id"])["appeal"]["status"] == "accepted"


def test_upheld_appeal_allows_one_second_appeal_to_the_chief_officer(client):
    """RTS Act 2015 s.9: first appeal to the head of department, second to the Chief Officer."""
    token = citizen_token(client)
    complaint = submit(client, token, category="pothole")
    reject(client, complaint["id"])
    appeal(client, token, complaint["id"])

    assert decide(client, complaint["id"], "upheld").json()["status"] == "rejected"
    first = citizen_view(client, token, complaint["id"])
    assert first["appeal"]["status"] == "rejected" and first["appeal"]["level"] == 1
    assert first["appeal_until"] is not None  # the second appeal is open

    second = appeal(client, token, complaint["id"], reason="The road is public, see the map")
    assert second.json()["status"] == "appealed"
    assert bell(client, "admin")["items"][0]["type"] == "appeal"
    # the head of department cannot decide a second appeal
    head = decide(client, complaint["id"], "overturned")
    assert head.status_code == 403
    detail = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}", headers=staff(client, "admin")
    ).json()
    assert detail["review"]["level"] == 2
    final = decide(client, complaint["id"], "upheld", username="admin")
    assert final.json()["status"] == "rejected"
    assert appeal(client, token, complaint["id"]).json()["error"]["code"] == "ALREADY_APPEALED"
    view = citizen_view(client, token, complaint["id"])
    assert view["appeal"]["level"] == 2 and view["appeal_until"] is None

    timeline = client.get(
        f"/api/v1/citizen/complaints/{complaint['id']}/timeline", headers=auth_header(token)
    ).json()["items"]
    types = [e["type"] for e in timeline]
    assert types.count("appealed") == 2 and types.count("review_decided") == 2
    assert "review_requested" not in types


def test_second_appeal_accepted_reopens(client):
    token = citizen_token(client)
    complaint = submit(client, token, category="pothole")
    reject(client, complaint["id"])
    appeal(client, token, complaint["id"])
    decide(client, complaint["id"], "upheld")
    appeal(client, token, complaint["id"], reason="Please send someone to check")

    out = decide(client, complaint["id"], "overturned", username="admin").json()
    assert out["status"] == "reopened"


def test_appeal_rules(client, db):
    token = citizen_token(client)
    other = citizen_token(client, "+919822222222")
    complaint = submit(client, token, category="pothole")

    assert appeal(client, token, complaint["id"]).status_code == 409  # not rejected
    reject(client, complaint["id"])
    assert appeal(client, other, complaint["id"]).status_code == 404  # not their complaint

    stored = db.get(Complaint, complaint["id"])
    stored.rejected_at = datetime.now(UTC) - timedelta(days=get_settings().appeal_days + 1)
    db.commit()
    assert appeal(client, token, complaint["id"]).json()["error"]["code"] == "APPEAL_WINDOW_CLOSED"


# --- random audit and re-reports ------------------------------------------------


def test_random_audit_sends_rejection_to_head_of_department(client, monkeypatch):
    monkeypatch.setattr("app.services.fairness.random.random", lambda: 0.0)
    complaint = submit(client, citizen_token(client), category="pothole")
    reject(client, complaint["id"])

    assert review_queue(client) == [complaint["id"]]
    assert bell(client, "head.roads")["items"][0]["type"] == "review"
    assert decide(client, complaint["id"], "upheld").json()["status"] == "rejected"


def test_reported_again_near_a_rejection_flags_it(client):
    first = submit(client, citizen_token(client), category="pothole")
    reject(client, first["id"])
    submit(client, citizen_token(client, "+919822222222"), category="pothole")

    assert review_queue(client) == [first["id"]]
    detail = client.get(
        f"/api/v1/staff/complaints/{first['id']}", headers=staff(client, "head.roads")
    ).json()
    assert detail["review"]["reason"] == "re_reported"
    assert detail["rejected_by"]["name"]


def test_overturned_rereport_is_merged_into_the_reopened_complaint(client):
    first = submit(client, citizen_token(client), category="pothole")
    reject(client, first["id"])
    second = submit(client, citizen_token(client, "+919822222222"), category="pothole")
    assert second["status"] == "new"  # a rejected complaint cannot take duplicates

    out = decide(client, first["id"], "overturned").json()
    assert out["status"] == "reopened"
    assert out["duplicate_count"] == 1
    roads = staff(client, "officer.roads")
    again = client.get(f"/api/v1/staff/complaints/{second['id']}", headers=roads).json()
    assert again["status"] == "merged"
    assert again["merged_into_id"] == first["id"]


def test_upheld_rereport_stays_separate(client):
    first = submit(client, citizen_token(client), category="pothole")
    reject(client, first["id"])
    second = submit(client, citizen_token(client, "+919822222222"), category="pothole")

    decide(client, first["id"], "upheld")
    roads = staff(client, "officer.roads")
    again = client.get(f"/api/v1/staff/complaints/{second['id']}", headers=roads).json()
    assert again["status"] == "new"


# --- citizens: limit, trust, block ---------------------------------------------


def test_daily_complaint_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "daily_complaint_limit", 2)
    token = citizen_token(client)
    submit(client, token, category="pothole")
    submit(client, token, category="garbage")

    response = bare_submit(client, token)
    assert response.status_code == 429
    error = response.json()["error"]
    assert error["code"] == "DAILY_LIMIT_REACHED"
    assert error["details"]["limit"] == 2


def test_trust_drops_only_for_confirmed_false_reports(client):
    token = citizen_token(client)
    complaint = submit(client, token, category="pothole")
    reject(client, complaint["id"])
    head = staff(client, "head.roads")
    url = f"/api/v1/staff/complaints/{complaint['id']}"

    assert client.get(url, headers=head).json()["reporter_trust"]["score"] == 70  # appealable

    appeal(client, token, complaint["id"])
    decide(client, complaint["id"], "upheld")
    trust = client.get(url, headers=head).json()["reporter_trust"]
    assert trust["score"] == 50
    assert trust["confirmed_false"] == 1


def test_blocked_citizen_cannot_file(client):
    token = citizen_token(client)
    complaint = submit(client, token, category="pothole")
    head = staff(client, "head.roads")
    detail = client.get(f"/api/v1/staff/complaints/{complaint['id']}", headers=head).json()
    block_url = f"/api/v1/staff/citizens/{detail['reporter']['id']}/block"

    officer = staff(client, "officer.roads")
    assert client.post(block_url, json={"reason": "Fake"}, headers=officer).status_code == 403
    blocked = client.post(block_url, json={"reason": "Fake photos"}, headers=head).json()
    assert blocked["blocked_reason"] == "Fake photos"
    assert bare_submit(client, token).json()["error"]["code"] == "ACCOUNT_BLOCKED"

    client.post(block_url.replace("/block", "/unblock"), headers=head)
    submit(client, token, category="garbage")  # works again


# --- officer accountability ------------------------------------------------------


def test_officer_stats_count_overturned_rejections(client):
    token = citizen_token(client)
    complaint = submit(client, token, category="pothole")
    reject(client, complaint["id"])
    appeal(client, token, complaint["id"])
    decide(client, complaint["id"], "overturned")

    items = client.get("/api/v1/staff/summary/officers", headers=staff(client, "mayor")).json()
    roads = next(i for i in items["items"] if i["department"] == "roads")
    assert roads["rejected"] == 1
    assert roads["appealed"] == 1
    assert roads["overturned"] == 1
    assert roads["overturn_rate"] == 1.0


def test_low_trust_reporter_gets_lower_priority_even_after_rescoring(client, db):
    from app.services.complaints import rescore

    token = citizen_token(client)
    for category in ("garbage", "streetlight"):  # two confirmed false complaints -> trust 30
        complaint = submit(client, token, category=category)
        reject(
            client,
            complaint["id"],
            username="officer.waste" if category == "garbage" else "officer.electricity",
        )
        appeal(client, token, complaint["id"])
        head = "head.waste" if category == "garbage" else "head.electricity"
        decide(client, complaint["id"], "upheld", username=head)

    low = submit(client, token, category="pothole")
    normal = submit(
        client, citizen_token(client, "+919833333333"), category="pothole", lat="16.7100"
    )
    stored = db.get(Complaint, low["id"])
    assert stored.ai["reporter_trust"] == 30
    assert low["priority_level"] in ("low", "medium")
    rescore(stored)
    assert stored.priority_score < db.get(Complaint, normal["id"]).priority_score


def test_rts_register_counts_time_limits_and_appeals(client, db):
    from datetime import UTC, datetime

    token = citizen_token(client)
    late = submit(client, token, category="pothole")
    rejected = submit(client, citizen_token(client, "+919822222222"), category="garbage")
    reject(client, rejected["id"], username="officer.waste")
    stored = db.get(Complaint, late["id"])
    stored.created_at = stored.created_at - timedelta(days=5)  # well past its limit, still open
    db.commit()

    month = datetime.now(UTC).astimezone().strftime("%Y-%m")
    admin = staff(client, "admin")
    body = client.get(
        "/api/v1/staff/reports/rts-register", params={"month": month}, headers=admin
    ).json()
    rows = {r["code"]: r for r in body["items"]}
    if late["code"] in rows:  # unless the 5 days moved it into last month
        assert rows[late["code"]]["within_time_limit"] is False
        assert rows[late["code"]]["delay_hours"] > 0
    assert rows[rejected["code"]]["outcome"] == "rejected"
    assert rows[rejected["code"]]["within_time_limit"] is True
    waste = next(s for s in body["summary"] if s["department"] == "waste")
    assert waste["rejected"] == 1 and waste["disposed_in_time"] == 1

    roads_only = client.get(
        "/api/v1/staff/reports/rts-register",
        params={"month": month},
        headers=staff(client, "officer.roads"),
    ).json()
    assert {r["department"] for r in roads_only["items"]} <= {"roads"}
    csv_file = client.get(
        "/api/v1/staff/reports/rts-register.csv", params={"month": month}, headers=admin
    )
    assert "within_time_limit" in csv_file.text
    assert (
        client.get(
            "/api/v1/staff/reports/rts-register",
            params={"month": month},
            headers=staff(client, "mayor"),
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/staff/reports/rts-register", params={"month": "2026-13"}, headers=admin
        ).status_code
        == 400
    )
