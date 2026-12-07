"""
Chatbot endpoints: ask a question (RAG over schemes, grounded via Gemini or
deterministic fallback) and view/clear conversation history.
"""
from fastapi import APIRouter, Depends

from app.core.deps import get_current_student
from app.database import chat_history_collection, schemes_collection
from app.models.chat import ChatHistoryResponse, ChatRequest, ChatResponse
from app.models.scheme import SchemeResponse
from app.services import chat_history_service, chatbot_service

router = APIRouter(prefix="/api/chatbot", tags=["Chatbot"])


@router.post("/ask", response_model=ChatResponse)
async def ask_chatbot(payload: ChatRequest, current_student: dict = Depends(get_current_student)):
    result = await chatbot_service.ask(
        schemes_collection(), chat_history_collection(), current_student, payload
    )
    return ChatResponse(
        answer=result["answer"],
        question_type=result["question_type"],
        grounded=result["grounded"],
        used_gemini=result["used_gemini"],
        referenced_schemes=[SchemeResponse.from_mongo(doc) for doc in result["referenced_schemes"]],
    )


@router.get("/history", response_model=ChatHistoryResponse)
async def get_chat_history(current_student: dict = Depends(get_current_student)):
    messages = await chat_history_service.get_history(chat_history_collection(), str(current_student["_id"]))
    return ChatHistoryResponse(student_id=str(current_student["_id"]), messages=messages)


@router.delete("/history")
async def clear_chat_history(current_student: dict = Depends(get_current_student)):
    await chat_history_service.clear_history(chat_history_collection(), str(current_student["_id"]))
    return {"success": True, "message": "Conversation history cleared"}
