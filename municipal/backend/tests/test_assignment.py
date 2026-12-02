"""Assignment follows the hierarchy, proof only by the assigned officer, proof review by heads,
officer availability and the daily auto-assignment (API.md §6.4, §6.5, §6.5a, §6.7)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import Complaint, StaffNotification, TimelineEvent, User
from app.services import complaints as service
from app.services import scheduler
from tests.conftest import auth_header
from tests.test_complaints import citizen_token, staff_token, submit
from tests.test_proof import in_progress_complaint, upload_proof


@pytest.fixture(autouse=True)
def media_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.media.media_root", lambda: tmp_path)


def uid(db, username):
    return db.query(User).filter(User.username == username).one().id


def patch(client, complaint_id, token, **body):
    return client.patch(
        f"/api/v1/staff/complaints/{complaint_id}", json=body, headers=auth_header(token)
    )


def test_each_department_has_four_officers(client, db):
    head = staff_token(client, "head.water")
    officers = client.get(
        "/api/v1/staff/users?department=water&role=officer", headers=auth_header(head)
    ).json()["items"]
    assert len(officers) == 4
    assert all(o["available"] is True and o["open_complaints"] == 0 for o in officers)


def test_officer_takes_or_returns_but_never_assigns_others(client, db):
    complaint = submit(client, citizen_token(client), category="pothole")
    me, colleague = staff_token(client, "officer.roads"), staff_token(client, "officer.roads.2")

    assert (
        patch(client, complaint["id"], me, assigned_to_id=uid(db, "officer.roads.2")).status_code
        == 403
    )
    taken = patch(client, complaint["id"], me, assigned_to_id=uid(db, "officer.roads")).json()
    assert taken["status"] == "assigned" and taken["assigned_to"]["id"] == uid(db, "officer.roads")
    # a colleague cannot take it over or work on it
    assert (
        patch(
            client, complaint["id"], colleague, assigned_to_id=uid(db, "officer.roads.2")
        ).status_code
        == 403
    )
    assert patch(client, complaint["id"], colleague, status="in_progress").status_code == 403

    # returning needs a reason and sends it back to the head of department's queue
    assert patch(client, complaint["id"], me, assigned_to_id=None).status_code == 400
    back = patch(
        client, complaint["id"], me, assigned_to_id=None, note="Water department work"
    ).json()
    assert back["status"] == "new" and back["assigned_to"] is None
    notes = [e.note for e in db.query(TimelineEvent).filter_by(complaint_id=complaint["id"])]
    assert "Taken by Er. V. Patil" in notes and "Returned to head: Water department work" in notes


def test_head_reassigns_only_with_a_reason(client, db):
    complaint = submit(client, citizen_token(client), category="pothole")
    head = staff_token(client, "head.roads")
    first, second = uid(db, "officer.roads"), uid(db, "officer.roads.3")

    assert patch(client, complaint["id"], head, assigned_to_id=first).json()["status"] == "assigned"
    assert patch(client, complaint["id"], head, assigned_to_id=second).status_code == 400
    moved = patch(client, complaint["id"], head, assigned_to_id=second, note="Officer on leave")
    assert moved.json()["assigned_to"]["id"] == second
    notes = [e.note for e in db.query(TimelineEvent).filter_by(complaint_id=complaint["id"])]
    assert "Reassigned to Roads Officer 3: Officer on leave" in notes


def test_only_the_assigned_officer_uploads_proof(client):
    complaint, roads, _ = in_progress_complaint(client)
    for other in ("head.roads", "admin", "officer.roads.2"):
        assert upload_proof(client, complaint["id"], staff_token(client, other)).status_code == 403
    assert upload_proof(client, complaint["id"], roads).status_code == 200


def test_head_accepts_or_sends_proof_back(client, db):
    complaint, roads, _ = in_progress_complaint(client)
    upload_proof(client, complaint["id"], roads)
    head = staff_token(client, "head.roads")
    url = f"/api/v1/staff/complaints/{complaint['id']}/proof-review"

    assert (
        client.post(url, json={"decision": "send_back"}, headers=auth_header(head)).status_code
        == 400
    )
    assert (
        client.post(url, json={"decision": "accept"}, headers=auth_header(roads)).status_code == 403
    )  # officers do not review their own work
    back = client.post(
        url, json={"decision": "send_back", "note": "Edges not levelled"}, headers=auth_header(head)
    ).json()
    assert back["status"] == "in_progress" and back["proof"]["review"]["decision"] == "send_back"
    officer = uid(db, "officer.roads")
    rework = db.query(StaffNotification).filter_by(user_id=officer, type="rework").one()
    assert "Edges not levelled" in rework.body

    upload_proof(client, complaint["id"], roads)  # new proof, review cleared
    detail = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}", headers=auth_header(head)
    ).json()
    assert detail["status"] == "resolved" and detail["proof"]["review"] is None
    ok = client.post(url, json={"decision": "accept"}, headers=auth_header(head)).json()
    assert ok["proof"]["review"]["decision"] == "accept"
    # nothing to review once it is not resolved any more
    assert (
        client.post(url, json={"decision": "accept"}, headers=auth_header(head)).status_code == 200
    )


def test_head_marks_officers_on_leave_in_own_department_only(client, db):
    head = staff_token(client, "head.roads")
    officer = uid(db, "officer.roads.4")
    out = client.patch(
        f"/api/v1/staff/users/{officer}", json={"available": False}, headers=auth_header(head)
    ).json()
    assert out["available"] is False
    water = uid(db, "officer.water")
    assert (
        client.patch(
            f"/api/v1/staff/users/{water}", json={"available": False}, headers=auth_header(head)
        ).status_code
        == 403
    )
    officer_token = staff_token(client, "officer.roads")
    assert (
        client.patch(
            f"/api/v1/staff/users/{officer}",
            json={"available": True},
            headers=auth_header(officer_token),
        ).status_code
        == 403
    )


def test_auto_assignment_spreads_work_and_skips_officers_on_leave(client, db):
    citizen = citizen_token(client)
    # ~200 m apart in ward 12, so they are not merged as duplicates
    spots = [("16.6967", "74.2275"), ("16.6985", "74.2275"), ("16.6967", "74.2293")]
    complaints = [
        submit(client, citizen, category="pothole", lat=lat, lng=lng) for lat, lng in spots
    ]
    head = staff_token(client, "head.roads")
    # officer.roads already has work; officer.roads.2 is on leave
    patch(client, complaints[0]["id"], head, assigned_to_id=uid(db, "officer.roads"))
    db.query(User).filter(User.username == "officer.roads.2").update({"available": False})
    old = datetime.now(UTC) - timedelta(hours=10)
    db.query(Complaint).update({"created_at": old})
    db.commit()

    done = service.auto_assign_unclaimed(db)
    db.commit()
    got = sorted(officer.username for _, officer in done)
    assert got == ["officer.roads.3", "officer.roads.4"]  # spread out, nobody on leave
    for complaint, _ in done:
        db.refresh(complaint)
        assert complaint.status == "assigned"
    assert db.query(StaffNotification).filter_by(type="assignment").count() == 0  # job notifies

    # too new: officers can still take it themselves
    fresh = submit(client, citizen, category="pothole", lat="16.6985", lng="74.2293")
    assert service.auto_assign_unclaimed(db) == []
    assert fresh["status"] == "new"


def test_auto_assignment_runs_once_each_morning(monkeypatch):
    calls = []
    monkeypatch.setattr(scheduler, "_last_auto_assign", None)
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: _NoDb())
    monkeypatch.setattr(
        scheduler.service, "auto_assign_unclaimed", lambda db: calls.append(1) or []
    )
    ist = scheduler.IST
    assert scheduler.auto_assign_job(datetime(2026, 12, 3, 8, 59, tzinfo=ist)) == 0 and calls == []
    scheduler.auto_assign_job(datetime(2026, 12, 3, 9, 5, tzinfo=ist))
    scheduler.auto_assign_job(datetime(2026, 12, 3, 10, 0, tzinfo=ist))  # already done today
    scheduler.auto_assign_job(datetime(2026, 12, 3, 13, 0, tzinfo=ist))
    assert calls == [1]
    scheduler.auto_assign_job(datetime(2026, 12, 4, 9, 0, tzinfo=ist))
    assert calls == [1, 1]


class _NoDb:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def commit(self):
        pass


def test_auto_assignment_gives_everyone_an_equal_share(client, db):
    """A fast officer who cleared their work does not get more; a slow one is not spared."""
    citizen = citizen_token(client)
    spots = [("16.6967", "74.2275"), ("16.6985", "74.2275"), ("16.6967", "74.2293"),
             ("16.6985", "74.2293")]  # fmt: skip
    made = [submit(client, citizen, category="pothole", lat=a, lng=b)["id"] for a, b in spots]
    fast, slow = uid(db, "officer.roads"), uid(db, "officer.roads.2")
    rows = {c.id: c for c in db.query(Complaint).filter(Complaint.id.in_(made))}
    # officer.roads already finished two this month; officer.roads.2 sits on one
    for cid, officer, status in ((made[0], fast, "resolved"), (made[1], fast, "closed"),
                                 (made[2], slow, "in_progress")):  # fmt: skip
        rows[cid].assigned_to_id, rows[cid].status = officer, status
    db.query(Complaint).update({"created_at": datetime.now(UTC) - timedelta(hours=10)})
    db.commit()

    ((complaint, officer),) = service.auto_assign_unclaimed(db)
    assert complaint.id == made[3]
    assert officer.username == "officer.roads.3"  # fewest received this month, not fewest open


def test_finished_or_merged_complaints_cannot_be_assigned(client, db):
    citizen = citizen_token(client)
    main = submit(client, citizen, category="pothole")
    dup = submit(client, citizen_token(client, "+919800000077"), category="pothole")
    assert dup["status"] == "merged"
    head = staff_token(client, "head.roads")
    officer = uid(db, "officer.roads")
    res = patch(client, dup["id"], head, assigned_to_id=officer)
    assert res.status_code == 409 and res.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"
    assert (
        patch(
            client, dup["id"], staff_token(client, "officer.roads"), assigned_to_id=officer
        ).status_code
        == 409
    )
    # a rejected complaint is not handed out either (an accepted appeal reopens it first)
    patch(client, main["id"], head, status="rejected", note="Not a civic issue")
    assert patch(client, main["id"], head, assigned_to_id=officer).status_code == 409


def test_queue_filters_open_and_assigned(client, db):
    citizen = citizen_token(client)
    spots = [("16.6967", "74.2275"), ("16.6985", "74.2275"), ("16.6967", "74.2293")]
    made = [submit(client, citizen, category="pothole", lat=a, lng=b)["id"] for a, b in spots]
    me = staff_token(client, "officer.roads")
    head = staff_token(client, "head.roads")
    patch(client, made[0], me, assigned_to_id=uid(db, "officer.roads"))
    patch(client, made[1], head, status="rejected", note="Duplicate of a private road")

    def ids(token, **params):
        res = client.get("/api/v1/staff/complaints", params=params, headers=auth_header(token))
        return {c["id"] for c in res.json()["items"]} & set(made)

    assert ids(me) == set(made)
    assert ids(me, open="true") == {made[0], made[2]}
    assert ids(me, assigned="me") == {made[0]}
    assert ids(me, open="true", assigned="unassigned") == {made[2]}
    assert ids(me, open="true", status="rejected") == {made[1]}  # an explicit status wins


def test_jobs_push_the_citizen(client, db, monkeypatch):
    sent = []
    monkeypatch.setattr(
        scheduler.push, "build_status_push", lambda db, c, status, note: (c.code, status)
    )
    monkeypatch.setattr(scheduler.push, "deliver", sent.append)
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: _Same(db))
    complaint = submit(client, citizen_token(client), category="pothole")
    db.query(Complaint).update({"created_at": datetime.now(UTC) - timedelta(hours=10)})
    db.commit()
    monkeypatch.setattr(scheduler, "_last_auto_assign", None)
    assert scheduler.auto_assign_job(datetime(2026, 12, 3, 9, 5, tzinfo=scheduler.IST)) == 1
    assert sent == [(complaint["code"], "assigned")]

    row = db.get(Complaint, complaint["id"])
    row.status, row.resolved_at = "resolved", datetime.now(UTC) - timedelta(days=5)
    db.commit()
    assert scheduler.auto_close_job() == 1
    assert sent[-1] == (complaint["code"], "closed")


def test_failed_auto_assignment_is_retried(monkeypatch):
    monkeypatch.setattr(scheduler, "_last_auto_assign", None)
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: _NoDb())
    calls = []

    def flaky(db):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database restarting")
        return []

    monkeypatch.setattr(scheduler.service, "auto_assign_unclaimed", flaky)
    at = datetime(2026, 12, 3, 9, 1, tzinfo=scheduler.IST)
    with pytest.raises(RuntimeError):
        scheduler.auto_assign_job(at)
    scheduler.auto_assign_job(at + timedelta(minutes=5))
    assert calls == [1, 1]


class _Same:
    """The test session, as a context manager that does not close it."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *args):
        return False
