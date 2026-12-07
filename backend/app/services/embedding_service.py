"""
Embedding generation service.

TextEncoder is a small protocol so the embedding backend is swappable:
  - SentenceTransformerEncoder: the real production encoder (all-MiniLM-L6-v2
    by default), used to generate genuine semantic embeddings.
  - DeterministicHashEncoder: a bag-of-words hashing encoder used ONLY as a
    safety-net fallback when sentence-transformers/model weights aren't
    available (e.g. no network access to huggingface.co), and explicitly in
    tests so unit tests never depend on downloading a real model. It is NOT
    semantically meaningful beyond crude lexical overlap — it exists so the
    app degrades to keyword-like behavior instead of crashing, and so the
    semantic-search code path is fully unit-testable offline.

EmbeddingService is the thing the rest of the app imports; it picks a real
encoder if possible and logs loudly if it had to fall back.
"""
import hashlib
import logging
import re
from typing import List, Optional, Protocol

import numpy as np

logger = logging.getLogger(__name__)

EMBEDDING_DIM_FALLBACK = 384  # matches all-MiniLM-L6-v2's output dim, so FAISS index dim stays consistent


class TextEncoder(Protocol):
    dimension: int

    def encode(self, texts: List[str]) -> np.ndarray:
        """Returns an (len(texts), dimension) float32 array of L2-normalized vectors."""
        ...


class SentenceTransformerEncoder:
    """Real semantic encoder. Requires `sentence-transformers` + model weights."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer  # heavy import, kept lazy

        self._model = SentenceTransformer(model_name)
        self.dimension = self._model.get_sentence_embedding_dimension()
        self.model_name = model_name

    def encode(self, texts: List[str]) -> np.ndarray:
        vectors = self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return vectors.astype("float32")


class DeterministicHashEncoder:
    """
    Offline/test fallback encoder. Produces a deterministic, normalized
    bag-of-words hash vector per text. Two texts sharing more vocabulary get
    higher cosine similarity — a crude proxy for semantic similarity, good
    enough to exercise the FAISS/ranking pipeline in tests without a real
    model, but NOT a substitute for genuine sentence embeddings in production.
    """

    def __init__(self, dimension: int = EMBEDDING_DIM_FALLBACK):
        self.dimension = dimension

    def _hash_token(self, token: str) -> int:
        digest = hashlib.md5(token.encode("utf-8")).hexdigest()
        return int(digest, 16) % self.dimension

    def encode(self, texts: List[str]) -> np.ndarray:
        from app.services.nlp_preprocessing_service import _get_stopwords
        stopwords = _get_stopwords()

        vectors = np.zeros((len(texts), self.dimension), dtype="float32")
        for i, text in enumerate(texts):
            tokens = re.findall(r"[a-z0-9']+", text.lower())
            # Stopwords are excluded so generic/unrelated queries (e.g. "what
            # is the capital of France") don't spuriously overlap with every
            # scheme's text purely via shared common function words — a real
            # Sentence-Transformer wouldn't have this failure mode since it
            # captures meaning rather than raw token identity, but this
            # fallback needs the filter to keep the relevance guardrail
            # (chatbot_service.MIN_SEMANTIC_RELEVANCE) meaningful offline.
            content_tokens = [t for t in tokens if t not in stopwords and len(t) > 1]
            for token in content_tokens:
                vectors[i, self._hash_token(token)] += 1.0
            norm = np.linalg.norm(vectors[i])
            if norm > 0:
                vectors[i] /= norm
        return vectors


class EmbeddingService:
    def __init__(self, encoder: Optional[TextEncoder] = None, model_name: str = "all-MiniLM-L6-v2"):
        if encoder is not None:
            self.encoder = encoder
            self.using_fallback = isinstance(encoder, DeterministicHashEncoder)
            return

        try:
            self.encoder = SentenceTransformerEncoder(model_name=model_name)
            self.using_fallback = False
            logger.info("EmbeddingService using SentenceTransformerEncoder (%s).", model_name)
        except Exception as exc:  # noqa: BLE001 — ImportError, OSError (no net), etc.
            logger.warning(
                "Could not load sentence-transformers model '%s' (%s). Falling back to "
                "DeterministicHashEncoder — semantic search quality will be degraded to "
                "lexical overlap until real model weights are available.",
                model_name, exc,
            )
            self.encoder = DeterministicHashEncoder()
            self.using_fallback = True

    @property
    def dimension(self) -> int:
        return self.encoder.dimension

    def embed_texts(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype="float32")
        return self.encoder.encode(texts)

    def embed_text(self, text: str) -> np.ndarray:
        return self.embed_texts([text])[0]
