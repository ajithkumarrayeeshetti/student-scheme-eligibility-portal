"""
Notification Center endpoints for students.
"""
from typing import List

from bson import ObjectId
from fastapi import APIRouter, Depends, Query

from app.core.deps import get_current_student
from app.core.exceptions import NotFoundException
from app.database import notifications_collection
from app.models.notification import NotificationCountResponse, NotificationResponse
from app.services import notification_service

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("", response_model=List[NotificationResponse])
async def list_my_notifications(
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    current_student: dict = Depends(get_current_student),
):
    docs = await notification_service.list_notifications(
        notifications_collection(), str(current_student["_id"]), unread_only=unread_only, limit=limit
    )
    return [NotificationResponse.from_mongo(doc) for doc in docs]


@router.get("/count", response_model=NotificationCountResponse)
async def get_notification_counts(current_student: dict = Depends(get_current_student)):
    counts = await notification_service.count_notifications(notifications_collection(), str(current_student["_id"]))
    return NotificationCountResponse(**counts)


@router.post("/{notification_id}/read")
async def mark_notification_read(notification_id: str, current_student: dict = Depends(get_current_student)):
    if not ObjectId.is_valid(notification_id):
        raise NotFoundException("Notification not found")
    success = await notification_service.mark_as_read(
        notifications_collection(), str(current_student["_id"]), ObjectId(notification_id)
    )
    if not success:
        raise NotFoundException("Notification not found")
    return {"success": True}


@router.post("/read-all")
async def mark_all_notifications_read(current_student: dict = Depends(get_current_student)):
    count = await notification_service.mark_all_as_read(notifications_collection(), str(current_student["_id"]))
    return {"success": True, "marked_read": count}
