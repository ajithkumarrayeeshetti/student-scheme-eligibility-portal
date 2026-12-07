"""
API-level tests for:
  - Scheme CRUD (admin-only write access enforced)
  - Search API filters (state, course, income, category, gender, scheme_type, deadline, benefit amount)
  - Eligibility endpoints wired through the real HTTP layer
"""
import pytest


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
        "title": "National Merit Scholarship",
        "description": "A scholarship for meritorious students from economically weaker backgrounds.",
        "scheme_type": "Scholarship",
        "source_portal": "National Scholarship Portal",
        "source_url": "https://scholarships.gov.in/scheme/1",
        "eligibility_rules": {
            "min_age": 17,
            "max_age": 25,
            "categories": ["OBC", "SC", "ST"],
            "max_income": 250000,
            "states": ["Gujarat", "Maharashtra"],
            "genders": [],
            "education_levels": ["3rd Year", "4th Year"],
            "courses": ["B.Tech", "B.E."],
            "min_cgpa": 7.0,
            "disability_required": False,
            "minority_required": False,
        },
        "benefits": "₹50,000 per annum tuition support",
        "benefit_amount": 50000,
        "deadline": "2026-12-31T00:00:00Z",
        "application_link": "https://scholarships.gov.in/apply/1",
        "is_active": True,
    }
    payload.update(overrides)
    return payload


# ---- CRUD: admin-only write access -----------------------------------------------

