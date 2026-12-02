"""Officer leave: request → head of department approves → no automatic complaints on those days
(API.md §6.18)."""

from datetime import UTC, datetime, timedelta

from app.models import Complaint, LeaveRequest, StaffNotification, User
from app.services import complaints as service
from app.services import leave as leave_service
from tests.conftest import auth_header
from tests.test_complaints import citizen_token, staff_token, submit

URL = "/api/v1/staff/leave"


def uid(db, username):
    return db.query(User).filter(User.username == username).one().id


def ask(client, token, start, end, reason="Family function"):
    body = {"start_date": start.isoformat(), "end_date": end.isoformat(), "reason": reason}
    return client.post(URL, json=body, headers=auth_header(token))


def decide(client, token, leave_id, decision, note=None):
    return client.post(
        f"{URL}/{leave_id}/decide",
        json={"decision": decision, "note": note},
        headers=auth_header(token),
    )


def test_officer_requests_and_head_approves(client, db):
    today = leave_service.today_ist()
    officer = staff_token(client, "officer.roads.2")
    res = ask(client, officer, today, today + timedelta(days=2))
    assert res.status_code == 201
    leave = res.json()
    assert leave["status"] == "pending" and leave["days"] == 3
    assert leave["department"] == "roads" and leave["officer"]["name"] == "Roads Officer 2"

    head_id = uid(db, "head.roads")
    note = db.query(StaffNotification).filter_by(user_id=head_id, type="leave").one()
    assert note.complaint_id is None and "Family function" in note.body
    # the head of another department neither sees nor decides it
    water = staff_token(client, "head.water")
    assert client.get(URL, headers=auth_header(water)).json()["items"] == []
    assert decide(client, water, leave["id"], "approve").status_code == 403
    # officers do not approve leave
    assert decide(client, officer, leave["id"], "approve").status_code == 403

    head = staff_token(client, "head.roads")
    listed = client.get(f"{URL}?status=pending", headers=auth_header(head)).json()["items"]
    assert [x["id"] for x in listed] == [leave["id"]]
    ok = decide(client, head, leave["id"], "approve").json()
    assert ok["status"] == "approved" and ok["decided_by"]["id"] == head_id
    assert decide(client, head, leave["id"], "reject", "Too late").status_code == 409

    told = db.query(StaffNotification).filter_by(user_id=uid(db, "officer.roads.2"), type="leave")
    assert told.one().title.startswith("Leave approved")
    # the bell lists it
    bell = client.get("/api/v1/staff/notifications", headers=auth_header(officer)).json()
    assert bell["items"][0]["type"] == "leave"

    staff = client.get(
        "/api/v1/staff/users?department=roads&role=officer", headers=auth_header(head)
    ).json()["items"]
    until = {o["name"]: o["on_leave_until"] for o in staff}
    assert until["Roads Officer 2"] == (today + timedelta(days=2)).isoformat()
    assert until["Roads Officer 3"] is None


def test_rejecting_needs_a_reason(client, db):
    today = leave_service.today_ist()
    leave = ask(client, staff_token(client, "officer.water"), today, today).json()
    head = staff_token(client, "head.water")
    assert decide(client, head, leave["id"], "reject").status_code == 400
    out = decide(client, head, leave["id"], "reject", "Water supply audit this week").json()
    assert out["status"] == "rejected" and out["decision_note"] == "Water supply audit this week"


def test_request_dates_are_checked(client):
    today = leave_service.today_ist()
    officer = staff_token(client, "officer.waste")
    assert ask(client, officer, today - timedelta(days=1), today).status_code == 400
    assert ask(client, officer, today + timedelta(days=3), today).status_code == 400
    assert ask(client, officer, today, today + timedelta(days=60)).status_code == 400
    assert ask(client, officer, today, today + timedelta(days=4)).status_code == 201
    clash = ask(client, officer, today + timedelta(days=4), today + timedelta(days=6))
    assert clash.status_code == 409
    # heads and admins do not file leave here
    assert ask(client, staff_token(client, "head.waste"), today, today).status_code == 403


def test_officer_cancels_own_leave(client, db):
    today = leave_service.today_ist()
    officer = staff_token(client, "officer.roads.3")
    leave = ask(client, officer, today + timedelta(days=1), today + timedelta(days=1)).json()
    other = staff_token(client, "officer.roads.4")
    assert client.post(f"{URL}/{leave['id']}/cancel", headers=auth_header(other)).status_code == 403
    decide(client, staff_token(client, "head.roads"), leave["id"], "approve")
    out = client.post(f"{URL}/{leave['id']}/cancel", headers=auth_header(officer)).json()
    assert out["status"] == "cancelled"
    heads = db.query(StaffNotification).filter_by(user_id=uid(db, "head.roads"), type="leave")
    assert any(n.title.startswith("Leave cancelled") for n in heads)
    # the dates are free again
    again = ask(client, officer, today + timedelta(days=1), today + timedelta(days=1))
    assert again.status_code == 201


def test_auto_assignment_skips_officers_on_approved_leave(client, db):
    today = leave_service.today_ist()
    head = staff_token(client, "head.roads")
    # officer.roads.2 on approved leave today; officer.roads.3 only asked (still pending);
    # officer.roads.4 approved, but from tomorrow
    first = ask(client, staff_token(client, "officer.roads.2"), today, today).json()
    ask(client, staff_token(client, "officer.roads.3"), today, today)
    later = ask(
        client, staff_token(client, "officer.roads.4"), today + timedelta(days=1),
        today + timedelta(days=3),
    ).json()  # fmt: skip
    decide(client, head, first["id"], "approve")
    decide(client, head, later["id"], "approve")

    citizen = citizen_token(client)
    spots = [("16.6967", "74.2275"), ("16.6985", "74.2275"), ("16.6967", "74.2293"),
             ("16.6985", "74.2293")]  # fmt: skip
    for lat, lng in spots:
        submit(client, citizen, category="pothole", lat=lat, lng=lng)
    db.query(Complaint).update({"created_at": datetime.now(UTC) - timedelta(hours=10)})
    db.commit()

    done = service.auto_assign_unclaimed(db)
    got = sorted(officer.username for _, officer in done)
    # equal share among the three who are working today; officer.roads.2 gets nothing
    assert "officer.roads.2" not in got
    assert sorted(set(got)) == ["officer.roads", "officer.roads.3", "officer.roads.4"]
    assert db.query(LeaveRequest).count() == 3
