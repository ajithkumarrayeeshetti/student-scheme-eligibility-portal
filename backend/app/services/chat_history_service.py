"""
Persistence for ChatHistory: one running-conversation document per student,
with messages appended over time.
"""
from datetime import datetime, timezone
from typing import List

from motor.motor_asyncio import AsyncIOMotorCollection

from app.models.chat import ChatMessage, ChatMessageRole


async def append_exchange(
    chat_history: AsyncIOMotorCollection, student_id: str, user_text: str, assistant_text: str
) -> None:
    """Appends a user message + assistant reply pair to the student's conversation doc."""
    now = datetime.now(timezone.utc)
    user_message = {"role": ChatMessageRole.user.value, "text": user_text, "ts": now}
    assistant_message = {"role": ChatMessageRole.assistant.value, "text": assistant_text, "ts": now}

    await chat_history.update_one(
        {"student_id": student_id},
        {
            "$push": {"messages": {"$each": [user_message, assistant_message]}},
            "$setOnInsert": {"student_id": student_id, "created_at": now},
        },
        upsert=True,
    )


async def get_history(chat_history: AsyncIOMotorCollection, student_id: str) -> List[dict]:
    doc = await chat_history.find_one({"student_id": student_id})
    if not doc:
        return []
    return doc.get("messages", [])


async def clear_history(chat_history: AsyncIOMotorCollection, student_id: str) -> None:
    await chat_history.delete_one({"student_id": student_id})
