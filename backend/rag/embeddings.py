"""Embedding generation using Google Gemini API with deterministic local fallback."""

import hashlib
import logging
import math
import re
from typing import List

from backend.config import get_settings

logger = logging.getLogger(__name__)

DEFAULT_EMBEDDING_DIM = 384


def _local_deterministic_embedding(text: str, dim: int = DEFAULT_EMBEDDING_DIM) -> List[float]:
    """Generate a deterministic normalized bag-of-ngrams vector when external embedding API is unavailable."""
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec

    features = list(tokens)
    for i in range(len(tokens) - 1):
        features.append(f"{tokens[i]}_{tokens[i+1]}")

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def generate_embeddings(texts: List[str], *, allow_fallback: bool = True) -> List[List[float]]:
    """Generate embeddings for a list of strings via google-genai SDK."""
    if not texts:
        return []

    settings = get_settings()
    if settings.GEMINI_API_KEY and settings.APP_ENV != "test":
        try:
            from google import genai

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            result = client.models.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL,
                contents=texts,
            )
            if getattr(result, "embeddings", None):
                return [list(item.values) for item in result.embeddings]
        except Exception as exc:
            logger.warning("Gemini embedding request failed, using local fallback: %s", exc)
            if not allow_fallback:
                raise

    return [_local_deterministic_embedding(t) for t in texts]
