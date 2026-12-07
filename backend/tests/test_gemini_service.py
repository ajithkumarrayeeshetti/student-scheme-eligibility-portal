"""
Tests for app/services/gemini_service.py. All HTTP calls are mocked — no
real network access to the Gemini API is made or required.
"""
from unittest.mock import MagicMock, patch

import pytest
import requests

from app.services import gemini_service


def test_is_configured_false_when_no_key(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    assert gemini_service.is_configured() is False


def test_is_configured_true_when_key_present(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-123")
    assert gemini_service.is_configured() is True


def test_generate_response_returns_none_without_api_key(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    result = gemini_service.generate_response("system prompt", "user prompt")
    assert result is None


def test_generate_response_success_returns_text(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-123")

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "This scheme requires SC/ST category."}]}}]
    }

    with patch.object(requests, "post", return_value=mock_response) as mock_post:
        result = gemini_service.generate_response("system prompt", "user prompt")

    assert result == "This scheme requires SC/ST category."
    _, kwargs = mock_post.call_args
    assert kwargs["params"]["key"] == "fake-test-key-123"


def test_generate_response_network_failure_returns_none(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-123")

    with patch.object(requests, "post", side_effect=requests.exceptions.ConnectionError("simulated no network")):
        result = gemini_service.generate_response("system prompt", "user prompt")

    assert result is None


def test_generate_response_http_error_returns_none(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-123")

    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("403 Forbidden")

    with patch.object(requests, "post", return_value=mock_response):
        result = gemini_service.generate_response("system prompt", "user prompt")

    assert result is None


def test_generate_response_empty_candidates_returns_none(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-123")

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"candidates": []}

    with patch.object(requests, "post", return_value=mock_response):
        result = gemini_service.generate_response("system prompt", "user prompt")

    assert result is None


def test_generate_response_malformed_json_returns_none(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-123")

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.side_effect = ValueError("not JSON")

    with patch.object(requests, "post", return_value=mock_response):
        result = gemini_service.generate_response("system prompt", "user prompt")

    assert result is None


def test_generate_response_never_raises(monkeypatch):
    """Guardrail contract: gemini_service must never raise out to the caller."""
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key-123")

    with patch.object(requests, "post", side_effect=Exception("totally unexpected failure")):
        try:
            gemini_service.generate_response("system prompt", "user prompt")
        except Exception as exc:  # noqa: BLE001
            pytest.fail(f"generate_response raised instead of returning None: {exc}")
