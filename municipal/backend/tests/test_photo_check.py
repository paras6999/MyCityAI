"""Offline CLIP check: is the photo a civic problem at all? (app/agents/photo_check.py)"""

import io

import numpy as np
import pytest
from PIL import Image

from app.agents import photo_check
from app.agents.photo_check import CIVIC, NOT_CIVIC, SceneResult
from tests.conftest import auth_header
from tests.test_complaints import PNG, citizen_token, staff_token, submit
from tests.test_vision import pothole

LABELS = list(CIVIC) + list(NOT_CIVIC)


def jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 48), (120, 120, 120)).save(out, format="JPEG")
    return out.getvalue()


@pytest.fixture(autouse=True)
def media_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.media.media_root", lambda: tmp_path)


def fake_clip(monkeypatch, best: str):
    """A CLIP stand-in whose photo embedding matches the description `best`."""
    text = np.eye(len(LABELS), dtype=np.float32)

    class Model:
        def encode(self, _picture, normalize_embeddings=True):
            return text[LABELS.index(best)]

    monkeypatch.setattr("app.agents.photo_check._load", lambda: (Model(), text))


def scene(monkeypatch, result: SceneResult | None):
    calls = []

    def classify(image):
        calls.append(image)
        return result

    monkeypatch.setattr("app.agents.photo_check.classify", classify)
    return calls


CERTIFICATE = SceneResult(is_civic=False, civic_score=0.0, label="document", category=None)


# --- the classifier itself ------------------------------------------------------------


def test_document_photo_is_not_civic(monkeypatch):
    fake_clip(monkeypatch, "document")
    result = photo_check.classify(jpeg())
    assert result is not None and result.is_civic is False and result.label == "document"
    assert result.category is None


def test_garbage_photo_is_civic_and_suggests_the_category(monkeypatch):
    fake_clip(monkeypatch, "garbage")
    result = photo_check.classify(jpeg())
    assert result.is_civic is True and result.category == "garbage"
    assert result.to_json() == {"civic": True, "civic_score": 1.0, "label": "garbage"}


def test_no_model_or_switched_off_means_no_check(monkeypatch):
    assert photo_check.classify(jpeg()) is None  # conftest: model unavailable
    fake_clip(monkeypatch, "document")
    monkeypatch.setattr(photo_check.get_settings(), "scene_check_enabled", False)
    assert photo_check.classify(jpeg()) is None


# --- in the complaint pipeline ----------------------------------------------------------


def staff_ai(client, complaint: dict, officer: str = "officer.roads") -> dict:
    return client.get(
        f"/api/v1/staff/complaints/{complaint['id']}",
        headers=auth_header(staff_token(client, officer)),
    ).json()["ai"]


def test_certificate_photo_is_flagged_and_gets_low_priority(client, monkeypatch):
    scene(monkeypatch, CERTIFICATE)
    token = citizen_token(client)
    preview = client.post(
        "/api/v1/citizen/complaints/analyze",
        data={"lat": "16.69", "lng": "74.25"},
        files={"photo": ("p.png", PNG, "image/png")},
        headers=auth_header(token),
    ).json()
    assert preview["is_civic_issue"] is False  # the app warns before submitting

    complaint = submit(client, token, category="road_damage", description="JNJK")
    staff_view = client.get(
        f"/api/v1/staff/complaints/{complaint['id']}",
        headers=auth_header(staff_token(client, "officer.roads")),
    ).json()
    assert complaint["category"] == "road_damage"  # the citizen's choice stays; officer decides
    assert staff_view["ai"]["is_civic_issue"] is False
    assert staff_view["ai"]["scene"] == {"civic": False, "civic_score": 0.0, "label": "document"}
    assert staff_view["ai"]["severity"] <= 20


def test_clip_category_is_used_when_nobody_else_knows_and_gemini_is_not_paid(client, monkeypatch):
    scene(monkeypatch, SceneResult(True, 0.98, "garbage", "garbage", category_score=0.62))
    gemini_calls = []
    monkeypatch.setattr("app.agents.gemini.analyze_issue", lambda *args: gemini_calls.append(args))
    complaint = submit(client, citizen_token(client), description="please look")
    ai = staff_ai(client, complaint, "officer.waste")
    assert complaint["category"] == "garbage"
    assert ai["model"] == "clip" and ai["is_civic_issue"] is True
    # how sure CLIP is of the category, not that the photo shows some civic problem
    assert ai["category_confidence"] == 0.62
    assert ai["summary"] == (
        "Photo looks like garbage or trash lying on a street (62% match, our photo check)"
    )
    assert gemini_calls == []


def test_clip_is_skipped_when_yolo_already_found_the_problem(client, monkeypatch):
    monkeypatch.setattr("app.agents.vision.detect", lambda image: [pothole()])
    calls = scene(monkeypatch, CERTIFICATE)
    complaint = submit(client, citizen_token(client))
    assert calls == [] and staff_ai(client, complaint)["is_civic_issue"] is True


def test_without_any_check_the_photo_is_not_accused(client, monkeypatch):
    scene(monkeypatch, None)
    complaint = submit(client, citizen_token(client), category="pothole")
    ai = staff_ai(client, complaint)
    assert ai["is_civic_issue"] is True and ai["scene"] is None
