"""
Pydantic schemas for the Notifications collection.
"""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel


class NotificationType(str, Enum):
    new_scheme = "new_scheme"
    scheme_update = "scheme_update"
    deadline_reminder = "deadline_reminder"


class NotificationCreate(BaseModel):
    student_id: str
    type: NotificationType
    scheme_id: Optional[str] = None
    message: str


class NotificationResponse(BaseModel):
    id: str
    student_id: str
    type: NotificationType
    scheme_id: Optional[str] = None
    message: str
    is_read: bool
    created_at: datetime

    @staticmethod
    def from_mongo(doc: dict) -> "NotificationResponse":
        return NotificationResponse(
            id=str(doc["_id"]),
            student_id=doc["student_id"],
            type=doc["type"],
            scheme_id=doc.get("scheme_id"),
            message=doc["message"],
            is_read=doc.get("is_read", False),
            created_at=doc["created_at"],
        )


class NotificationCountResponse(BaseModel):
    total: int
    unread: int
