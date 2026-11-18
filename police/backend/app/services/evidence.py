"""Evidence: an alert's last seconds of video are kept in RAM only, for `evidence_hold_minutes`.
An operator may request a clip (with a reason); only a supervisor (not the same person) can
approve. Approved clips are written AES-256-GCM encrypted and deleted after
`evidence_retention_days`. Every step is in the audit trail. Rejected or unanswered requests:
the RAM copy is dropped and nothing is ever written (docs/Architecture.md §5.4)."""

import base64
import hashlib
import os
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.models import Alert, EvidenceClip, EvidenceRequest, User
from app.services import audit
from app.services.analytics import Frame


@dataclass
class Held:
    frames: list[Frame]
    expires: float


class HoldStore:
    """alert id -> its RAM frames, until a decision or the hold time runs out."""

    def __init__(self) -> None:
        self._items: dict[int, Held] = {}
        self._lock = threading.Lock()

    def put(self, alert_id: int, frames: list[Frame]) -> None:
        minutes = get_settings().evidence_hold_minutes
        with self._lock:
            self._items[alert_id] = Held(frames, time.time() + minutes * 60)

    def get(self, alert_id: int) -> Held | None:
        with self._lock:
            held = self._items.get(alert_id)
            if held and held.expires < time.time():
                del self._items[alert_id]
                return None
            return held

    def drop(self, alert_id: int) -> None:
        with self._lock:
            self._items.pop(alert_id, None)

    def extend(self, alert_id: int) -> None:
        """A pending request keeps the frames until the supervisor decides (same hold again)."""
        with self._lock:
            if alert_id in self._items:
                minutes = get_settings().evidence_hold_minutes
                self._items[alert_id].expires = time.time() + minutes * 60

    def sweep(self) -> list[int]:
        now = time.time()
        with self._lock:
            gone = [k for k, v in self._items.items() if v.expires < now]
            for k in gone:
                del self._items[k]
        return gone


holds = HoldStore()


def _key() -> bytes:
    settings = get_settings()
    if settings.evidence_key:
        key = base64.b64decode(settings.evidence_key)
        if len(key) != 32:
            raise RuntimeError("EVIDENCE_KEY must be 32 bytes (base64)")
        return key
    return hashlib.sha256(("dev-evidence:" + settings.jwt_secret).encode()).digest()


