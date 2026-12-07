"""
Persistence helpers for the ScraperLogs collection.
"""
from datetime import datetime
from typing import List, Optional

from motor.motor_asyncio import AsyncIOMotorCollection

from app.models.scraper_log import ScraperLogEntry, ScraperRunStatus


async def write_log(
    logs: AsyncIOMotorCollection,
    source: str,
    status: ScraperRunStatus,
    schemes_found: int,
    schemes_new: int,
    schemes_updated: int,
    schemes_dropped: int,
    errors: List[str],
    started_at: datetime,
    finished_at: datetime,
) -> dict:
    entry = ScraperLogEntry(
        source=source,
        status=status,
        schemes_found=schemes_found,
        schemes_new=schemes_new,
        schemes_updated=schemes_updated,
        schemes_dropped=schemes_dropped,
        errors=errors,
        started_at=started_at,
        finished_at=finished_at,
        duration_seconds=(finished_at - started_at).total_seconds(),
    )
    doc = entry.model_dump(mode="python")
    result = await logs.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def list_logs(
    logs: AsyncIOMotorCollection, source: Optional[str] = None, limit: int = 50
) -> List[dict]:
    query = {"source": source} if source else {}
    cursor = logs.find(query).sort("started_at", -1).limit(limit)
    return [doc async for doc in cursor]
