"""Demo data with real photos (app/seed.py: --demo and --demo-photos)."""

import pytest
from PIL import Image

from app.core.constants import load_constants
from app.models import Complaint
from app.seed import (
    DEMO_COMPLAINTS,
    DEMO_PHOTO_DIR,
    RECENT_DEMO,
    demo_photo,
    seed_demo,
    seed_demo_photos,
)
from tests.test_complaints import citizen_token, submit


@pytest.fixture(autouse=True)
def media_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.media.media_root", lambda: tmp_path)
    return tmp_path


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

    added, given = seed_demo_photos(db)
    assert added == len(RECENT_DEMO)
    assert given == sum(1 for category, *_ in DEMO_COMPLAINTS if demo_photo(category))

    recent = db.query(Complaint).filter(Complaint.description.in_([r[4] for r in RECENT_DEMO]))
    statuses = {c.description: c.status for c in recent}
    assert all(c.photo_path for c in recent)
    assert {statuses[r[4]] for r in RECENT_DEMO} == {"new", "assigned", "in_progress"}
    assert db.get(Complaint, citizen_complaint["id"]).reporter.phone != "+919800000001"

    assert seed_demo_photos(db) == (0, 0)  # run again: nothing new
