"""
Tests for app/routers/admin_management.py: student list, the scraped-data
verification queue, and analytics endpoints.
"""
import pytest

from app.services.scraper_service import run_scraper
from app.scrapers.base_scraper import BaseScraper
from app.scrapers.schema import RawScrapedScheme


class _FakeScraper(BaseScraper):
    source_name = "Fake Source"

    def scrape(self):
        return [
            RawScrapedScheme(
                name="Scraped Scholarship",
                official_link="https://example.gov.in/scheme/1",
                source_portal="Fake Source",
                description="A scraped scholarship pending admin review.",
            )
        ]


async def _login_admin(client, verified_admin):
    response = await client.post(
        "/api/auth/admin/login",
        json={"email": verified_admin["email"], "password": verified_admin["password"]},
    )
    return response.json()["access_token"]


async def _login_student(client, verified_student):
    response = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": verified_student["password"]},
    )
    return response.json()["access_token"]


def _sample_scheme_payload(**overrides):
    payload = {
        "title": "Admin Created Scholarship",
        "description": "A scholarship created directly by an admin.",
        "scheme_type": "Scholarship",
        "source_portal": "Admin Portal",
        "eligibility_rules": {
            "min_age": None, "max_age": None, "categories": [], "max_income": None,
            "states": [], "genders": [], "education_levels": [], "courses": [],
            "min_cgpa": None, "disability_required": False, "minority_required": False,
        },
        "benefits": "Full tuition",
        "is_active": True,
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_student_list_requires_admin(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.get("/api/admin/students", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_student_list_returns_students(client, verified_admin, verified_student):
    token = await _login_admin(client, verified_admin)
    response = await client.get("/api/admin/students", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    emails = [s["email"] for s in response.json()]
    assert verified_student["email"] in emails


@pytest.mark.asyncio
async def test_admin_created_scheme_is_verified_and_active_immediately(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    response = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {token}"}
    )
    body = response.json()
    assert body["verified"] is True
    assert body["is_active"] is True


@pytest.mark.asyncio
async def test_scraped_scheme_lands_in_pending_verification_queue(client, verified_admin, mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    await run_scraper(_FakeScraper, schemes, logs, check_links=False)

    token = await _login_admin(client, verified_admin)
    response = await client.get(
        "/api/admin/schemes/pending-verification", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["results"][0]["title"] == "Scraped Scholarship"
    assert body["results"][0]["verified"] is False
    assert body["results"][0]["is_active"] is False


@pytest.mark.asyncio
async def test_scraped_scheme_not_visible_in_public_search_until_verified(client, verified_admin, mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    await run_scraper(_FakeScraper, schemes, logs, check_links=False)

    response = await client.get("/api/schemes", params={"keyword": "Scraped"})
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_verify_scraped_scheme_activates_it(client, verified_admin, mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    await run_scraper(_FakeScraper, schemes, logs, check_links=False)

    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    queue = await client.get("/api/admin/schemes/pending-verification", headers=headers)
    scheme_id = queue.json()["results"][0]["id"]

    response = await client.post(f"/api/admin/schemes/{scheme_id}/verify", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["verified"] is True
    assert body["is_active"] is True

    public_search = await client.get("/api/schemes", params={"keyword": "Scraped"})
    assert public_search.json()["total"] == 1


@pytest.mark.asyncio
async def test_reject_scraped_scheme_deletes_it(client, verified_admin, mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    await run_scraper(_FakeScraper, schemes, logs, check_links=False)

    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    queue = await client.get("/api/admin/schemes/pending-verification", headers=headers)
    scheme_id = queue.json()["results"][0]["id"]

    response = await client.post(f"/api/admin/schemes/{scheme_id}/reject", headers=headers)
    assert response.status_code == 200

    queue_after = await client.get("/api/admin/schemes/pending-verification", headers=headers)
    assert queue_after.json()["total"] == 0


@pytest.mark.asyncio
async def test_rescrape_preserves_admin_verification_decision(client, verified_admin, mock_mongo):
    schemes = mock_mongo["government_schemes"]
    logs = mock_mongo["scraper_logs"]
    await run_scraper(_FakeScraper, schemes, logs, check_links=False)

    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    queue = await client.get("/api/admin/schemes/pending-verification", headers=headers)
    scheme_id = queue.json()["results"][0]["id"]
    await client.post(f"/api/admin/schemes/{scheme_id}/verify", headers=headers)

    await run_scraper(_FakeScraper, schemes, logs, check_links=False)

    scheme_after_rescrape = await client.get(f"/api/schemes/{scheme_id}")
    assert scheme_after_rescrape.json()["verified"] is True
    assert scheme_after_rescrape.json()["is_active"] is True


@pytest.mark.asyncio
async def test_analytics_overview_counts(client, verified_admin, verified_student):
    token = await _login_admin(client, verified_admin)
    response = await client.get("/api/admin/analytics/overview", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    body = response.json()
    assert body["total_students"] >= 1
    assert "pending_verification" in body


@pytest.mark.asyncio
async def test_analytics_students_by_state(client, verified_admin, verified_student):
    student_token = await _login_student(client, verified_student)
    await client.put(
        "/api/students/me/profile",
        json={
            "age": 21, "gender": "female", "state": "Gujarat", "district": "Surat",
            "category": "OBC", "income": 200000, "college": "LJU", "university": "GTU",
            "course": "B.Tech", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        },
        headers={"Authorization": f"Bearer {student_token}"},
    )

    admin_token = await _login_admin(client, verified_admin)
    response = await client.get(
        "/api/admin/analytics/students-by-state", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert response.status_code == 200
    labels = [r["label"] for r in response.json()]
    assert "Gujarat" in labels


@pytest.mark.asyncio
async def test_analytics_most_viewed_schemes_reflects_view_increments(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    created = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {token}"}
    )
    scheme_id = created.json()["id"]

    for _ in range(3):
        await client.get(f"/api/schemes/{scheme_id}")

    response = await client.get(
        "/api/admin/analytics/most-viewed-schemes", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    top = response.json()[0]
    assert top["label"] == "Admin Created Scholarship"
    assert top["count"] == 3


@pytest.mark.asyncio
async def test_analytics_requires_admin(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.get(
        "/api/admin/analytics/overview", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 403
