"""
Tests for app/services/chatbot_service.py.
"""
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app.models.chat import ChatRequest, QuestionType
from app.services import chatbot_service
from app.services.semantic_search_service import get_manager


@pytest.fixture(autouse=True)
def reset_manager(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "FAISS_INDEX_DIR", str(tmp_path / "faiss_data"))
    get_manager().reset()
    yield
    get_manager().reset()


def _scheme_doc(**overrides):
    from bson import ObjectId
    doc = {
        "_id": ObjectId(),
        "title": "Disability Support Scholarship",
        "description": "Financial assistance for students with physical disabilities pursuing higher education.",
        "scheme_type": "Scholarship",
        "source_portal": "Test Portal",
        "source_url": "https://example.gov.in/scheme/1",
        "application_link": "https://example.gov.in/apply/1",
        "benefits": "Covers full tuition fees",
        "benefit_amount": 40000,
        "documents_required": ["Disability certificate", "Income certificate", "Aadhaar card"],
        "deadline": datetime(2027, 3, 31, tzinfo=timezone.utc),
        "eligibility_rules": {
            "min_age": 17, "max_age": 25, "categories": [], "max_income": 250000,
            "states": [], "genders": [], "education_levels": [], "courses": [],
            "min_cgpa": None, "disability_required": True, "minority_required": False,
        },
        "is_active": True,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    doc.update(overrides)
    return doc


async def _insert_scheme(mock_mongo, **overrides):
    schemes = mock_mongo["government_schemes"]
    doc = _scheme_doc(**overrides)
    result = await schemes.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def _student_doc(**profile_overrides):
    profile = {
        "age": 21, "gender": "female", "state": "Gujarat", "category": "General",
        "income": 200000, "course": "B.Tech", "year": "3rd Year", "cgpa": 8.0,
        "disability_status": True, "minority_status": False,
    }
    profile.update(profile_overrides)
    from bson import ObjectId
    return {"_id": ObjectId(), "profile_completed": True, "profile": profile}


@pytest.mark.parametrize("message,expected", [
    ("Am I eligible for this scholarship?", QuestionType.eligibility),
    ("Do I qualify for this scheme?", QuestionType.eligibility),
    ("What documents are required?", QuestionType.documents),
    ("What papers do I need to submit?", QuestionType.documents),
    ("Explain this scheme to me", QuestionType.explain),
    ("What is this scholarship about?", QuestionType.explain),
    ("What's the deadline?", QuestionType.deadline),
    ("When is the last date to apply?", QuestionType.deadline),
    ("How much will I receive?", QuestionType.benefit_amount),
    ("What is the benefit amount?", QuestionType.benefit_amount),
    ("Tell me something random", QuestionType.general),
])
def test_classify_question_type(message, expected):
    assert chatbot_service.classify_question_type(message) == expected


def test_build_scheme_context_includes_all_key_fields():
    doc = _scheme_doc()
    context = chatbot_service.build_scheme_context(doc)
    assert "Disability Support Scholarship" in context
    assert "Rs. 40,000" in context
    assert "Disability certificate" in context
    assert "31 March 2027" in context
    assert "https://example.gov.in/apply/1" in context


def test_build_scheme_context_missing_deadline_says_not_specified():
    doc = _scheme_doc(deadline=None)
    context = chatbot_service.build_scheme_context(doc)
    assert "Not specified in our records" in context


def test_build_scheme_context_missing_documents_says_not_specified():
    doc = _scheme_doc(documents_required=[])
    context = chatbot_service.build_scheme_context(doc)
    assert "Documents required: Not specified in our records" in context


def test_build_scheme_context_includes_eligibility_verdict_when_provided():
    from app.services import eligibility_service
    doc = _scheme_doc()
    student = _student_doc()
    profile = eligibility_service.profile_from_student_doc(student)
    result = eligibility_service.evaluate_eligibility(profile, doc)

    context = chatbot_service.build_scheme_context(doc, result)
    assert "ELIGIBILITY VERDICT" in context
    assert result.status.value in context


def test_fallback_documents_answer_lists_documents():
    doc = _scheme_doc()
    answer = chatbot_service._deterministic_fallback_answer(QuestionType.documents, doc, None, [])
    assert "Disability certificate" in answer
    assert "Income certificate" in answer


def test_fallback_documents_answer_when_missing_points_to_official_link():
    doc = _scheme_doc(documents_required=[])
    answer = chatbot_service._deterministic_fallback_answer(QuestionType.documents, doc, None, [])
    assert "aren't listed" in answer
    assert "https://example.gov.in/apply/1" in answer


def test_fallback_deadline_answer_formats_date():
    doc = _scheme_doc()
    answer = chatbot_service._deterministic_fallback_answer(QuestionType.deadline, doc, None, [])
    assert "31 March 2027" in answer


def test_fallback_deadline_answer_when_missing():
    doc = _scheme_doc(deadline=None)
    answer = chatbot_service._deterministic_fallback_answer(QuestionType.deadline, doc, None, [])
    assert "No deadline is listed" in answer


def test_fallback_benefit_answer_includes_amount():
    doc = _scheme_doc()
    answer = chatbot_service._deterministic_fallback_answer(QuestionType.benefit_amount, doc, None, [])
    assert "Rs. 40,000" in answer


def test_fallback_eligibility_answer_uses_engine_verdict():
    from app.services import eligibility_service
    doc = _scheme_doc()
    student = _student_doc()
    profile = eligibility_service.profile_from_student_doc(student)
    result = eligibility_service.evaluate_eligibility(profile, doc)

    answer = chatbot_service._deterministic_fallback_answer(QuestionType.eligibility, doc, result, [])
    assert result.status.value in answer
    assert str(result.score) in answer


def test_fallback_eligibility_answer_without_profile_asks_to_complete_it():
    doc = _scheme_doc()
    answer = chatbot_service._deterministic_fallback_answer(QuestionType.eligibility, doc, None, [])
    assert "complete your student profile" in answer


def test_fallback_explain_answer_includes_description():
    doc = _scheme_doc()
    answer = chatbot_service._deterministic_fallback_answer(QuestionType.explain, doc, None, [])
    assert "physical disabilities" in answer


@pytest.mark.asyncio
async def test_ask_returns_no_match_guardrail_for_irrelevant_query(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    await _insert_scheme(mock_mongo)
    student = _student_doc()

    payload = ChatRequest(message="what's the weather like today in Antarctica")
    result = await chatbot_service.ask(schemes, chat_history, student, payload)

    assert result["grounded"] is False
    assert result["used_gemini"] is False
    assert result["referenced_schemes"] == []
    assert "couldn't find" in result["answer"].lower()


@pytest.mark.asyncio
async def test_ask_guardrail_response_is_still_persisted_to_history(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    await _insert_scheme(mock_mongo)
    student = _student_doc()

    payload = ChatRequest(message="completely unrelated nonsense query xyz")
    await chatbot_service.ask(schemes, chat_history, student, payload)

    history_doc = await chat_history.find_one({"student_id": str(student["_id"])})
    assert history_doc is not None
    assert len(history_doc["messages"]) == 2


@pytest.mark.asyncio
async def test_ask_with_explicit_scheme_id_bypasses_relevance_threshold(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    doc = await _insert_scheme(mock_mongo)
    student = _student_doc()

    payload = ChatRequest(message="tell me more", scheme_id=str(doc["_id"]))
    result = await chatbot_service.ask(schemes, chat_history, student, payload)

    assert result["grounded"] is True
    assert len(result["referenced_schemes"]) == 1
    assert result["referenced_schemes"][0]["title"] == "Disability Support Scholarship"


@pytest.mark.asyncio
async def test_ask_with_invalid_scheme_id_raises_not_found(mock_mongo):
    from app.core.exceptions import NotFoundException
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    student = _student_doc()

    payload = ChatRequest(message="tell me more", scheme_id="000000000000000000000000")
    with pytest.raises(NotFoundException):
        await chatbot_service.ask(schemes, chat_history, student, payload)


@pytest.mark.asyncio
async def test_ask_eligibility_question_uses_deterministic_verdict(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    await _insert_scheme(mock_mongo)
    student = _student_doc(disability_status=True)

    payload = ChatRequest(message="Am I eligible for this disability scholarship?")

    with patch("app.services.gemini_service.generate_response", return_value=None):
        result = await chatbot_service.ask(schemes, chat_history, student, payload)

    assert result["used_gemini"] is False
    assert "Eligible" in result["answer"]


@pytest.mark.asyncio
async def test_ask_eligibility_question_reflects_ineligibility(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    await _insert_scheme(mock_mongo)
    student = _student_doc(disability_status=False)

    payload = ChatRequest(message="Am I eligible for this disability scholarship?")

    with patch("app.services.gemini_service.generate_response", return_value=None):
        result = await chatbot_service.ask(schemes, chat_history, student, payload)

    assert "Not Eligible" in result["answer"]


@pytest.mark.asyncio
async def test_ask_uses_gemini_answer_when_available(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    await _insert_scheme(mock_mongo)
    student = _student_doc()

    payload = ChatRequest(message="Explain the physical disabilities scholarship to me")

    with patch("app.services.gemini_service.generate_response", return_value="This is a Gemini-generated explanation."):
        result = await chatbot_service.ask(schemes, chat_history, student, payload)

    assert result["used_gemini"] is True
    assert result["answer"] == "This is a Gemini-generated explanation."


@pytest.mark.asyncio
async def test_ask_falls_back_when_gemini_returns_none(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    await _insert_scheme(mock_mongo)
    student = _student_doc()

    payload = ChatRequest(message="Explain the physical disabilities scholarship to me")

    with patch("app.services.gemini_service.generate_response", return_value=None):
        result = await chatbot_service.ask(schemes, chat_history, student, payload)

    assert result["used_gemini"] is False
    assert "physical disabilities" in result["answer"]


@pytest.mark.asyncio
async def test_ask_persists_exchange_with_gemini_answer(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    chat_history = mock_mongo["chat_history"]
    await _insert_scheme(mock_mongo)
    student = _student_doc()

    payload = ChatRequest(message="What documents are required for the disability scholarship?")
    with patch("app.services.gemini_service.generate_response", return_value="You need a disability certificate."):
        await chatbot_service.ask(schemes, chat_history, student, payload)

    history_doc = await chat_history.find_one({"student_id": str(student["_id"])})
    assert history_doc["messages"][0]["role"] == "user"
    assert history_doc["messages"][0]["text"] == "What documents are required for the disability scholarship?"
    assert history_doc["messages"][1]["role"] == "assistant"
    assert history_doc["messages"][1]["text"] == "You need a disability certificate."
