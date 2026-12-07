"""
API-level tests for the GET /api/students/me/report endpoint.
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
        "title": "Merit Scholarship",
        "description": "A scholarship for meritorious students.",
        "scheme_type": "Scholarship",
        "source_portal": "Test Portal",
        "eligibility_rules": {
            "min_age": None, "max_age": None, "categories": [], "max_income": None,
            "states": [], "genders": [], "education_levels": [], "courses": [],
            "min_cgpa": None, "disability_required": False, "minority_required": False,
        },
        "benefits": "Full tuition support",
        "benefit_amount": 50000,
        "is_active": True,
    }
    payload.update(overrides)
    return payload


async def _complete_profile(client, headers):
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


@pytest.mark.asyncio
async def test_report_requires_auth(client):
    response = await client.get("/api/students/me/report")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_report_requires_completed_profile(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.get("/api/students/me/report", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_report_pdf_default_format(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post("/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"})

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    await _complete_profile(client, headers)

    response = await client.get("/api/students/me/report", headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:4] == b"%PDF"


@pytest.mark.asyncio
async def test_report_csv_format(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post("/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"})

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    await _complete_profile(client, headers)

    response = await client.get("/api/students/me/report", params={"format": "csv"}, headers=headers)
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert b"Merit Scholarship" in response.content


@pytest.mark.asyncio
async def test_report_xlsx_format(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    await client.post("/api/schemes", json=_sample_scheme_payload(), headers={"Authorization": f"Bearer {admin_token}"})

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    await _complete_profile(client, headers)

    response = await client.get("/api/students/me/report", params={"format": "xlsx"}, headers=headers)
    assert response.status_code == 200
    assert "spreadsheetml" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_report_invalid_format_returns_422(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.get(
        "/api/students/me/report", params={"format": "docx"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_report_excludes_ineligible_schemes(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    await client.post(
        "/api/schemes",
        json=_sample_scheme_payload(
            title="SC Only Scheme",
            eligibility_rules={**_sample_scheme_payload()["eligibility_rules"], "categories": ["SC"]},
        ),
        headers=admin_headers,
    )

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    await _complete_profile(client, headers)  # category=OBC, doesn't match SC-only scheme

    response = await client.get("/api/students/me/report", params={"format": "csv"}, headers=headers)
    assert b"SC Only Scheme" not in response.content


@pytest.mark.asyncio
async def test_report_include_partial_flag_accepted(client, verified_admin, verified_student):
    admin_token = await _login_admin(client, verified_admin)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    await client.post("/api/schemes", json=_sample_scheme_payload(title="Open Scheme"), headers=admin_headers)

    student_token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {student_token}"}
    await _complete_profile(client, headers)

    response = await client.get(
        "/api/students/me/report", params={"format": "csv", "include_partial": True}, headers=headers
    )
    assert response.status_code == 200
