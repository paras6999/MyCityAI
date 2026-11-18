from datetime import UTC, datetime, timedelta

import pytest

from app.models import Complaint
from app.services import scheduler
from tests.conftest import auth_header
from tests.test_complaints import citizen_token, staff_token, submit


@pytest.fixture
def run_job(db, monkeypatch):
    monkeypatch.setattr("app.services.scheduler.SessionLocal", lambda: db)
    return scheduler.escalation_job


def overdue(db, complaint_id, hours=1):
    stored = db.get(Complaint, complaint_id)
    stored.sla_due_at = datetime.now(UTC) - timedelta(hours=hours)
    db.commit()


def staff_view(client, token, complaint_id):
    return client.get(f"/api/v1/staff/complaints/{complaint_id}", headers=auth_header(token)).json()


def inbox(client, token, **params):
    return [
        c["id"]
        for c in client.get(
            "/api/v1/staff/complaints",
            params={"escalated": "true", **params},
            headers=auth_header(token),
        ).json()["items"]
    ]


# --- automatic ---------------------------------------------------------------


def test_overdue_complaint_goes_up_the_administration(client, db, run_job):
    complaint = submit(client, citizen_token(client), category="pothole")  # roads, ward 12
    head = staff_token(client, "head.roads")
    chief = staff_token(client, "admin")

    assert run_job() == 0  # not due yet
    overdue(db, complaint["id"])
    assert run_job() == 1

    body = staff_view(client, head, complaint["id"])
    assert body["escalation_level"] == 1
    # the head of department gets a fresh 24 h
    due = datetime.fromisoformat(body["sla_due_at"])
    assert timedelta(hours=23) < due - datetime.now(UTC) <= timedelta(hours=24)
    assert inbox(client, head) == [complaint["id"]]
    assert inbox(client, chief, escalation_level=2) == []

    overdue(db, complaint["id"])
    assert run_job() == 1

    assert staff_view(client, chief, complaint["id"])["escalation_level"] == 2
    assert inbox(client, chief, escalation_level=2) == [complaint["id"]]
    # already at the top: stays with the Chief Officer
    overdue(db, complaint["id"])
    assert run_job() == 0

    timeline = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}/timeline", headers=auth_header(chief)
    ).json()["items"]
    notes = [e["note"] for e in timeline if e["type"] == "escalated"]
    assert notes == [
        "Deadline missed: escalated to the head of department",
        "Deadline missed: escalated to the Chief Officer",
    ]


def test_other_departments_head_does_not_see_it(client, db, run_job):
    complaint = submit(client, citizen_token(client), category="pothole")  # roads
    overdue(db, complaint["id"])
    run_job()

    water_head = staff_token(client, "head.water")
    assert inbox(client, water_head) == []
    response = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}", headers=auth_header(water_head)
    )
    assert response.status_code == 404


def test_resolved_complaints_are_not_escalated(client, db, run_job):
    complaint = submit(client, citizen_token(client), category="pothole")
    stored = db.get(Complaint, complaint["id"])
    stored.status = "rejected"
    db.commit()
    overdue(db, complaint["id"])

    assert run_job() == 0


def test_breach_is_counted_once(client, db, run_job):
    complaint = submit(client, citizen_token(client), category="pothole")
    overdue(db, complaint["id"])
    run_job()
    first = db.get(Complaint, complaint["id"]).sla_breached_at
    overdue(db, complaint["id"])
    run_job()

    assert first is not None
    assert db.get(Complaint, complaint["id"]).sla_breached_at == first


# --- manual ------------------------------------------------------------------


