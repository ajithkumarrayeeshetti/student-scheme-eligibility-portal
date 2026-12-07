"""
Scraper orchestration service.

Runs one or more registered scrapers (see app/scrapers/registry.py), passes
their raw output through the cleaning pipeline, upserts the resulting
schemes into GovernmentSchemes (matched by a normalized source+title dedupe
key so re-runs update existing records instead of duplicating them), and
writes a ScraperLogs entry per source — success, partial, or failure are all
logged so a broken scraper is visible in the admin panel rather than failing
silently.

A single source's exception is caught and logged; it never aborts the rest
of the batch (see run_all_scrapers).
"""
import logging
from datetime import datetime, timezone
from typing import List, Type

from motor.motor_asyncio import AsyncIOMotorCollection

from app.models.scraper_log import ScraperRunStatus
from app.scrapers.base_scraper import BaseScraper
from app.scrapers.registry import ACTIVE_SCRAPERS
from app.services.data_cleaning_service import CleanedScheme, CleaningStats, clean_scraped_items
from app.services.scraper_log_service import write_log

logger = logging.getLogger(__name__)


async def _upsert_cleaned_schemes(schemes: AsyncIOMotorCollection, cleaned_items: List[CleanedScheme]) -> tuple:
    """Returns (new_count, updated_count)."""
    new_count = 0
    updated_count = 0
    now = datetime.now(timezone.utc)

    for item in cleaned_items:
        existing = await schemes.find_one({"dedupe_key": item.dedupe_key})
        doc = {
            "title": item.title,
            "description": item.description,
            "scheme_type": item.scheme_type,
            "source_portal": item.source_portal,
            "source_url": item.source_url,
            "application_link": item.application_link,
            "benefits": item.benefits,
            "benefit_amount": item.benefit_amount,
            "documents_required": item.documents_required,
            "deadline": item.deadline,
            "eligibility_rules": item.eligibility_rules,
            "dedupe_key": item.dedupe_key,
            "updated_at": now,
        }
        if existing:
            # Content is refreshed on every re-scrape, but an admin's prior
            # activation/verification decision for this scheme is preserved
            # rather than silently reset — re-scraping shouldn't un-publish
            # (or re-publish) something a human already reviewed.
            await schemes.update_one({"_id": existing["_id"]}, {"$set": doc})
            updated_count += 1
        else:
            # New scraped schemes are NOT auto-published: they land in the
            # admin verification queue (verified=False, is_active=False)
            # until a human confirms the auto-extracted eligibility rules
            # are accurate — scraped/normalized data can misparse edge
            # cases (see data_cleaning_service.py), so it shouldn't reach
            # students unreviewed.
            doc["is_active"] = False
            doc["verified"] = False
            doc["view_count"] = 0
            doc["created_at"] = now
            doc["created_by"] = "scraper"
            await schemes.insert_one(doc)
            new_count += 1

    return new_count, updated_count


async def run_scraper(
    scraper_cls: Type[BaseScraper],
    schemes: AsyncIOMotorCollection,
    logs: AsyncIOMotorCollection,
    check_links: bool = True,
) -> dict:
    """Runs a single scraper end-to-end and writes its ScraperLogs entry."""
    started_at = datetime.now(timezone.utc)
    scraper = scraper_cls()
    raw_items = []
    run_errors: List[str] = []

    try:
        raw_items = scraper.scrape()
    except Exception as exc:  # noqa: BLE001 — a scraper's own bugs must not crash the whole run
        logger.exception("[%s] Unhandled exception during scrape()", scraper.source_name)
        run_errors.append(f"Unhandled exception during scrape(): {exc}")
    finally:
        scraper.close()

    run_errors.extend(scraper.errors)

    cleaned_items: List[CleanedScheme] = []
    stats = CleaningStats(total_input=len(raw_items))

    if raw_items:
        try:
            cleaned_items, stats = clean_scraped_items(
                raw_items,
                check_links=check_links,
                link_checker=scraper.is_link_alive if check_links else None,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("[%s] Unhandled exception during cleaning pipeline", scraper.source_name)
            run_errors.append(f"Unhandled exception during cleaning: {exc}")

    new_count, updated_count = 0, 0
    if cleaned_items:
        try:
            new_count, updated_count = await _upsert_cleaned_schemes(schemes, cleaned_items)
        except Exception as exc:  # noqa: BLE001
            logger.exception("[%s] Unhandled exception during DB upsert", scraper.source_name)
            run_errors.append(f"Unhandled exception during DB upsert: {exc}")

    finished_at = datetime.now(timezone.utc)

    if run_errors and (new_count + updated_count) == 0:
        run_status = ScraperRunStatus.failure
    elif run_errors:
        run_status = ScraperRunStatus.partial_success
    else:
        run_status = ScraperRunStatus.success

    log_doc = await write_log(
        logs,
        source=scraper.source_name,
        status=run_status,
        schemes_found=stats.total_input,
        schemes_new=new_count,
        schemes_updated=updated_count,
        schemes_dropped=(
            stats.dropped_incomplete + stats.dropped_expired
            + stats.dropped_broken_link + stats.dropped_duplicate
        ),
        errors=run_errors,
        started_at=started_at,
        finished_at=finished_at,
    )
    return log_doc


async def run_all_scrapers(
    schemes: AsyncIOMotorCollection, logs: AsyncIOMotorCollection, check_links: bool = True
) -> List[dict]:
    """
    Runs every scraper in the registry. Each source's failure is isolated —
    one source raising or timing out does not prevent the others from
    running or being logged.
    """
    if not ACTIVE_SCRAPERS:
        logger.warning("run_all_scrapers called but ACTIVE_SCRAPERS is empty — nothing to do.")
        return []

    results = []
    for scraper_cls in ACTIVE_SCRAPERS:
        try:
            result = await run_scraper(scraper_cls, schemes, logs, check_links=check_links)
            results.append(result)
        except Exception as exc:  # noqa: BLE001 — belt-and-suspenders; run_scraper already catches internally
            logger.exception("Top-level failure running scraper %s", scraper_cls)
            started_at = datetime.now(timezone.utc)
            failure_log = await write_log(
                logs,
                source=getattr(scraper_cls, "source_name", scraper_cls.__name__),
                status=ScraperRunStatus.failure,
                schemes_found=0,
                schemes_new=0,
                schemes_updated=0,
                schemes_dropped=0,
                errors=[f"Top-level failure: {exc}"],
                started_at=started_at,
                finished_at=datetime.now(timezone.utc),
            )
            results.append(failure_log)
    return results
