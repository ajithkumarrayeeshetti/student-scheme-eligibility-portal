"""
Pydantic schemas for the ChatHistory collection and the chatbot API.

One ChatHistory document per student holds the running conversation
(messages appended over time) — matches the architecture's ChatHistory
collection: `_id, student_id, messages: [{role, text, ts}], created_at`.
"""
from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.scheme import SchemeResponse


class QuestionType(str, Enum):
    eligibility = "eligibility"
    documents = "documents"
    explain = "explain"
    deadline = "deadline"
    benefit_amount = "benefit_amount"
    general = "general"


class ChatMessageRole(str, Enum):
    user = "user"
    assistant = "assistant"


class ChatMessage(BaseModel):
    role: ChatMessageRole
    text: str
    ts: datetime


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=1000)
    scheme_id: Optional[str] = Field(
        None, description="If the student is asking about a specific scheme (e.g. from its detail page)"
    )
    top_k: int = Field(3, ge=1, le=10, description="How many retrieved schemes to consider as context")


class ChatResponse(BaseModel):
    answer: str
    question_type: QuestionType
    grounded: bool  # False only for the explicit "no matching scheme found" guardrail response
    used_gemini: bool  # False if the deterministic fallback template answered instead
    referenced_schemes: List[SchemeResponse] = Field(default_factory=list)


class ChatHistoryResponse(BaseModel):
    student_id: str
    messages: List[ChatMessage]
