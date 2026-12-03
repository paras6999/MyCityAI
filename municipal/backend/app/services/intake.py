"""Filing a citizen complaint (API.md §5.2): AI triage → complaint → photo → duplicate merge.

The citizen route first checks who may submit and whether the photo is live, then calls
`file_complaint`. The demo seed (app/seed.py) files its reports the same way, so demo reports
are classified by the same photo models (YOLO, CLIP, keywords) as real ones.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.agents.orchestrator import run_triage
from app.models import Complaint, User
from app.services import announcements, fairness, live_photo
from app.services import complaints as service
from app.services.media import mime_for, save_complaint_photo


def file_complaint(
    db: Session,
    reporter: User,
    *,
    image: bytes,
    extension: str,
    lat: float,
    lng: float,
    photo_check: live_photo.LivePhotoCheck,
    description: str | None = None,
    address: str | None = None,
    category: str | None = None,
    language: str | None = None,
    accuracy_m: float | None = None,
    created_at: datetime | None = None,
) -> tuple[Complaint, Complaint | None]:
    """(the new complaint, the open complaint it was merged into or None). `category` is the
    citizen's own choice; None lets the AI decide. Caller commits."""
    triage = run_triage(
        db,
        image=image,
        mime_type=mime_for(extension),
        description=description,
        lat=lat,
        lng=lng,
        chosen_category=category,
    )
    # Citizens whose earlier complaints were confirmed false go a little lower in the queue
    reporter_trust = fairness.trust(db, reporter.id)
    priority = triage.priority
    ai_info = triage.ai_info
    if reporter_trust["score"] < fairness.LOW_TRUST:
        priority = max(0, priority - service.LOW_TRUST_PENALTY)
        ai_info = {**(ai_info or {}), "reporter_trust": reporter_trust["score"]}
    complaint = service.create_complaint(
        db,
        reporter=reporter,
        category=triage.category,
        lat=lat,
        lng=lng,
        description=description,
        address=address,
        language=language or reporter.language,
        priority=priority,
        ai=ai_info,
        embedding=triage.embedding,
        accuracy_m=accuracy_m,
        created_at=created_at,
    )
    complaint.photo_meta = photo_check.to_json()
    # Stored and served without EXIF (exact GPS, phone model): privacy.
    stored = live_photo.strip_metadata(image, extension)
    complaint.photo_path = save_complaint_photo(complaint.id, "photo", stored, extension)

    original = db.get(Complaint, triage.duplicate_id) if triage.duplicate_id else None
    if original is not None:
        service.merge_into(db, complaint, original)
        return complaint, original
    # same problem reported again near a rejected complaint -> ward rep checks the rejection
    fairness.check_rereports(db, complaint)
    # e.g. "no water" during an announced shutdown: tell the citizen right away.
    explained = announcements.explaining(db, complaint.category, complaint.ward_id)
    if explained is not None:
        language = complaint.language
        note = (
            f"{announcements.text_in(explained.title, language)}: "
            f"{announcements.text_in(explained.message, language)}"
        )
        service.add_event(db, complaint, "auto_reply", note=note)
    return complaint, None
