"""
Tests for app/scrapers/base_scraper.py — specifically the network error
handling contract (retries, backoff, never raising out of fetch_static, and
link liveness checks). These tests mock `requests` so no real network calls
are made and no real site's structure is assumed.
"""
from unittest.mock import MagicMock, patch

import pytest
import requests

from app.scrapers.base_scraper import BaseScraper
from app.scrapers.schema import RawScrapedScheme


class _DummyScraper(BaseScraper):
    """Minimal concrete scraper used only to exercise BaseScraper's shared behavior."""
    source_name = "Dummy Test Source"
    base_url = "https://example.com"
    retry_backoff_seconds = 0.01  # keep tests fast
    request_delay_seconds = 0.0

    def scrape(self):
        return []


@pytest.fixture
def scraper():
    s = _DummyScraper()
    yield s
    s.close()


def test_fetch_static_success_returns_soup(scraper):
    mock_response = MagicMock()
    mock_response.text = "<html><body><h1>Test Scheme</h1></body></html>"
    mock_response.raise_for_status = MagicMock()

    with patch.object(requests.Session, "get", return_value=mock_response):
        soup = scraper.fetch_static("https://example.com/schemes")

    assert soup is not None
    assert soup.find("h1").text == "Test Scheme"
    assert scraper.errors == []


def test_fetch_static_retries_then_succeeds(scraper):
    mock_response = MagicMock()
    mock_response.text = "<html></html>"
    mock_response.raise_for_status = MagicMock()

    call_count = {"n": 0}

    def flaky_get(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] < 3:
            raise requests.exceptions.ConnectionError("simulated network blip")
        return mock_response

    with patch.object(requests.Session, "get", side_effect=flaky_get):
        soup = scraper.fetch_static("https://example.com/schemes")

    assert soup is not None
    assert call_count["n"] == 3
    assert scraper.errors == []  # eventual success shouldn't leave error traces


def test_fetch_static_all_retries_exhausted_returns_none_and_logs_error(scraper):
    with patch.object(requests.Session, "get", side_effect=requests.exceptions.Timeout("timed out")):
        soup = scraper.fetch_static("https://example.com/down")

    assert soup is None
    assert len(scraper.errors) == 1
    assert "down" in scraper.errors[0]


def test_fetch_static_http_error_status_treated_as_failure(scraper):
    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("404 Client Error")

    with patch.object(requests.Session, "get", return_value=mock_response):
        soup = scraper.fetch_static("https://example.com/missing-page")

    assert soup is None
    assert len(scraper.errors) == 1


def test_scraper_error_does_not_raise_out_of_fetch_static(scraper):
    """A site going fully offline must never raise — BaseScraper contract requires graceful degradation."""
    with patch.object(requests.Session, "get", side_effect=requests.exceptions.ConnectionError("DNS failure")):
        try:
            result = scraper.fetch_static("https://nonexistent-site-xyz.invalid")
        except Exception as exc:  # noqa: BLE001
            pytest.fail(f"fetch_static raised instead of returning None: {exc}")
        assert result is None


# ---- Link liveness checks --------------------------------------------------------------

def test_is_link_alive_true_for_200(scraper):
    mock_response = MagicMock()
    mock_response.status_code = 200

    with patch.object(requests.Session, "head", return_value=mock_response):
        assert scraper.is_link_alive("https://example.com/apply") is True


def test_is_link_alive_false_for_404(scraper):
    mock_head_response = MagicMock()
    mock_head_response.status_code = 404
    mock_get_response = MagicMock()
    mock_get_response.status_code = 404

    with patch.object(requests.Session, "head", return_value=mock_head_response), \
         patch.object(requests.Session, "get", return_value=mock_get_response):
        assert scraper.is_link_alive("https://example.com/gone") is False


def test_is_link_alive_falls_back_to_get_when_head_unsupported(scraper):
    mock_head_response = MagicMock()
    mock_head_response.status_code = 405  # Method Not Allowed, common on gov sites
    mock_get_response = MagicMock()
    mock_get_response.status_code = 200

    with patch.object(requests.Session, "head", return_value=mock_head_response), \
         patch.object(requests.Session, "get", return_value=mock_get_response):
        assert scraper.is_link_alive("https://example.com/apply") is True


def test_is_link_alive_false_on_connection_error(scraper):
    with patch.object(requests.Session, "head", side_effect=requests.exceptions.ConnectionError()):
        assert scraper.is_link_alive("https://unreachable.invalid") is False


# ---- Abstract contract ------------------------------------------------------------------

def test_base_scraper_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        BaseScraper()


def test_concrete_scraper_returns_raw_scheme_list():
    class ConcreteScraper(BaseScraper):
        source_name = "Concrete"

        def scrape(self):
            return [
                RawScrapedScheme(name="Scheme A", official_link="https://x.com/a", source_portal="Concrete")
            ]

    scraper_instance = ConcreteScraper()
    results = scraper_instance.scrape()
    assert len(results) == 1
    assert results[0].name == "Scheme A"
