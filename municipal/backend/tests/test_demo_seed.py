"""Demo data with real photos (app/seed.py: --demo and --demo-photos)."""

from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select

from app.agents import vision
from app.core.constants import load_constants
from app.models import Complaint, TimelineEvent
from app.seed import (
    DEMO_COMPLAINTS,
    DEMO_PHOTO_DIR,
    RECENT_DEMO,
    demo_photo,
    seed_demo,
    seed_demo_photos,
    triage_demo_reports,
)
from tests.test_complaints import citizen_token, submit


@pytest.fixture(autouse=True)
def media_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.media.media_root", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def photo_model(monkeypatch):
    """Stands in for YOLO: it "sees" the category each demo photo was chosen for."""
    seen = {p.read_bytes(): p.stem.rsplit("-", 1)[0] for p in DEMO_PHOTO_DIR.glob("*.jpg")}

    def detect(image):
        category = seen.get(image)
        if category is None:
            return []
        return [vision.Detection(category, category, 0.81, [0.2, 0.2, 0.7, 0.8], "fake-yolo")]

    monkeypatch.setattr("app.agents.vision.detect", detect)


def events(db, complaint):
    return db.scalars(
        select(TimelineEvent)
        .where(TimelineEvent.complaint_id == complaint.id)
        .order_by(TimelineEvent.created_at, TimelineEvent.id)
    ).all()


def test_demo_photos_are_real_jpegs_with_known_categories_and_credits():
    categories = set(load_constants()["categories"])
    files = sorted(DEMO_PHOTO_DIR.glob("*.jpg"))
    sources = (DEMO_PHOTO_DIR / "SOURCES.md").read_text(encoding="utf-8")
    assert files
    for path in files:
        assert path.stem.rsplit("-", 1)[0] in categories, path.name
        assert path.name in sources, f"{path.name} has no credit in SOURCES.md"
        with Image.open(path) as image:
            assert image.format == "JPEG" and max(image.size) <= 1280
    assert all(demo_photo(r[0], name=r[5]) for r in RECENT_DEMO)
    # a named photo (the open manhole) is never given to an unrelated report of its category
    assert all(demo_photo("drainage_overflow", n).stem[-1].isdigit() for n in range(4))
    assert demo_photo("other") is None  # "Broken bench" must not get a manhole photo


def test_demo_seed_stores_a_photo_where_the_category_has_one(db, media_in_tmp):
    assert seed_demo(db) == len(DEMO_COMPLAINTS)
    for complaint in db.query(Complaint):
        if demo_photo(complaint.category):
            assert complaint.photo_path and (media_in_tmp / complaint.photo_path).is_file()
        else:
            assert complaint.photo_path is None


def test_demo_photos_adds_recent_reports_once_and_fills_older_ones(client, db, media_in_tmp):
    seed_demo(db)
    for complaint in db.query(Complaint):
        complaint.photo_path = None  # demo data from before photos existed
    citizen_complaint = submit(client, citizen_token(client), category="pothole")
    db.commit()

    added, given, triaged = seed_demo_photos(db, places=1)
    assert added == len(RECENT_DEMO)
    assert given == sum(1 for category, *_ in DEMO_COMPLAINTS if demo_photo(category))
    assert triaged == given  # the older reports had never been through the AI

    recent = db.query(Complaint).filter(Complaint.description.in_([r[4] for r in RECENT_DEMO]))
    statuses = {c.description: c.status for c in recent}
    assert all(c.photo_path for c in recent)
    assert {statuses[r[4]] for r in RECENT_DEMO} == {"new", "assigned", "in_progress"}
    assert db.get(Complaint, citizen_complaint["id"]).reporter.phone != "+919800000001"

    assert seed_demo_photos(db) == (0, 0, 0)  # run again: nothing new


def test_recent_demo_reports_are_filed_by_the_ai_like_a_citizens(db, photo_model):
    """No category is given: the photo model decides, as for a citizen who accepts the app's
    suggestion. Priority, summary and the photo check come from the normal intake."""
    seed_demo_photos(db, places=1)
    now = datetime.now(UTC)

    for category, _ward, hours_ago, _status, description, _photo in RECENT_DEMO:
        report = db.scalar(select(Complaint).where(Complaint.description == description))
        assert report.category == category, description
        assert report.ai["model"] == "yolo"
        assert report.ai["detections"][0]["label"] == category
        assert report.ai["summary"] and report.ai["severity"]
        assert report.photo_meta["live"] is True and report.photo_meta["source"] == "app"
        created = report.created_at.replace(tzinfo=UTC)
        assert timedelta(hours=hours_ago) <= now - created <= timedelta(hours=hours_ago, minutes=51)
        first, second = events(db, report)[:2]
        assert (first.type, second.type) == ("created", "classified")
        assert first.created_at == second.created_at == report.created_at
        assert "81% confident" in second.note


def test_old_demo_reports_get_the_ai_check(db, photo_model):
    seed_demo(db)
    reports = {c.description: c for c in db.query(Complaint)}
    # a report nobody has started on moves to what the photo shows ...
    wrong = reports["Pothole outside Tarabai Park garden"]
    wrong.category, wrong.department = "garbage", "sanitation"
    # ... one already being worked on keeps its category
    busy = reports["Big pothole near bus stop, two-wheelers falling at night"]
    busy.category, busy.status = "road_damage", "in_progress"
    db.commit()

    done = triage_demo_reports(db)
    db.commit()
    with_photo = [c for c in db.query(Complaint) if c.photo_path]
    assert len(done) == len(with_photo) and all(c.ai and c.ai["model"] for c in with_photo)
    assert (wrong.category, wrong.department) == ("pothole", "roads")
    assert "re-filed from garbage" in events(db, wrong)[1].note
    assert busy.category == "road_damage" and busy.status == "in_progress"
    assert triage_demo_reports(db) == []  # only once
