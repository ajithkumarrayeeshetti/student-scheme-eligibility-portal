"""
API-level tests for app/routers/search.py.
"""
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
        "benefits": "Rs. 40,000 per annum",
        "benefit_amount": 40000,
        "deadline": None,
        "application_link": "https://example.gov.in/apply/1",
        "is_active": True,
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_semantic_search_endpoint_public_no_auth_required(client, verified_admin):
    admin_token = await _login_admin(client, verified_admin)
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )

    response = await client.post("/api/search/semantic", json={"query": "support for disabled students", "top_k": 5})
    assert response.status_code == 200
    body = response.json()
    assert "using_fallback_encoder" in body
    assert len(body["results"]) >= 1
    assert body["results"][0]["scheme"]["title"] == "Disability Support Scholarship"


@pytest.mark.asyncio
async def test_semantic_search_validates_min_query_length(client):
    response = await client.post("/api/search/semantic", json={"query": "a"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_reindex_requires_admin(client, verified_student):
    student_token = await _login_student(client, verified_student)
    response = await client.post("/api/search/reindex", headers={"Authorization": f"Bearer {student_token}"})
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_reindex_as_admin_succeeds(client, verified_admin):
    admin_token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {admin_token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(), headers=headers)

    response = await client.post("/api/search/reindex", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["schemes_indexed"] == 1


@pytest.mark.asyncio
async def test_personalized_search_requires_completed_profile(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.post(
        "/api/search/personalized", json={"top_k": 5}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_personalized_search_returns_ranked_results(client, verified_admin, verified_student):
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

    response = await client.post(
        "/api/search/personalized", json={"query": "disability support", "top_k": 5}, headers=student_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["results"]) == 1
    result = body["results"][0]
    assert result["eligibility_status"] == "Eligible"
    assert result["final_score"] > 0
    assert "weights_used" in body


@pytest.mark.asyncio
async def test_personalized_search_requires_auth(client):
    response = await client.post("/api/search/personalized", json={"top_k": 5})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_personalized_search_weight_override_validation(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.post(
        "/api/search/personalized",
        json={"top_k": 5, "weight_eligibility": 1.5},  # out of 0-1 range
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422
