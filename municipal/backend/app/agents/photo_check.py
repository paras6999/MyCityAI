"""Offline 'is this a civic photo?' check with CLIP (zero-shot, no training).

CLIP scores how well the photo matches short descriptions. We give it civic scenes (a pothole,
garbage on a street, ...) and non-civic ones (a document or certificate, a screenshot, a selfie,
a room indoors, a blank photo). It only runs when the YOLO models found nothing, so it costs
~0.5 s now and then. Runs on this server (free, the photo never leaves it); the model
(`clip-ViT-B-32`, ~600 MB) downloads once into the Hugging Face cache.

Like the other agents it never blocks a complaint: if the model is unavailable, `classify`
returns None and triage works as before. The citizen can still submit a flagged photo; the
officer decides.
"""

import io
import logging
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# category -> description (categories from shared/constants.json)
CIVIC: dict[str, str] = {
    "pothole": "a photo of a pothole in a road",
    "road_damage": "a photo of a damaged, cracked road",
    "garbage": "a photo of garbage or trash lying on a street",
    "illegal_dumping": "a photo of construction debris dumped by a road",
    "water_leakage": "a photo of water leaking from a pipe or tap",
    "pipeline_burst": "a photo of a burst water pipe spraying water",
    "streetlight": "a photo of a street light pole",
    "drainage_overflow": "a photo of an overflowing drain or gutter with dirty water",
    "waterlogging": "a photo of a flooded street with standing water",
    "fallen_tree": "a photo of a fallen tree blocking a road",
    "stray_animals": "a photo of stray dogs or cows on a street",
    "other": "a photo of a street or public place in a town",
}
NOT_CIVIC: dict[str, str] = {
    "document": "a photo of a document, certificate or printed paper",
    "screenshot": "a screenshot of a phone or computer screen",
    "selfie": "a selfie or portrait photo of a person's face",
    "indoor": "a photo of the inside of a room or office",
    "blank": "a blank, black or blurry photo",
    "object": "a close-up photo of a small object like a pen, phone or bottle",
}


@dataclass
class SceneResult:
    is_civic: bool
    civic_score: float  # 0-1: share of CLIP's belief on the civic descriptions
    label: str  # best matching description key, e.g. "pothole" or "document"
    category: str | None  # civic category CLIP suggests, if confident enough
    category_score: float = 0.0  # 0-1: CLIP's belief in that category's description

    def to_json(self) -> dict[str, Any]:
        return {"civic": self.is_civic, "civic_score": round(self.civic_score, 2),
                "label": self.label}  # fmt: skip


@lru_cache
def _load() -> tuple[Any, Any] | None:
    """(model, text embeddings) or None if CLIP is unavailable."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        logger.info("sentence-transformers not installed; civic photo check is off")
        return None
    name = get_settings().scene_model
    try:
        model = SentenceTransformer(name, device="cpu")
        prompts = list(CIVIC.values()) + list(NOT_CIVIC.values())
        text = model.encode(prompts, normalize_embeddings=True)
    except Exception:
        logger.exception("Could not load photo check model %s", name)
        return None
    logger.info("Loaded photo check model %s", name)
    return model, text


def classify(image: bytes) -> SceneResult | None:
    settings = get_settings()
    if not settings.scene_check_enabled:
        return None
    loaded = _load()
    if loaded is None:
        return None
    model, text = loaded
    try:
        import numpy as np
        from PIL import Image, ImageOps

        picture = ImageOps.exif_transpose(Image.open(io.BytesIO(image))).convert("RGB")
        vector = model.encode(picture, normalize_embeddings=True)
    except Exception:
        logger.exception("Civic photo check failed; complaint goes on without it")
        return None
    logits = 100.0 * (text @ vector)
    probs = np.exp(logits - logits.max())
    probs /= probs.sum()
    labels = list(CIVIC) + list(NOT_CIVIC)
    civic_score = float(probs[: len(CIVIC)].sum())
    best = int(probs.argmax())
    best_civic = int(probs[: len(CIVIC)].argmax())
    is_civic = civic_score >= settings.scene_civic_threshold
    category = labels[best_civic]
    confident = is_civic and float(probs[best_civic]) >= settings.scene_category_threshold
    return SceneResult(
        is_civic=is_civic,
        civic_score=civic_score,
        label=labels[best],
        category=category if confident and category != "other" else None,
        category_score=float(probs[best_civic]),
    )


def summarize(category: str, score: float) -> str:
    """Short English summary when CLIP picked the category (no object was detected)."""
    looks_like = CIVIC.get(category, category.replace("_", " ")).removeprefix("a photo of ")
    return f"Photo looks like {looks_like} ({round(score * 100)}% match, our photo check)"


def preload() -> None:
    """Load CLIP in the background so the first complaint isn't slow."""
    if get_settings().scene_check_enabled:
        threading.Thread(target=_load, name="photo-check-preload", daemon=True).start()
