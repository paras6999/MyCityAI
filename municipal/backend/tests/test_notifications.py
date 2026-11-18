from datetime import UTC, datetime, timedelta

import pytest

from app.models import Complaint
from app.services import scheduler
from tests.conftest import auth_header
from tests.test_complaints import RAJARAMPURI_2, citizen_token, staff_token, submit


@pytest.fixture(autouse=True)
def media_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.media.media_root", lambda: tmp_path)


def bell(client, username):
    return client.get(
        "/api/v1/staff/notifications", headers=auth_header(staff_token(client, username))
    ).json()


def remind(client, complaint_id, username="head.roads", note="Please fix before Friday"):
    return client.post(
        f"/api/v1/staff/complaints/{complaint_id}/remind",
        json={"note": note},
        headers=auth_header(staff_token(client, username)),
    )


def queue(client, username, **params):
    return [
        c["id"]
        for c in client.get(
            "/api/v1/staff/complaints",
            params=params,
            headers=auth_header(staff_token(client, username)),
        ).json()["items"]
    ]


# --- reminders -------------------------------------------------------------------


def test_reminder_reaches_the_department_bell(client):
    complaint = submit(client, citizen_token(client), category="pothole")  # ward 12, roads
    remind(client, complaint["id"])

    roads = bell(client, "officer.roads")
    assert roads["unread"] == 1
    assert roads["items"][0]["type"] == "reminder"
    assert roads["items"][0]["title"] == f"Reminder: Pothole {complaint['code']}"
    assert roads["items"][0]["body"] == "City Engineer: Please fix before Friday"
    assert bell(client, "officer.water")["unread"] == 0  # other department
    assert bell(client, "head.roads")["unread"] == 0  # the sender


def test_reminded_badge_and_filter_until_the_officer_acts(client):
    reminded = submit(client, citizen_token(client), category="pothole")
    other = submit(
        client, citizen_token(client, "+919822222222"), category="road_damage", **RAJARAMPURI_2
    )
    remind(client, reminded["id"])
    roads = auth_header(staff_token(client, "officer.roads"))

    detail = client.get(f"/api/v1/staff/complaints/{reminded['id']}", headers=roads).json()
    assert detail["last_reminded_at"] is not None
    assert queue(client, "officer.roads", reminded="true") == [reminded["id"]]
    assert other["id"] not in queue(client, "officer.roads", reminded="true")

    # the officer answers with a comment -> badge gone
    client.post(
        f"/api/v1/staff/complaints/{reminded['id']}/comments",
        json={"note": "Team going tomorrow"},
        headers=roads,
    )
    assert queue(client, "officer.roads", reminded="true") == []


def test_ward_rep_comment_does_not_clear_the_reminder(client):
    complaint = submit(client, citizen_token(client), category="pothole")
    remind(client, complaint["id"])
    client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/comments",
        json={"note": "Still waiting"},
        headers=auth_header(staff_token(client, "wardrep.12")),
    )

    assert queue(client, "officer.roads", reminded="true") == [complaint["id"]]


# --- escalations -----------------------------------------------------------------


def test_officer_escalation_notifies_head_of_department(client):
    complaint = submit(client, citizen_token(client), category="pothole")
    client.post(
        f"/api/v1/staff/complaints/{complaint['id']}/escalate",
        json={"reason": "Needs extra budget"},
        headers=auth_header(staff_token(client, "officer.roads")),
    )

    head = bell(client, "head.roads")
    assert head["unread"] == 1
    assert head["items"][0]["title"] == f"Escalated to you: Pothole {complaint['code']}"
    assert bell(client, "head.water")["unread"] == 0  # other department
    assert bell(client, "wardrep.12")["unread"] == 0  # elected members are not in the chain


def test_missed_deadline_to_chief_officer_notifies_admin(client, db, monkeypatch):
    monkeypatch.setattr("app.services.scheduler.SessionLocal", lambda: db)
    complaint = submit(client, citizen_token(client), category="pothole")
    for _ in range(2):  # officer -> head of department -> Chief Officer
        stored = db.get(Complaint, complaint["id"])
        stored.sla_due_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()
        scheduler.escalation_job()

    titles = [n["title"] for n in bell(client, "admin")["items"]]
    assert f"Escalated to you: Pothole {complaint['code']}" in titles
    officer_titles = [n["title"] for n in bell(client, "officer.roads")["items"]]
    assert f"Escalated to the Chief Officer: Pothole {complaint['code']}" in officer_titles
    assert bell(client, "mayor")["unread"] == 0


# --- reading ---------------------------------------------------------------------


def test_opening_the_complaint_or_read_all_marks_read(client):
    first = submit(client, citizen_token(client), category="pothole")
    second = submit(
        client, citizen_token(client, "+919822222222"), category="road_damage", **RAJARAMPURI_2
    )
    remind(client, first["id"])
    remind(client, second["id"])
    roads = auth_header(staff_token(client, "officer.roads"))
    assert bell(client, "officer.roads")["unread"] == 2

    client.get(f"/api/v1/staff/complaints/{first['id']}", headers=roads)
    assert bell(client, "officer.roads")["unread"] == 1

    assert client.post("/api/v1/staff/notifications/read-all", headers=roads).status_code == 204
    assert bell(client, "officer.roads")["unread"] == 0


def test_cannot_read_someone_elses_notification(client):
    complaint = submit(client, citizen_token(client), category="pothole")
    remind(client, complaint["id"])
    notification_id = bell(client, "officer.roads")["items"][0]["id"]

    client.post(
        f"/api/v1/staff/notifications/{notification_id}/read",
        headers=auth_header(staff_token(client, "officer.water")),
    )

    assert bell(client, "officer.roads")["unread"] == 1