def encrypt(data: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(_key()).encrypt(nonce, data, b"mycityai-police-evidence")


def decrypt(blob: bytes) -> bytes:
    return AESGCM(_key()).decrypt(blob[:12], blob[12:], b"mycityai-police-evidence")


def encode_mp4(frames: list[Frame], fps: float) -> bytes:
    """Frames -> MP4 bytes. The plain video only exists in a temp file for a moment."""
    import cv2
    import numpy as np

    first = cv2.imdecode(np.frombuffer(frames[0].jpeg, np.uint8), cv2.IMREAD_COLOR)
    height, width = first.shape[:2]
    fd, tmp = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    try:
        writer = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
        for f in frames:
            writer.write(cv2.imdecode(np.frombuffer(f.jpeg, np.uint8), cv2.IMREAD_COLOR))
        writer.release()
        with open(tmp, "rb") as fh:
            return fh.read()
    finally:
        os.remove(tmp)


def evidence_dir():
    path = get_settings().path(get_settings().evidence_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


# --- flow ------------------------------------------------------------------------------


def request_clip(db: Session, alert: Alert, user: User, reason: str) -> EvidenceRequest:
    if alert.evidence in ("requested", "saved"):
        raise APIError(409, "EVIDENCE_ALREADY_REQUESTED", f"Evidence is already {alert.evidence}")
    if holds.get(alert.id) is None:
        raise APIError(
            409, "EVIDENCE_GONE",
            "The video of this alert is no longer in memory (it is kept only for a short time)",
        )  # fmt: skip
    holds.extend(alert.id)
    req = EvidenceRequest(alert_id=alert.id, requested_by_id=user.id, reason=reason)
    alert.evidence = "requested"
    alert.updated_at = datetime.now(UTC)
    db.add(req)
    db.flush()
    audit.record(db, "evidence.request", actor=user, entity=f"alert:{alert.id}",
                 details={"request_id": req.id, "reason": reason}, commit=False)  # fmt: skip
    db.commit()
    return req


def decide(db: Session, req: EvidenceRequest, user: User, approve: bool, note: str | None):
    if req.status != "pending":
        raise APIError(409, "ALREADY_DECIDED", f"This request is already {req.status}")
    if req.requested_by_id == user.id:
        raise APIError(403, "FOUR_EYES", "Someone else must approve your own evidence request")
    now = datetime.now(UTC)
    alert = req.alert
    req.decided_by_id, req.decided_at, req.decision_note = user.id, now, note
    clip = None
    if approve:
        held = holds.get(alert.id)
        if held is None or not held.frames:
            req.status = "expired"
            alert.evidence = "expired"
            db.commit()
            raise APIError(409, "EVIDENCE_GONE", "The video expired from memory before approval")
        data = encode_mp4(held.frames, get_settings().analytics_fps)
        name = f"clip-{alert.id}-{req.id}.bin"
        (evidence_dir() / name).write_bytes(encrypt(data))
        days = get_settings().evidence_retention_days
        clip = EvidenceClip(
            request_id=req.id, alert_id=alert.id, file_name=name,
            sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data),
            frames=len(held.frames), expires_at=now + timedelta(days=days),
        )  # fmt: skip
        db.add(clip)
        req.status = "approved"
        alert.evidence = "saved"
    else:
        req.status = "rejected"
        alert.evidence = "rejected"
    holds.drop(alert.id)  # either way the RAM copy goes
    alert.updated_at = now
    db.flush()
    audit.record(
        db, "evidence.approve" if approve else "evidence.reject", actor=user,
        entity=f"alert:{alert.id}",
        details={"request_id": req.id, "clip_id": clip.id if clip else None, "note": note},
        commit=False,
    )  # fmt: skip
    db.commit()
    return clip


def read_clip(db: Session, clip: EvidenceClip, user: User, ip: str | None) -> bytes:
    if clip.deleted_at is not None:
        raise APIError(
            410, "EVIDENCE_DELETED", "This clip passed its retention period and was deleted"
        )
    data = decrypt((evidence_dir() / clip.file_name).read_bytes())
    if hashlib.sha256(data).hexdigest() != clip.sha256:
        raise APIError(500, "EVIDENCE_TAMPERED", "The clip does not match its fingerprint")
    audit.record(db, "evidence.view", actor=user, entity=f"clip:{clip.id}", ip=ip)
    return data


def housekeeping(db: Session) -> dict:
    """Run every minute: drop RAM copies past their hold time, expire their pending requests,
    delete clips past retention."""
    dropped = holds.sweep()
    expired = 0
    for req in db.scalars(select(EvidenceRequest).where(EvidenceRequest.status == "pending")):
        if holds.get(req.alert_id) is None:
            req.status = "expired"
            req.alert.evidence = "expired"
            expired += 1
    deleted = 0
    now = datetime.now(UTC)
    for clip in db.scalars(select(EvidenceClip).where(EvidenceClip.deleted_at.is_(None))):
        expires = clip.expires_at if clip.expires_at.tzinfo else clip.expires_at.replace(tzinfo=UTC)
        if expires <= now:
            (evidence_dir() / clip.file_name).unlink(missing_ok=True)
            clip.deleted_at = now
            deleted += 1
            audit.record(db, "evidence.auto_delete", actor_name="system",
                         entity=f"clip:{clip.id}", commit=False)  # fmt: skip
    db.commit()
    return {"dropped": len(dropped), "expired": expired, "deleted": deleted}
