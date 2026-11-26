import time

import cv2
import numpy as np

from app.models import AuditLog, EvidenceClip
from app.services import alerts, evidence
from app.services.analytics import Frame, Observation, Rules
from tests.conftest import token


def fake_frames(n=8) -> list[Frame]:
    img = np.zeros((90, 160, 3), np.uint8)
    out = []
    for i in range(n):
        img[:] = (i * 20 % 255, 40, 90)
        out.append(Frame(time.time(), cv2.imencode(".jpg", img)[1].tobytes()))
    return out


def raise_alert(kind="accident", frames=True):
    return alerts.on_camera_alert(
        "CAM-01", kind, 0.9, {"vehicles": 3}, fake_frames() if frames else [], False
    )


# --- rules (no video needed) ----------------------------------------------------------------


def test_congestion_needs_many_slow_vehicles_for_a_while_then_cools_down():
    rules = Rules(sustain_s=8, cooldown_s=300, vehicles=10, people=15)
    jam = Observation(vehicles=12, people=2, moving_px=1.0, speed_kmph=0.7)
    assert rules.check(jam, 0) == []  # not sustained yet
    fired = rules.check(jam, 9)
    assert [f[0] for f in fired] == ["congestion"] and fired[0][2]["vehicles"] == 12
    assert rules.check(jam, 20) == []  # cooldown
    moving = Observation(vehicles=12, people=2, moving_px=9.0, speed_kmph=6.5)
    assert rules.check(moving, 400) == []  # many cars but flowing = no jam


def test_crowd_and_accident_rule_is_off_by_default():
    rules = Rules(sustain_s=0, cooldown_s=0, vehicles=10, people=15)
    crowd = Observation(vehicles=0, people=20, moving_px=None, speed_kmph=None)
    assert [f[0] for f in rules.check(crowd, 1)] == ["crowd"]
    crash = Observation(2, 0, 5.0, 3.6, boxes=[(0, 0, 50, 50, 2, True), (10, 10, 60, 60, 2, True)])
    assert rules.check(crash, 2) == []
    assert [f[0] for f in Rules(0, 0, 10, 15, accident=True).check(crash, 2)] == ["accident"]


# --- auth & roles ---------------------------------------------------------------------------


def test_login_lockout_and_audit(client, db):
    for _ in range(5):
        assert (
            client.post("/api/v1/auth/login", json={"username": "operator", "password": "x"}).status_code
            == 401
        )
    assert (
        client.post("/api/v1/auth/login", json={"username": "operator", "password": "test-pass"}).status_code
        == 423
    )
    actions = [r.action for r in db.query(AuditLog)]
    assert actions.count("login.failed") == 5 and "login.locked" in actions


# --- alerts, evidence ----------------------------------------------------------------------


def test_alert_is_text_only_and_actions_are_logged(client, db):
    alert = raise_alert()
    op = token(client, "operator")
    body = client.get(f"/api/v1/alerts/{alert.id}", headers=op).json()
    assert body["type"] == "accident" and body["location"]["area"] == "Kagal S.T. Stand"
    assert body["evidence_in_memory"] is True
    assert not any(k in body for k in ("image", "frame", "video", "photo"))
    r = client.patch(f"/api/v1/alerts/{alert.id}", json={"action": "acknowledge"}, headers=op)
    assert r.json()["status"] == "acknowledged"
    assert db.query(AuditLog).filter(AuditLog.action == "alert.acknowledge").count() == 1


def test_evidence_needs_a_reason_and_another_persons_approval(client, db, tmp_path):
    alert = raise_alert()
    op, sup = token(client, "operator"), token(client, "supervisor")
    url = f"/api/v1/alerts/{alert.id}/evidence-request"
    assert client.post(url, json={"reason": "x"}, headers=op).status_code == 400
    req = client.post(url, json={"reason": "Two vehicles collided, FIR likely"}, headers=op).json()

    # operators cannot approve; nobody approves their own request
    assert (
        client.post(f"/api/v1/evidence-requests/{req['id']}/approve", json={}, headers=op).status_code == 403
    )
    sup_req = client.post(  # a supervisor's own request on another alert
        f"/api/v1/alerts/{raise_alert().id}/evidence-request",
        json={"reason": "Checking the junction"},
        headers=sup,
    ).json()
    assert (
        client.post(f"/api/v1/evidence-requests/{sup_req['id']}/approve", json={}, headers=sup).status_code
        == 403
    )

    clip = client.post(
        f"/api/v1/evidence-requests/{req['id']}/approve", json={"note": "ok"}, headers=sup
    ).json()
    stored = db.get(EvidenceClip, clip["id"])
    blob = (tmp_path / stored.file_name).read_bytes()
    assert not blob.startswith(b"\x00\x00\x00") and b"ftyp" not in blob[:64]  # encrypted, not an mp4
    video = client.get(f"/api/v1/evidence/{clip['id']}", headers=sup)
    assert video.status_code == 200 and b"ftyp" in video.content[:64]
    assert client.get(f"/api/v1/evidence/{clip['id']}", headers=op).status_code == 403
    assert evidence.holds.get(alert.id) is None  # RAM copy dropped
    actions = [r.action for r in db.query(AuditLog)]
    assert {"evidence.request", "evidence.approve", "evidence.view"} <= set(actions)
    assert client.get("/api/v1/audit-log/verify", headers=sup).json()["ok"] is True


