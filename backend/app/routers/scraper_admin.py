"""
Admin-only endpoints for the scraper subsystem: manually trigger a run
(useful for demos and for testing a newly added source before waiting for
the weekly schedule) and view ScraperLogs for observability.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from app.core.deps import get_current_admin
from app.database import notifications_collection, schemes_collection, scraper_logs_collection, students_collection
from app.models.scraper_log import ScraperLogResponse
from app.services import scraper_log_service
from app.services.reminder_service import send_deadline_reminders
from app.services.scraper_service import run_all_scrapers

router = APIRouter(prefix="/api/admin/scraper", tags=["Admin - Scraper"])


@router.post("/run", response_model=List[ScraperLogResponse])
async def trigger_scraper_run(admin: dict = Depends(get_current_admin)):
    """
    Manually runs every registered scraper immediately (rather than waiting
    for the weekly APScheduler job) and returns the resulting log entries.
    """
    results = await run_all_scrapers(schemes_collection(), scraper_logs_collection(), check_links=True)
    return [ScraperLogResponse.from_mongo(doc) for doc in results]


@router.post("/send-reminders")
async def trigger_deadline_reminders(admin: dict = Depends(get_current_admin)):
    """Manually runs the 7/3/1-day deadline reminder job immediately."""
    result = await send_deadline_reminders(students_collection(), schemes_collection(), notifications_collection())
    return {"success": True, **result}


@router.get("/logs", response_model=List[ScraperLogResponse])
async def get_scraper_logs(
    source: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    admin: dict = Depends(get_current_admin),
):
    logs = await scraper_log_service.list_logs(scraper_logs_collection(), source=source, limit=limit)
    return [ScraperLogResponse.from_mongo(doc) for doc in logs]
