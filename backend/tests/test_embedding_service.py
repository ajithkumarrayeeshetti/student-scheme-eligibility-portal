"""
Tests for app/services/embedding_service.py.
"""
import numpy as np

from app.services.embedding_service import DeterministicHashEncoder, EmbeddingService


def test_deterministic_hash_encoder_is_deterministic():
    encoder = DeterministicHashEncoder(dimension=128)
    v1 = encoder.encode(["hello world"])
    v2 = encoder.encode(["hello world"])
    assert np.allclose(v1, v2)


def test_deterministic_hash_encoder_produces_normalized_vectors():
    encoder = DeterministicHashEncoder(dimension=128)
    vectors = encoder.encode(["a scholarship for engineering students"])
    norm = np.linalg.norm(vectors[0])
    assert abs(norm - 1.0) < 1e-5


def test_deterministic_hash_encoder_shared_vocabulary_scores_higher_similarity():
    encoder = DeterministicHashEncoder(dimension=256)
    texts = [
        "scholarship for engineering students in Gujarat",
        "scholarship for engineering students in Maharashtra",  # shares most words
        "cooking recipes for Italian pasta dishes",  # shares no words
    ]
    vectors = encoder.encode(texts)
    sim_similar = float(np.dot(vectors[0], vectors[1]))
    sim_different = float(np.dot(vectors[0], vectors[2]))
    assert sim_similar > sim_different


def test_deterministic_hash_encoder_empty_text_returns_zero_vector():
    encoder = DeterministicHashEncoder(dimension=64)
    vectors = encoder.encode([""])
    assert np.allclose(vectors[0], np.zeros(64))


def test_embedding_service_with_injected_encoder_uses_it_directly():
    encoder = DeterministicHashEncoder(dimension=64)
    service = EmbeddingService(encoder=encoder)
    assert service.dimension == 64
    assert service.using_fallback is True
    vectors = service.embed_texts(["test"])
    assert vectors.shape == (1, 64)


def test_embedding_service_falls_back_gracefully_without_real_model():
    """
    In this environment sentence-transformers' full dependency chain
    (transformers/torch + downloaded model weights) isn't available, so
    the default constructor must fall back rather than raise.
    """
    service = EmbeddingService()
    assert service.using_fallback is True
    assert service.dimension == 384
    vectors = service.embed_texts(["a test sentence"])
    assert vectors.shape == (1, 384)


def test_embed_text_singular_helper_matches_embed_texts():
    encoder = DeterministicHashEncoder(dimension=32)
    service = EmbeddingService(encoder=encoder)
    single = service.embed_text("hello")
    batch = service.embed_texts(["hello"])
    assert np.allclose(single, batch[0])


def test_embed_texts_empty_list_returns_empty_array():
    encoder = DeterministicHashEncoder(dimension=32)
    service = EmbeddingService(encoder=encoder)
    result = service.embed_texts([])
    assert result.shape == (0, 32)
