"""
API-level tests for app/routers/chatbot.py.
"""
from unittest.mock import patch

import pytest

from app.services.semantic_search_service import get_manager


@pytest.fixture(autouse=True)
def reset_manager(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "FAISS_INDEX_DIR", str(tmp_path / "faiss_data"))
    get_manager().reset()
    yield
    get_manager().reset()


async def _login_student(client, verified_student):
    response = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": verified_student["password"]},
    )
    return response.json()["access_token"]


async def _login_admin(client, verified_admin):
    response = await client.post(
        "/api/auth/admin/login",
        json={"email": verified_admin["email"], "password": verified_admin["password"]},
    )
    return response.json()["access_token"]


def _sample_scheme_payload(**overrides):
    payload = {
        "title": "Disability Support Scholarship",
        "description": "Financial assistance for students with physical disabilities pursuing higher education.",
        "scheme_type": "Scholarship",
        "source_portal": "Test Portal",
        "source_url": "https://example.gov.in/scheme/1",
        "eligibility_rules": {
            "min_age": None, "max_age": None, "categories": [], "max_income": None,
            "states": [], "genders": [], "education_levels": [], "courses": [],
            "min_cgpa": None, "disability_required": True, "minority_required": False,
        },
        "benefits": "Covers full tuition fees",
        "benefit_amount": 40000,
        "documents_required": ["Disability certificate", "Income certificate"],
        "deadline": "2027-03-31T00:00:00Z",
        "application_link": "https://example.gov.in/apply/1",
        "is_active": True,
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_ask_requires_auth(client):
    response = await client.post("/api/chatbot/ask", json={"message": "Am I eligible?"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_ask_validates_min_message_length(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.post(
        "/api/chatbot/ask", json={"message": "a"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_ask_guardrail_for_no_matching_scheme(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )

    student_token = await _login_student(client, verified_student)
    response = await client.post(
        "/api/chatbot/ask",
        json={"message": "what is the capital of France"},
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["grounded"] is False
    assert body["referenced_schemes"] == []


@pytest.mark.asyncio
async def test_ask_documents_question_end_to_end(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )

    student_token = await _login_student(client, verified_student)
    with patch("app.services.gemini_service.generate_response", return_value=None):
        response = await client.post(
            "/api/chatbot/ask",
            json={"message": "What documents are required for the disability scholarship?"},
            headers={"Authorization": f"Bearer {student_token}"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["question_type"] == "documents"
    assert body["grounded"] is True
    assert "Disability certificate" in body["answer"]
    assert len(body["referenced_schemes"]) >= 1


@pytest.mark.asyncio
async def test_ask_eligibility_question_end_to_end(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )

    student_token = await _login_student(client, verified_student)
    student_headers = {"Authorization": f"Bearer {student_token}"}
    await client.put(
        "/api/students/me/profile",
        json={
            "age": 21, "gender": "female", "state": "Gujarat", "district": "Surat",
            "category": "OBC", "income": 200000, "college": "LJU", "university": "GTU",
            "course": "B.Tech Computer Engineering", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": True, "minority_status": False,
        },
        headers=student_headers,
    )

    with patch("app.services.gemini_service.generate_response", return_value=None):
        response = await client.post(
            "/api/chatbot/ask",
            json={"message": "Am I eligible for the disability scholarship?"},
            headers=student_headers,
        )
    assert response.status_code == 200
    body = response.json()
    assert body["question_type"] == "eligibility"
    assert "Eligible" in body["answer"]


@pytest.mark.asyncio
async def test_ask_with_scheme_id_targets_specific_scheme(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    created = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )
    scheme_id = created.json()["id"]

    student_token = await _login_student(client, verified_student)
    with patch("app.services.gemini_service.generate_response", return_value=None):
        response = await client.post(
            "/api/chatbot/ask",
            json={"message": "tell me about this", "scheme_id": scheme_id},
            headers={"Authorization": f"Bearer {student_token}"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["referenced_schemes"][0]["id"] == scheme_id


@pytest.mark.asyncio
async def test_ask_invalid_scheme_id_returns_404(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.post(
        "/api/chatbot/ask",
        json={"message": "tell me about this", "scheme_id": "000000000000000000000000"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_history_after_asking(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    with patch("app.services.gemini_service.generate_response", return_value=None):
        await client.post("/api/chatbot/ask", json={"message": "Explain the disability scholarship"}, headers=headers)

    response = await client.get("/api/chatbot/history", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["messages"]) == 2
    assert body["messages"][0]["role"] == "user"


@pytest.mark.asyncio
async def test_get_history_empty_when_no_conversation_yet(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.get("/api/chatbot/history", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["messages"] == []


@pytest.mark.asyncio
async def test_clear_history(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    with patch("app.services.gemini_service.generate_response", return_value=None):
        await client.post("/api/chatbot/ask", json={"message": "Explain the disability scholarship"}, headers=headers)

    clear_response = await client.delete("/api/chatbot/history", headers=headers)
    assert clear_response.status_code == 200

    history_response = await client.get("/api/chatbot/history", headers=headers)
    assert history_response.json()["messages"] == []


@pytest.mark.asyncio
async def test_history_requires_auth(client):
    response = await client.get("/api/chatbot/history")
    assert response.status_code == 401
