"""
Tests for app/services/scraper_service.py — orchestration of scrape -> clean
-> upsert -> log, using fake in-memory scrapers (never real sites) against
the mocked Mongo collections from conftest.py.
"""
import pytest

from app.models.scraper_log import ScraperRunStatus
from app.scrapers.base_scraper import BaseScraper
from app.scrapers.schema import RawScrapedScheme
from app.services.scraper_service import run_all_scrapers, run_scraper


class _GoodScraper(BaseScraper):
    source_name = "Good Test Source"

    def scrape(self):
        return [
            RawScrapedScheme(
                name="Valid Scholarship",
                official_link="https://example.gov.in/scheme/1",
                source_portal="Good Test Source",
                description="A valid scholarship for undergraduate students.",
                income_limit_text="2.5 Lakh",
                category_text="OBC",
                deadline_text="2027-01-01",
            )
        ]


class _EmptyScraper(BaseScraper):
    source_name = "Empty Test Source"

    def scrape(self):
        return []


class _CrashingScraper(BaseScraper):
    source_name = "Crashing Test Source"

    def scrape(self):
        raise RuntimeError("Simulated site structure change broke the parser")


class _PartialFailureScraper(BaseScraper):
    """One good item + a self-reported error (e.g. one page failed to fetch)."""
    source_name = "Partial Failure Source"

    def scrape(self):
        self.errors.append("Failed to fetch page 2 of listings: timeout")
        return [
            RawScrapedScheme(
                name="Partially Scraped Scholarship",
                official_link="https://example.gov.in/scheme/2",
                source_portal="Partial Failure Source",
                description="Scraped successfully despite one page failing.",
            )
        ]


def _fake_link_alive(url: str) -> bool:
    return True  # tests don't hit real network


@pytest.mark.asyncio
async def test_run_scraper_success_inserts_scheme_and_logs_success(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]

    _GoodScraper.is_link_alive = lambda self, url, timeout=10: True

    log_doc = await run_scraper(_GoodScraper, schemes, logs, check_links=True)

    assert log_doc["status"] == ScraperRunStatus.success
    assert log_doc["schemes_new"] == 1
    assert log_doc["schemes_updated"] == 0
    assert log_doc["errors"] == []

    stored = await schemes.find_one({"title": "Valid Scholarship"})
    assert stored is not None
    assert stored["eligibility_rules"]["max_income"] == 250000.0


@pytest.mark.asyncio
async def test_run_scraper_rerun_updates_instead_of_duplicating(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    _GoodScraper.is_link_alive = lambda self, url, timeout=10: True

    await run_scraper(_GoodScraper, schemes, logs, check_links=True)
    second_log = await run_scraper(_GoodScraper, schemes, logs, check_links=True)

    assert second_log["schemes_new"] == 0
    assert second_log["schemes_updated"] == 1

    count = await schemes.count_documents({"title": "Valid Scholarship"})
    assert count == 1  # no duplicate created on re-run


@pytest.mark.asyncio
async def test_run_scraper_empty_source_logs_success_with_zero_counts(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]

    log_doc = await run_scraper(_EmptyScraper, schemes, logs, check_links=True)

    assert log_doc["schemes_found"] == 0
    assert log_doc["schemes_new"] == 0
    assert log_doc["status"] == ScraperRunStatus.success


@pytest.mark.asyncio
async def test_run_scraper_crash_is_caught_and_logged_as_failure(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]

    log_doc = await run_scraper(_CrashingScraper, schemes, logs, check_links=True)

    assert log_doc["status"] == ScraperRunStatus.failure
    assert log_doc["schemes_new"] == 0
    assert any("Unhandled exception" in e for e in log_doc["errors"])


@pytest.mark.asyncio
async def test_run_scraper_partial_failure_still_saves_good_items(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    _PartialFailureScraper.is_link_alive = lambda self, url, timeout=10: True

    log_doc = await run_scraper(_PartialFailureScraper, schemes, logs, check_links=True)

    assert log_doc["status"] == ScraperRunStatus.partial_success
    assert log_doc["schemes_new"] == 1
    assert any("timeout" in e for e in log_doc["errors"])

    stored = await schemes.find_one({"title": "Partially Scraped Scholarship"})
    assert stored is not None


@pytest.mark.asyncio
async def test_run_all_scrapers_isolates_one_source_crash_from_others(mock_mongo, monkeypatch):
    import app.services.scraper_service as scraper_service_module

    _GoodScraper.is_link_alive = lambda self, url, timeout=10: True
    monkeypatch.setattr(scraper_service_module, "ACTIVE_SCRAPERS", [_CrashingScraper, _GoodScraper])

    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]

    results = await run_all_scrapers(schemes, logs, check_links=True)

    assert len(results) == 2
    statuses = {r["source"]: r["status"] for r in results}
    assert statuses["Crashing Test Source"] == ScraperRunStatus.failure
    assert statuses["Good Test Source"] == ScraperRunStatus.success

    stored = await schemes.find_one({"title": "Valid Scholarship"})
    assert stored is not None  # good source's data still made it in despite the other crashing


@pytest.mark.asyncio
async def test_run_all_scrapers_empty_registry_returns_empty_list(mock_mongo, monkeypatch):
    import app.services.scraper_service as scraper_service_module

    monkeypatch.setattr(scraper_service_module, "ACTIVE_SCRAPERS", [])
    results = await run_all_scrapers(mock_mongo["government_schemes"], mock_mongo["scraper_logs"])
    assert results == []


@pytest.mark.asyncio
async def test_run_scraper_drops_broken_link_and_reflects_in_dropped_count(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    _GoodScraper.is_link_alive = lambda self, url, timeout=10: False  # simulate dead link

    log_doc = await run_scraper(_GoodScraper, schemes, logs, check_links=True)

    assert log_doc["schemes_new"] == 0
    assert log_doc["schemes_dropped"] == 1
    stored = await schemes.find_one({"title": "Valid Scholarship"})
    assert stored is None
