"""Text embeddings for duplicate detection ("same problem described in other words").

Default: a free multilingual sentence-transformer running on this server, so English,
Marathi, Hindi and Hinglish descriptions compare without any paid API. It needs
`sentence-transformers` (requirements-ml.txt); the model downloads once into the Hugging Face
cache. EMBEDDING_BACKEND=gemini uses the paid Gemini API instead, `off` disables text
similarity (duplicates are then matched by place + category only).

Every function returns None when embeddings are unavailable, so complaints never fail.
"""

import logging
import threading
from functools import lru_cache
from typing import Any

from app.agents import gemini
from app.core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def _load_local() -> Any | None:
    """The sentence-transformer model, or None if the package / model is unavailable."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        logger.info("sentence-transformers not installed; duplicate check uses place + category")
        return None
    name = get_settings().embedding_model
    try:
        model = SentenceTransformer(name, device="cpu")
    except Exception:
        logger.exception("Could not load embedding model %s", name)
        return None
    logger.info("Loaded embedding model %s", name)
    return model


def embed(text: str | None) -> list[float] | None:
    text = (text or "").strip()
    if not text:
        return None
    backend = get_settings().embedding_backend
    if backend == "gemini":
        return gemini.embed_text(text)
    if backend != "local":
        return None
    model = _load_local()
    if model is None:
        return None
    try:
        vector = model.encode(text, normalize_embeddings=True)
        return [round(float(x), 6) for x in vector]
    except Exception:
        logger.exception("Local embedding failed; duplicate check uses place + category")
        return None


def preload() -> None:
    """Load the local model in the background so the first complaint isn't slow."""
    if get_settings().embedding_backend == "local":
        threading.Thread(target=_load_local, name="embedding-preload", daemon=True).start()