def test_officer_escalates_with_reason(client):
    complaint = submit(client, citizen_token(client), category="pothole")
    roads = staff_token(client, "officer.roads")

    response = client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Needs extra budget"},
        headers=auth_header(roads),
    )

    assert response.status_code == 200
    assert response.json()["escalation_level"] == 1
    # ...but cannot push it further: that is the head of department's call
    again = client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Still waiting"},
        headers=auth_header(roads),
    )
    assert again.json()["error"]["code"] == "ALREADY_ESCALATED"

    head = staff_token(client, "head.roads")
    to_chief = client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Two departments involved"},
        headers=auth_header(head),
    )
    assert to_chief.json()["escalation_level"] == 2
    top = client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Again"},
        headers=auth_header(head),
    )
    assert top.json()["error"]["code"] == "ALREADY_AT_TOP"


def test_head_escalates_straight_to_chief_officer(client):
    complaint = submit(client, citizen_token(client), category="pothole")  # still at officer level
    head = staff_token(client, "head.roads")

    response = client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Needs approval for extra budget"},
        headers=auth_header(head),
    )
    timeline = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}/timeline", headers=auth_header(head)
    ).json()["items"]

    assert response.json()["escalation_level"] == 2
    assert timeline[-1]["note"] == "Escalated to the Chief Officer: Needs approval for extra budget"


def test_escalate_needs_reason_and_admin_role(client):
    complaint = submit(client, citizen_token(client), category="pothole")
    url = f"/api/v1/staff/complaints/{complaint['id']}/escalate"

    assert (
        client.post(
            url, json={"reason": ""}, headers=auth_header(staff_token(client, "officer.roads"))
        ).status_code
        == 400
    )
    for elected in ("mayor", "wardrep.12"):
        response = client.post(
            url, json={"reason": "x"}, headers=auth_header(staff_token(client, elected))
        )
        assert response.status_code == 403


def test_elected_members_watch_but_do_not_direct_the_staff(client):
    """KMC / Nagar Parishad rule: corporators and the mayor follow up, the administration acts."""
    citizen = citizen_token(client)
    complaint = submit(client, citizen, category="pothole")  # ward 12
    base = f"/api/v1/staff/complaints/{complaint['id']}"
    roads = staff_token(client, "officer.roads")
    officer_id = client.get("/api/v1/auth/me", headers=auth_header(roads)).json()["id"]

    for elected in ("wardrep.12", "mayor"):
        token = auth_header(staff_token(client, elected))
        assert client.get(base, headers=token).status_code == 200  # can see it
        assert client.patch(base, json={"status": "in_progress"}, headers=token).status_code == 403
        assert (
            client.patch(base, json={"assigned_to_id": officer_id}, headers=token).status_code
            == 403
        )
        assert client.post(f"{base}/remind", json={}, headers=token).status_code == 403
        assert (
            client.post(f"{base}/escalate", json={"reason": "x"}, headers=token).status_code == 403
        )
        moved = client.post(f"{base}/ward", json={"ward_id": 6, "note": "x"}, headers=token)
        assert moved.status_code == 403
        # ...but can add a follow-up note to the record
        note = client.post(
            f"{base}/comments", json={"note": "Residents asked again"}, headers=token
        )
        assert note.status_code == 200


# --- reminders ---------------------------------------------------------------


def test_head_reminds_once_per_hour(client):
    citizen = citizen_token(client)
    complaint = submit(client, citizen, category="pothole")
    head = staff_token(client, "head.roads")
    url = f"/api/v1/staff/complaints/{complaint['id']}/remind"

    first = client.post(url, json={"note": "Please fix before Friday"}, headers=auth_header(head))
    second = client.post(url, json={}, headers=auth_header(head))

    assert first.status_code == 200
    assert second.status_code == 429
    citizen_timeline = client.get(
        f"/api/v1/citizen/complaints/{complaint['id']}/timeline", headers=auth_header(citizen)
    ).json()["items"]
    assert "reminder" not in [e["type"] for e in citizen_timeline]


def test_officer_cannot_send_reminders(client):
    complaint = submit(client, citizen_token(client), category="pothole")

    response = client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/remind",
        json={},
        headers=auth_header(staff_token(client, "officer.roads")),
    )

    assert response.status_code == 403