def test_rejected_or_forgotten_video_is_never_written(client, db, tmp_path):
    alert = raise_alert()
    op, sup = token(client, "operator"), token(client, "supervisor")
    req = client.post(
        f"/api/v1/alerts/{alert.id}/evidence-request", json={"reason": "Check it"}, headers=op
    ).json()
    client.post(f"/api/v1/evidence-requests/{req['id']}/reject", json={"note": "No offence"}, headers=sup)
    assert list(tmp_path.iterdir()) == []
    assert evidence.holds.get(alert.id) is None

    gone = raise_alert(frames=False)  # nothing in memory
    r = client.post(f"/api/v1/alerts/{gone.id}/evidence-request", json={"reason": "Too late"}, headers=op)
    assert r.json()["error"]["code"] == "EVIDENCE_GONE"


def test_clips_are_deleted_after_retention(client, db, tmp_path):
    from datetime import UTC, datetime, timedelta

    alert = raise_alert()
    op, sup = token(client, "operator"), token(client, "supervisor")
    req = client.post(
        f"/api/v1/alerts/{alert.id}/evidence-request", json={"reason": "Accident"}, headers=op
    ).json()
    clip = client.post(f"/api/v1/evidence-requests/{req['id']}/approve", json={}, headers=sup).json()
    stored = db.get(EvidenceClip, clip["id"])
    stored.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert evidence.housekeeping(db)["deleted"] == 1
    assert list(tmp_path.iterdir()) == []
    assert client.get(f"/api/v1/evidence/{clip['id']}", headers=sup).status_code == 410


# --- bridge to the municipal system ---------------------------------------------------------


def test_close_and_reopen_road_sends_only_anonymous_text(client, db, sent):
    alert = raise_alert()
    sup = token(client, "supervisor")
    closure = client.post(
        f"/api/v1/alerts/{alert.id}/close-road",
        json={"hours": 2, "diversion": "Use the Murgud road"},
        headers=sup,
    ).json()
    assert closure["bridge_status"] == "sent" and closure["area"] == "Kagal S.T. Stand"
    path, payload = sent[0]
    assert path == "events" and payload["type"] == "road_closure"
    assert set(payload) == {"event_id", "type", "occurred_at", "location", "details"}
    assert set(payload["details"]) <= {"reason", "until", "diversion"}
    client.post(f"/api/v1/road-closures/{closure['id']}/reopen", headers=sup)
    assert sent[1][1]["type"] == "road_reopened"
    assert sent[1][1]["details"]["related_event_id"] == closure["event_id"]
    # operators cannot close roads
    assert (
        client.post(
            f"/api/v1/alerts/{alert.id}/close-road", json={}, headers=token(client, "operator")
        ).status_code
        == 403
    )


def test_monthly_stats_are_counts_only(client, db, sent):
    from datetime import UTC, datetime

    raise_alert("accident")
    jam = raise_alert("congestion")
    jam.details = {"vehicles": 14, "est_speed_kmph": 6.0}
    db.merge(jam)
    db.commit()
    period = datetime.now(UTC).astimezone().strftime("%Y-%m")
    admin = token(client, "padmin")
    preview = client.get("/api/v1/bridge/stats-preview", params={"period": period}, headers=admin).json()
    assert preview["accident_hotspots"][0]["accidents"] == 1
    assert preview["congestion"][0] == {
        "road": "Kagal S.T. Stand",
        "peak_windows": preview["congestion"][0]["peak_windows"],
        "avg_speed_kmph": 6.0,
    }
    msg = client.post("/api/v1/bridge/stats", json={"period": period}, headers=admin).json()
    assert msg["ok"] is True and sent[-1][0] == "stats"


