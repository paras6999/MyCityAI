"""Audit trail, sign-in lockout and the read-only auditor (API.md §6.15, docs/Compliance.md)."""

from app.models import AuditLog
from app.services import audit
from tests.conftest import SEED_PASSWORD, auth_header
from tests.test_complaints import citizen_token, staff_token, submit


def login(client, username, password=SEED_PASSWORD):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def rows(db, action=None):
    query = db.query(AuditLog).order_by(AuditLog.id)
    if action:
        query = query.filter(AuditLog.action == action)
    return query.all()


def test_sign_ins_are_recorded_without_the_password(client, db):
    assert login(client, "officer.roads", "wrong-password").status_code == 401
    assert login(client, "nobody").status_code == 401
    assert login(client, "officer.roads").status_code == 200

    failed = rows(db, "login.failed")
    assert [r.actor_name for r in failed] == ["officer.roads", "nobody"]
    assert failed[0].details == {"reason": "wrong password"}
    assert failed[1].actor_id is None  # unknown user: name kept, no account linked
    ok = rows(db, "login.success")[0]
    assert ok.actor_role == "officer" and ok.status_code == 200
    everything = " ".join(str(audit._content(r)) for r in rows(db))
    assert "wrong-password" not in everything and SEED_PASSWORD not in everything


def test_account_locks_after_five_wrong_passwords(client, db):
    for _ in range(5):
        assert login(client, "officer.water", "bad").status_code == 401
    locked = login(client, "officer.water")  # even the right password
    assert locked.status_code == 423
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert rows(db, "login.locked")

    from app.models import User

    user = db.query(User).filter(User.username == "officer.water").one()
    user.locked_until = None  # the lock ran out
    db.commit()
    assert login(client, "officer.water").status_code == 200


def test_staff_actions_views_and_refusals_are_recorded(client, db):
    complaint = submit(client, citizen_token(client), category="pothole")
    roads = auth_header(staff_token(client, "officer.roads"))
    base = f"/api/v1/staff/complaints/{complaint['id']}"

    client.get(base, headers=roads)
    head = auth_header(staff_token(client, "head.roads"))
    client.patch(base, json={"status": "in_progress"}, headers=head)
    rep = auth_header(staff_token(client, "wardrep.12"))
    assert client.patch(base, json={"status": "resolved"}, headers=rep).status_code == 403

    created = rows(db, "complaint.create")[0]
    assert created.actor_role == "citizen" and created.actor_name.startswith("+91")
    assert "*" in created.actor_name  # citizens appear with a masked phone
    view = rows(db, "complaint.view")[0]
    assert (view.actor_name, view.entity_type, view.entity_id) == (
        "officer.roads", "complaint", str(complaint["id"]),
    )  # fmt: skip
    update = rows(db, "complaint.update")[0]
    # new -> in_progress is not allowed (assign first): failed attempts are recorded too
    assert update.status_code == 409 and update.route.endswith("/staff/complaints/{complaint_id}")
    denied = rows(db, "complaint.update.denied")[0]
    assert denied.actor_name == "wardrep.12" and denied.status_code == 403


def test_chain_verifies_and_detects_tampering(client, db):
    submit(client, citizen_token(client), category="pothole")
    login(client, "mayor")
    admin = auth_header(staff_token(client, "admin"))

    result = client.get("/api/v1/audit/verify", headers=admin).json()
    assert result["ok"] is True and result["checked"] >= 3

    # Someone edits a row directly in the database (PostgreSQL would refuse; SQLite lets us try)
    victim = rows(db, "complaint.create")[0]
    victim.actor_name = "someone-else"
    db.commit()
    broken = audit.verify(db)
    assert broken["ok"] is False and broken["first_bad_id"] == victim.id


def test_auditor_reads_everything_and_changes_nothing(client, db):
    complaint = submit(client, citizen_token(client), category="pothole")
    auditor = auth_header(staff_token(client, "auditor"))
    base = f"/api/v1/staff/complaints/{complaint['id']}"

    assert client.get(base, headers=auditor).status_code == 200
    assert client.get("/api/v1/staff/complaints", headers=auditor).json()["total"] == 1
    assert client.get("/api/v1/staff/summary/departments", headers=auditor).status_code == 200
    assert client.patch(base, json={"status": "in_progress"}, headers=auditor).status_code == 403
    assert client.post(f"{base}/comments", json={"note": "x"}, headers=auditor).status_code == 403

    page = client.get("/api/v1/audit/log", params={"action": "complaint"}, headers=auditor).json()
    assert {e["action"] for e in page["items"]} >= {"complaint.create", "complaint.view"}
    csv_file = client.get("/api/v1/audit/log.csv", headers=auditor)
    assert csv_file.status_code == 200
    assert "prev_hash,hash" in csv_file.text.splitlines()[0]
    assert rows(db, "audit.export")  # exporting is itself recorded


def test_only_admin_and_auditor_see_the_audit_log(client):
    for username in ("officer.roads", "head.roads", "wardrep.12", "mayor"):
        token = auth_header(staff_token(client, username))
        assert client.get("/api/v1/audit/log", headers=token).status_code == 403
