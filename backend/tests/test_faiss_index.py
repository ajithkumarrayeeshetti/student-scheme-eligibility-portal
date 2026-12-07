"""
Tests for app/utils/faiss_index.py.
"""
import numpy as np
import pytest

from app.utils.faiss_index import SchemeFaissIndex


def _normalized_vectors(n: int, dim: int, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    vectors = rng.random((n, dim)).astype("float32")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / norms


def test_build_and_search_returns_best_match_first():
    dim = 16
    index = SchemeFaissIndex(dimension=dim)
    vectors = _normalized_vectors(5, dim)
    ids = [f"scheme_{i}" for i in range(5)]
    index.build(vectors, ids)

    assert index.size == 5
    results = index.search(vectors[2], top_k=1)
    assert results[0][0] == "scheme_2"
    assert results[0][1] > 0.99  # searching with the exact same vector -> near-perfect similarity


def test_search_respects_top_k():
    dim = 8
    index = SchemeFaissIndex(dimension=dim)
    vectors = _normalized_vectors(10, dim)
    ids = [f"scheme_{i}" for i in range(10)]
    index.build(vectors, ids)

    results = index.search(vectors[0], top_k=3)
    assert len(results) == 3


def test_search_on_empty_index_returns_empty_list():
    index = SchemeFaissIndex(dimension=16)
    results = index.search(np.zeros(16, dtype="float32"), top_k=5)
    assert results == []


def test_build_raises_on_mismatched_lengths():
    index = SchemeFaissIndex(dimension=8)
    vectors = _normalized_vectors(3, 8)
    with pytest.raises(ValueError):
        index.build(vectors, ["only_one_id"])


def test_add_appends_to_existing_index():
    dim = 8
    index = SchemeFaissIndex(dimension=dim)
    index.build(_normalized_vectors(2, dim), ["a", "b"])
    index.add(_normalized_vectors(2, dim, seed=99), ["c", "d"])
    assert index.size == 4
    assert index.id_map == ["a", "b", "c", "d"]


def test_save_and_load_round_trip(tmp_path):
    dim = 12
    index = SchemeFaissIndex(dimension=dim)
    vectors = _normalized_vectors(4, dim)
    ids = ["s1", "s2", "s3", "s4"]
    index.build(vectors, ids)

    save_dir = str(tmp_path / "faiss_data")
    index.save(save_dir)

    loaded = SchemeFaissIndex.load(save_dir)
    assert loaded is not None
    assert loaded.size == 4
    assert loaded.id_map == ids

    results = loaded.search(vectors[1], top_k=1)
    assert results[0][0] == "s2"


def test_load_returns_none_when_no_index_exists(tmp_path):
    empty_dir = str(tmp_path / "does_not_exist")
    result = SchemeFaissIndex.load(empty_dir)
    assert result is None


def test_build_with_zero_vectors_is_valid():
    index = SchemeFaissIndex(dimension=8)
    index.build(np.zeros((0, 8), dtype="float32"), [])
    assert index.size == 0
