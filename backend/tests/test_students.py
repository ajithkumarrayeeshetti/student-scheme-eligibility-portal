"""
Tests for student profile creation/update endpoints and role-based access guards.
"""
import pytest


async def _login(client, verified_student):
    response = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": verified_student["password"]},
    )
    return response.json()["access_token"]


@pytest.mark.asyncio
async def test_get_profile_requires_auth(client):
    response = await client.get("/api/students/me")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_profile_success(client, verified_student):
    token = await _login(client, verified_student)
    response = await client.get("/api/students/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == verified_student["email"]
    assert response.json()["profile_completed"] is False


@pytest.mark.asyncio
async def test_create_full_profile(client, verified_student):
    token = await _login(client, verified_student)
    payload = {
        "age": 21,
        "gender": "female",
        "state": "Gujarat",
        "district": "Ahmedabad",
        "category": "OBC",
        "income": 250000,
        "college": "LJ University",
        "university": "Gujarat Technological University",
        "course": "B.Tech Computer Engineering",
        "year": "3rd Year",
        "cgpa": 8.4,
        "disability_status": False,
        "minority_status": False,
    }
    response = await client.put(
        "/api/students/me/profile", json=payload, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["profile_completed"] is True
    assert body["state"] == "Gujarat"
    assert body["cgpa"] == 8.4


@pytest.mark.asyncio
async def test_create_profile_invalid_cgpa_fails(client, verified_student):
    token = await _login(client, verified_student)
    payload = {
        "age": 21, "gender": "female", "state": "Gujarat", "district": "Ahmedabad",
        "category": "OBC", "income": 250000, "college": "LJU", "university": "GTU",
        "course": "B.Tech", "year": "3rd Year", "cgpa": 15.0,  # invalid: > 10
        "disability_status": False, "minority_status": False,
    }
    response = await client.put(
        "/api/students/me/profile", json=payload, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_partial_profile_update(client, verified_student):
    token = await _login(client, verified_student)
    headers = {"Authorization": f"Bearer {token}"}

    full_payload = {
        "age": 20, "gender": "male", "state": "Maharashtra", "district": "Pune",
        "category": "General", "income": 500000, "college": "COEP", "university": "SPPU",
        "course": "B.Tech", "year": "2nd Year", "cgpa": 7.9,
        "disability_status": False, "minority_status": False,
    }
    await client.put("/api/students/me/profile", json=full_payload, headers=headers)

    patch_response = await client.patch(
        "/api/students/me/profile", json={"cgpa": 9.1, "year": "3rd Year"}, headers=headers
    )
    assert patch_response.status_code == 200
    body = patch_response.json()
    assert body["cgpa"] == 9.1
    assert body["year"] == "3rd Year"
    assert body["state"] == "Maharashtra"  # untouched fields remain


@pytest.mark.asyncio
async def test_delete_account(client, verified_student):
    token = await _login(client, verified_student)
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.delete("/api/students/me", headers=headers)
    assert response.status_code == 200

    follow_up = await client.get("/api/students/me", headers=headers)
    assert follow_up.status_code == 401
