"""
FAISS index wrapper for scheme embeddings.

Uses IndexFlatIP (inner product) over L2-normalized vectors, which is
mathematically equivalent to cosine similarity ranking — the standard
choice for Sentence-Transformers embeddings (which are normalized).

Since FAISS indexes only store vectors (not arbitrary metadata), a parallel
`id_map` list tracks which scheme_id corresponds to which row in the index.
The index + id_map are persisted together to disk so the API process can
load them at startup rather than rebuilding on every request; the weekly
scraper job (and an admin-triggered manual reindex) are what rebuild it.
"""
import logging
import pickle
from pathlib import Path
from typing import List, Optional, Tuple

import faiss
import numpy as np

logger = logging.getLogger(__name__)


class SchemeFaissIndex:
    def __init__(self, dimension: int):
        self.dimension = dimension
        self.index = faiss.IndexFlatIP(dimension)
        self.id_map: List[str] = []  # row i in self.index corresponds to id_map[i]

    @property
    def size(self) -> int:
        return self.index.ntotal

    def build(self, vectors: np.ndarray, scheme_ids: List[str]) -> None:
        """Replaces the index entirely with the given vectors/ids."""
        if vectors.shape[0] != len(scheme_ids):
            raise ValueError("vectors and scheme_ids must have the same length")
        self.index = faiss.IndexFlatIP(self.dimension)
        if vectors.shape[0] > 0:
            self.index.add(vectors.astype("float32"))
        self.id_map = list(scheme_ids)

    def add(self, vectors: np.ndarray, scheme_ids: List[str]) -> None:
        """Appends new vectors to the existing index (used for incremental updates)."""
        if vectors.shape[0] != len(scheme_ids):
            raise ValueError("vectors and scheme_ids must have the same length")
        if vectors.shape[0] == 0:
            return
        self.index.add(vectors.astype("float32"))
        self.id_map.extend(scheme_ids)

    def search(self, query_vector: np.ndarray, top_k: int = 10) -> List[Tuple[str, float]]:
        """Returns up to top_k (scheme_id, similarity_score) pairs, best first."""
        if self.index.ntotal == 0:
            return []
        query = query_vector.astype("float32").reshape(1, -1)
        k = min(top_k, self.index.ntotal)
        scores, indices = self.index.search(query, k)
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx == -1:
                continue
            results.append((self.id_map[idx], float(score)))
        return results

    def save(self, directory: str) -> None:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(path / "schemes.index"))
        with open(path / "id_map.pkl", "wb") as f:
            pickle.dump({"dimension": self.dimension, "id_map": self.id_map}, f)
        logger.info("Saved FAISS index (%d vectors) to %s", self.size, directory)

    @classmethod
    def load(cls, directory: str) -> Optional["SchemeFaissIndex"]:
        path = Path(directory)
        index_file = path / "schemes.index"
        map_file = path / "id_map.pkl"
        if not index_file.exists() or not map_file.exists():
            logger.warning("No FAISS index found at %s — a reindex is needed before semantic search will work.", directory)
            return None

        with open(map_file, "rb") as f:
            meta = pickle.load(f)

        instance = cls(dimension=meta["dimension"])
        instance.index = faiss.read_index(str(index_file))
        instance.id_map = meta["id_map"]
        logger.info("Loaded FAISS index (%d vectors) from %s", instance.size, directory)
        return instance
