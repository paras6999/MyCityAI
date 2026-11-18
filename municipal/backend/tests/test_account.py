"""Citizen closes their account (API.md §4.3, DPDP Act 2023)."""

from app.models import AuditLog, Complaint, User
from tests.conftest import auth_header
from tests.test_complaints import citizen_token, staff_token, submit


def test_closing_removes_personal_details_but_keeps_the_complaint(client, db):
    token = citizen_token(client)
    complaint = submit(client, token, category="pothole")

    assert client.delete("/api/v1/auth/me", headers=auth_header(token)).status_code == 204

    stored = db.get(Complaint, complaint["id"])
    person = db.get(User, stored.reporter_id)
    assert person.phone is None and person.name is None and person.is_active is False
    assert client.get("/api/v1/auth/me", headers=auth_header(token)).status_code == 401
    staff_view = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}",
        headers=auth_header(staff_token(client, "admin")),
    ).json()
    assert staff_view["code"] == complaint["code"]  # the record stays
    assert staff_view["reporter"]["phone_masked"] is None
    assert db.query(AuditLog).filter(AuditLog.action == "account.close").count() == 1

    # the same number can sign up again as a new, empty account
    again = citizen_token(client)
    assert (
        client.get("/api/v1/citizen/complaints", headers=auth_header(again)).json()["items"] == []
    )


def test_staff_cannot_close_their_account_themselves(client):
    token = staff_token(client, "officer.roads")
    assert client.delete("/api/v1/auth/me", headers=auth_header(token)).status_code == 403