@pytest.mark.asyncio
async def test_create_scheme_requires_admin(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_create_scheme_requires_auth(client):
    response = await client.post("/api/schemes", json=_sample_scheme_payload())
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_admin_can_create_scheme(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    response = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "National Merit Scholarship"
    assert body["eligibility_rules"]["max_income"] == 250000


@pytest.mark.asyncio
async def test_admin_can_update_scheme(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    created = await client.post("/api/schemes", json=_sample_scheme_payload(), headers=headers)
    scheme_id = created.json()["id"]

    response = await client.put(
        f"/api/schemes/{scheme_id}", json={"title": "Updated Scholarship Name"}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Updated Scholarship Name"


@pytest.mark.asyncio
async def test_student_cannot_update_scheme(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    created = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )
    scheme_id = created.json()["id"]

    student_token = await _login_student(client, verified_student)
    response = await client.put(
        f"/api/schemes/{scheme_id}",
        json={"title": "Hacked Title"},
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_can_delete_scheme(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    created = await client.post("/api/schemes", json=_sample_scheme_payload(), headers=headers)
    scheme_id = created.json()["id"]

    response = await client.delete(f"/api/schemes/{scheme_id}", headers=headers)
    assert response.status_code == 200

    follow_up = await client.get(f"/api/schemes/{scheme_id}")
    assert follow_up.status_code == 404


@pytest.mark.asyncio
async def test_get_nonexistent_scheme_returns_404(client):
    response = await client.get("/api/schemes/000000000000000000000000")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_scheme_invalid_age_range_fails_validation(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    payload = _sample_scheme_payload()
    payload["eligibility_rules"]["min_age"] = 30
    payload["eligibility_rules"]["max_age"] = 20  # invalid: max < min
    response = await client.post(
        "/api/schemes", json=payload, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 422


# ---- Search API filters -----------------------------------------------------------

@pytest.mark.asyncio
async def test_search_by_keyword(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Merit Scholarship for Girls", description="A scholarship recognizing top academic performers."), headers=headers)
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Sports Grant Program", description="Financial support for state-level athletes."), headers=headers)

    response = await client.get("/api/schemes", params={"keyword": "Merit"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert "Merit" in body["results"][0]["title"]


@pytest.mark.asyncio
async def test_search_by_state_matches_and_excludes(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post(
        "/api/schemes",
        json=_sample_scheme_payload(
            title="Gujarat Only Scheme",
            eligibility_rules={**_sample_scheme_payload()["eligibility_rules"], "states": ["Gujarat"]},
        ),
        headers=headers,
    )
    await client.post(
        "/api/schemes",
        json=_sample_scheme_payload(
            title="Kerala Only Scheme",
            eligibility_rules={**_sample_scheme_payload()["eligibility_rules"], "states": ["Kerala"]},
        ),
        headers=headers,
    )

    response = await client.get("/api/schemes", params={"state": "Gujarat"})
    body = response.json()
    titles = [r["title"] for r in body["results"]]
    assert "Gujarat Only Scheme" in titles
    assert "Kerala Only Scheme" not in titles


@pytest.mark.asyncio
async def test_search_by_state_includes_open_to_all_schemes(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    open_rules = {**_sample_scheme_payload()["eligibility_rules"], "states": []}
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(title="Open To All States", eligibility_rules=open_rules),
        headers=headers,
    )

    response = await client.get("/api/schemes", params={"state": "Nagaland"})
    body = response.json()
    titles = [r["title"] for r in body["results"]]
    assert "Open To All States" in titles


@pytest.mark.asyncio
async def test_search_by_course_substring(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Engineering Scholarship"), headers=headers)

    response = await client.get("/api/schemes", params={"course": "B.Tech"})
    body = response.json()
    assert body["total"] == 1


@pytest.mark.asyncio
async def test_search_by_max_income_excludes_stricter_schemes(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    strict_rules = {**_sample_scheme_payload()["eligibility_rules"], "max_income": 100000}
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(title="Strict Income Scheme", eligibility_rules=strict_rules),
        headers=headers,
    )

    # Student's income (300000) exceeds the scheme's ceiling (100000) -> should NOT show up
    response = await client.get("/api/schemes", params={"max_income": 300000})
    body = response.json()
    titles = [r["title"] for r in body["results"]]
    assert "Strict Income Scheme" not in titles


@pytest.mark.asyncio
async def test_search_by_category(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="OBC/SC/ST Scheme"), headers=headers)

    response = await client.get("/api/schemes", params={"category": "General"})
    body = response.json()
    titles = [r["title"] for r in body["results"]]
    assert "OBC/SC/ST Scheme" not in titles  # General not in ["OBC","SC","ST"]

    response2 = await client.get("/api/schemes", params={"category": "OBC"})
    body2 = response2.json()
    titles2 = [r["title"] for r in body2["results"]]
    assert "OBC/SC/ST Scheme" in titles2


@pytest.mark.asyncio
async def test_search_by_scheme_type(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="A Fellowship", scheme_type="Fellowship"), headers=headers)
    await client.post("/api/schemes", json=_sample_scheme_payload(title="A Scholarship", scheme_type="Scholarship"), headers=headers)

    response = await client.get("/api/schemes", params={"scheme_type": "Fellowship"})
    body = response.json()
    assert body["total"] == 1
    assert body["results"][0]["title"] == "A Fellowship"


@pytest.mark.asyncio
async def test_search_by_deadline_range(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post(
        "/api/schemes",
        json=_sample_scheme_payload(title="Early Deadline", deadline="2026-08-01T00:00:00Z"),
        headers=headers,
    )
    await client.post(
        "/api/schemes",
        json=_sample_scheme_payload(title="Late Deadline", deadline="2027-06-01T00:00:00Z"),
        headers=headers,
    )

    response = await client.get("/api/schemes", params={"deadline_before": "2026-12-31T00:00:00Z"})
    body = response.json()
    titles = [r["title"] for r in body["results"]]
    assert "Early Deadline" in titles
    assert "Late Deadline" not in titles


@pytest.mark.asyncio
async def test_search_by_benefit_amount_range(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Small Grant", benefit_amount=5000), headers=headers)
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Big Grant", benefit_amount=100000), headers=headers)

    response = await client.get("/api/schemes", params={"min_benefit_amount": 50000})
    body = response.json()
    titles = [r["title"] for r in body["results"]]
    assert "Big Grant" in titles
    assert "Small Grant" not in titles


@pytest.mark.asyncio
async def test_search_pagination(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    for i in range(5):
        await client.post("/api/schemes", json=_sample_scheme_payload(title=f"Scheme {i}"), headers=headers)

    response = await client.get("/api/schemes", params={"page": 1, "page_size": 2})
    body = response.json()
    assert body["total"] == 5
    assert len(body["results"]) == 2
    assert body["total_pages"] == 3


@pytest.mark.asyncio
async def test_search_excludes_inactive_schemes_by_default(client, verified_admin):
    token = await _login_admin(client, verified_admin)
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Inactive Scheme", is_active=False), headers=headers)

    response = await client.get("/api/schemes")
    body = response.json()
    titles = [r["title"] for r in body["results"]]
    assert "Inactive Scheme" not in titles

    response_all = await client.get("/api/schemes", params={"is_active": False})
    body_all = response_all.json()
    titles_all = [r["title"] for r in body_all["results"]]
    assert "Inactive Scheme" in titles_all


# ---- Eligibility endpoints (via HTTP) ---------------------------------------------

@pytest.mark.asyncio
async def test_eligibility_endpoint_for_single_scheme(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    created = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )
    scheme_id = created.json()["id"]

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    await client.put(
        "/api/students/me/profile",
        json={
            "age": 21, "gender": "female", "state": "Gujarat", "district": "Surat",
            "category": "OBC", "income": 200000, "college": "LJU", "university": "GTU",
            "course": "B.Tech Computer Engineering", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        },
        headers=headers,
    )

    response = await client.get(f"/api/schemes/{scheme_id}/eligibility", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "Eligible"
    assert body["score"] == 100.0


@pytest.mark.asyncio
async def test_eligibility_endpoint_requires_auth(client, verified_admin):
    admin_token = await _login_admin(client, verified_admin)
    created = await client.post(
        "/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"}
    )
    scheme_id = created.json()["id"]

    response = await client.get(f"/api/schemes/{scheme_id}/eligibility")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_eligibility_all_requires_completed_profile(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.get("/api/schemes/eligibility/all", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_eligibility_all_returns_sorted_results(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Scheme A: student matches everything
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Perfect Match"), headers=admin_headers)
    # Scheme B: student fails category (hard fail)
    mismatched_rules = {**_sample_scheme_payload()["eligibility_rules"], "categories": ["ST"]}
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(title="Category Mismatch", eligibility_rules=mismatched_rules),
        headers=admin_headers,
    )

    student_token = await _login_student(client, verified_student)
    student_headers = {"Authorization": f"Bearer {student_token}"}
    await client.put(
        "/api/students/me/profile",
        json={
            "age": 21, "gender": "female", "state": "Gujarat", "district": "Surat",
            "category": "OBC", "income": 200000, "college": "LJU", "university": "GTU",
            "course": "B.Tech Computer Engineering", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        },
        headers=student_headers,
    )

    response = await client.get("/api/schemes/eligibility/all", headers=student_headers)
    assert response.status_code == 200
    results = response.json()
    assert results[0]["scheme_title"] == "Perfect Match"
    assert results[0]["status"] == "Eligible"
    mismatch_result = next(r for r in results if r["scheme_title"] == "Category Mismatch")
    assert mismatch_result["status"] == "Not Eligible"


@pytest.mark.asyncio
async def test_eligibility_all_filter_by_status(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Perfect Match"), headers=admin_headers)
    mismatched_rules = {**_sample_scheme_payload()["eligibility_rules"], "categories": ["ST"]}
    await client.post(
        "/api/schemes", json=_sample_scheme_payload(title="Category Mismatch", eligibility_rules=mismatched_rules),
        headers=admin_headers,
    )

    student_token = await _login_student(client, verified_student)
    student_headers = {"Authorization": f"Bearer {student_token}"}
    await client.put(
        "/api/students/me/profile",
        json={
            "age": 21, "gender": "female", "state": "Gujarat", "district": "Surat",
            "category": "OBC", "income": 200000, "college": "LJU", "university": "GTU",
            "course": "B.Tech Computer Engineering", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        },
        headers=student_headers,
    )

    response = await client.get(
        "/api/schemes/eligibility/all", params={"status": "Not Eligible"}, headers=student_headers
    )
    results = response.json()
    assert len(results) == 1
    assert results[0]["scheme_title"] == "Category Mismatch"