def test_congestion_uses_pixels_per_second_and_confirmed_accident_fires_at_once():
    rules = Rules(sustain_s=8, cooldown_s=300, vehicles=6, people=15, slow_pps=12)
    jam = Observation(vehicles=8, people=0, moving_px=2.3, speed_kmph=1.7, moving_pps=9.2)
    flowing = Observation(vehicles=8, people=0, moving_px=12.0, speed_kmph=8.6, moving_pps=24.0)
    assert rules.check(flowing, 0) == [] and rules.check(flowing, 20) == []
    rules.check(jam, 30)
    assert [f[0] for f in rules.check(jam, 39)] == ["congestion"]

    crash = Observation(vehicles=1, people=0, moving_px=None, speed_kmph=None, accident_conf=0.82)
    fired = rules.check(crash, 50)  # already confirmed by N detections in a row: no extra wait
    assert fired[0][0] == "accident" and fired[0][1] == 0.82
    assert fired[0][2]["source"] == "accident model"
    weak = Observation(vehicles=1, people=0, moving_px=None, speed_kmph=None, accident_conf=0.3)
    assert Rules(0, 0, 6, 15).check(weak, 1) == []


def test_supervisor_uploads_a_demo_video_and_removes_it(client, db, tmp_path, monkeypatch, sent):
    from app.core.config import get_settings
    from app.services.analytics import cameras

    monkeypatch.setattr(get_settings(), "demo_dir", str(tmp_path / "demo"))
    clip = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 5, (160, 90))
    for _ in range(10):
        writer.write(np.zeros((90, 160, 3), np.uint8))
    writer.release()
    sup, op = token(client, "supervisor"), token(client, "operator")

    upload = lambda headers, name="clip.mp4", data=None: client.post(  # noqa: E731
        "/api/v1/cameras/demo", headers=headers,
        files={"video": (name, data if data is not None else clip.read_bytes(), "video/mp4")},
    )  # fmt: skip
    assert upload(op).status_code == 403
    assert upload(sup, "notes.txt", b"hello").status_code == 400
    assert upload(sup, "broken.mp4", b"not a video").status_code == 400
    r = upload(sup)
    assert r.status_code == 201 and r.json()["id"] == "DEMO"
    ids = [c["id"] for c in client.get("/api/v1/cameras", headers=op).json()["items"]]
    assert "DEMO" in ids and cameras.get("DEMO") is not None

    # alerts from the demo video never reach municipal statistics
    from datetime import UTC, datetime

    alerts.on_camera_alert("DEMO", "accident", 0.8, {}, [], False)
    period = datetime.now(UTC).astimezone().strftime("%Y-%m")
    preview = client.get(
        "/api/v1/bridge/stats-preview", params={"period": period}, headers=token(client, "padmin")
    )
    assert preview.json()["accident_hotspots"] == []

    assert client.delete("/api/v1/cameras/demo", headers=sup).status_code == 204
    assert cameras.get("DEMO") is None and list((tmp_path / "demo").glob("demo-*")) == []
    ids = [c["id"] for c in client.get("/api/v1/cameras", headers=op).json()["items"]]
    assert "DEMO" not in ids
    actions = [r.action for r in db.query(AuditLog)]
    assert "camera.demo_upload" in actions and "camera.demo_remove" in actions


def test_demo_tile_is_hidden_after_a_restart_when_the_video_is_gone(client, db, tmp_path, monkeypatch):
    from app.core.config import get_settings
    from app.main import _resume_demo_video
    from app.models import Camera

    monkeypatch.setattr(get_settings(), "demo_dir", str(tmp_path / "empty"))
    db.add(Camera(id="DEMO", name="Uploaded demo video", lat=16.58, lng=74.31, enabled=True))
    db.commit()
    _resume_demo_video()
    db.expire_all()
    assert db.get(Camera, "DEMO").enabled is False


def test_reset_passwords_applies_the_seed_password(client, db, monkeypatch):
    from app.core.config import get_settings
    from app.seed import reset_passwords

    monkeypatch.setattr(get_settings(), "seed_password", "Kagal2026")
    assert reset_passwords(db) >= 1
    r = client.post("/api/v1/auth/login", json={"username": "supervisor", "password": "Kagal2026"})
    assert r.status_code == 200
