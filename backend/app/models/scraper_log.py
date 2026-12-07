"""
Pydantic schemas for the ScraperLogs collection — one document per scraper
run per source, recording outcome, counts, and any errors for observability
in the admin panel.
"""
from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel


class ScraperRunStatus(str, Enum):
    success = "success"          # completed with zero errors
    partial_success = "partial"  # completed but some items/sources failed
    failure = "failure"          # the run could not complete at all


class ScraperLogEntry(BaseModel):
    source: str
    status: ScraperRunStatus
    schemes_found: int = 0        # raw items extracted before cleaning
    schemes_new: int = 0          # net-new schemes inserted
    schemes_updated: int = 0      # existing schemes refreshed
    schemes_dropped: int = 0      # dropped by the cleaning pipeline (expired/incomplete/broken link/duplicate)
    errors: List[str] = []
    started_at: datetime
    finished_at: datetime
    duration_seconds: float


class ScraperLogResponse(ScraperLogEntry):
    id: str

    @staticmethod
    def from_mongo(doc: dict) -> "ScraperLogResponse":
        return ScraperLogResponse(id=str(doc["_id"]), **{k: v for k, v in doc.items() if k != "_id"})
