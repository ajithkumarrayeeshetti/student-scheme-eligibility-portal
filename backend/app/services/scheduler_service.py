"""
APScheduler wiring for the weekly automated scraper run.

Uses AsyncIOScheduler so the job runs on the same event loop as FastAPI
(no separate process/thread pool needed for the DB calls). Started from
main.py's lifespan handler and shut down cleanly on app shutdown.
"""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.database import notifications_collection, schemes_collection, scraper_logs_collection, students_collection
from app.services.reminder_service import send_deadline_reminders
from app.services.scraper_service import run_all_scrapers
from app.services.semantic_search_service import reindex_all_schemes

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def scheduled_scraper_job():
    logger.info("Starting scheduled weekly scraper run...")
    try:
        results = await run_all_scrapers(schemes_collection(), scraper_logs_collection(), check_links=True)
        logger.info("Scheduled scraper run complete. %d source(s) processed.", len(results))
    except Exception:
        # The job itself must never crash the scheduler thread — any
        # failure here is already logged per-source inside run_all_scrapers,
        # this is a final safety net.
        logger.exception("Scheduled scraper run failed unexpectedly.")
        return

    try:
        reindex_result = await reindex_all_schemes(schemes_collection())
        logger.info("Post-scrape FAISS reindex complete: %s", reindex_result)
    except Exception:
        logger.exception("Post-scrape FAISS reindex failed — semantic search will keep serving the previous index.")


async def scheduled_reminder_job():
    logger.info("Starting scheduled deadline reminder job...")
    try:
        result = await send_deadline_reminders(students_collection(), schemes_collection(), notifications_collection())
        logger.info(
            "Deadline reminder job complete: %d notifications, %d emails, %d schemes checked, %d errors.",
            result["notifications_created"], result["emails_sent"], result["schemes_checked"], len(result["errors"]),
        )
    except Exception:
        logger.exception("Scheduled deadline reminder job failed unexpectedly.")


def start_scheduler():
    if scheduler.running:
        return
    # Every Sunday at 02:00 UTC — low-traffic window, ahead of the school week.
    scheduler.add_job(
        scheduled_scraper_job,
        trigger=CronTrigger(day_of_week="sun", hour=2, minute=0),
        id="weekly_scheme_scrape",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    # Daily at 08:00 UTC — checks for 7/3/1-day deadline reminders.
    scheduler.add_job(
        scheduled_reminder_job,
        trigger=CronTrigger(hour=8, minute=0),
        id="daily_deadline_reminders",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    scheduler.start()
    logger.info("Scheduler started: weekly scheme scrape (Sundays 02:00 UTC), daily deadline reminders (08:00 UTC).")


def shutdown_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler shut down.")
