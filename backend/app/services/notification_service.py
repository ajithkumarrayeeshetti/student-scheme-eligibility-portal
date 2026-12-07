"""
Persistence and dedupe logic for the Notifications collection.

Dedup key: a deadline reminder for the same (student, scheme, days_before)
combination should only ever be created once, even if the reminder job
re-runs on the same day (e.g. after a restart) — see the dedupe_key
parameter used by the scheduler service.
"""
from datetime import datetime, timezone
from typing import List, Optional

from motor.motor_asyncio import AsyncIOMotorCollection

from app.models.notification import NotificationType


async def create_notification(
    notifications: AsyncIOMotorCollection,
    student_id: str,
    notif_type: NotificationType,
    message: str,
    scheme_id: Optional[str] = None,
    dedupe_key: Optional[str] = None,
) -> Optional[dict]:
    """Returns the created doc, or None if a notification with this dedupe_key already exists."""
    if dedupe_key:
        existing = await notifications.find_one({"dedupe_key": dedupe_key})
        if existing:
            return None

    doc = {
        "student_id": student_id,
        "type": notif_type.value if isinstance(notif_type, NotificationType) else notif_type,
        "scheme_id": scheme_id,
        "message": message,
        "is_read": False,
        "dedupe_key": dedupe_key,
        "created_at": datetime.now(timezone.utc),
    }
    result = await notifications.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def list_notifications(
    notifications: AsyncIOMotorCollection, student_id: str, unread_only: bool = False, limit: int = 50
) -> List[dict]:
    query = {"student_id": student_id}
    if unread_only:
        query["is_read"] = False
    cursor = notifications.find(query).sort("created_at", -1).limit(limit)
    return [doc async for doc in cursor]


async def count_notifications(notifications: AsyncIOMotorCollection, student_id: str) -> dict:
    total = await notifications.count_documents({"student_id": student_id})
    unread = await notifications.count_documents({"student_id": student_id, "is_read": False})
    return {"total": total, "unread": unread}


async def mark_as_read(notifications: AsyncIOMotorCollection, student_id: str, notification_id) -> bool:
    result = await notifications.update_one(
        {"_id": notification_id, "student_id": student_id}, {"$set": {"is_read": True}}
    )
    return result.matched_count > 0


async def mark_all_as_read(notifications: AsyncIOMotorCollection, student_id: str) -> int:
    result = await notifications.update_many(
        {"student_id": student_id, "is_read": False}, {"$set": {"is_read": True}}
    )
    return result.modified_count
