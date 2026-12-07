"""
Tests for registration, verification, login, refresh, and password reset flows.
"""
import pytest


@pytest.mark.asyncio
async def test_register_student_success(client):
    response = await client.post(
        "/api/auth/register",
        json={"name": "Jane Doe", "email": "jane@example.com", "password": "Password123"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "jane@example.com"
    assert body["is_verified"] is False


@pytest.mark.asyncio
async def test_register_duplicate_email_fails(client):
    payload = {"name": "Jane Doe", "email": "dupe@example.com", "password": "Password123"}
    first = await client.post("/api/auth/register", json=payload)
    assert first.status_code == 201

    second = await client.post("/api/auth/register", json=payload)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "CONFLICT"


@pytest.mark.asyncio
async def test_register_weak_password_fails(client):
    response = await client.post(
        "/api/auth/register",
        json={"name": "Jane Doe", "email": "weak@example.com", "password": "onlyletters"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_unverified_student_fails(client):
    await client.post(
        "/api/auth/register",
        json={"name": "Unverified", "email": "unverified@example.com", "password": "Password123"},
    )
    response = await client.post(
        "/api/auth/login", json={"email": "unverified@example.com", "password": "Password123"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_verified_student_success(client, verified_student):
    response = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": verified_student["password"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["role"] == "student"


@pytest.mark.asyncio
async def test_login_wrong_password_fails(client, verified_student):
    response = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": "WrongPassword1"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


@pytest.mark.asyncio
async def test_refresh_token_flow(client, verified_student):
    login = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": verified_student["password"]},
    )
    refresh_token = login.json()["refresh_token"]

    response = await client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 200
    assert "access_token" in response.json()


@pytest.mark.asyncio
async def test_refresh_with_invalid_token_fails(client):
    response = await client.post("/api/auth/refresh", json={"refresh_token": "not-a-real-token"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_email_verification_flow(client, mock_mongo):
    await client.post(
        "/api/auth/register",
        json={"name": "ToVerify", "email": "toverify@example.com", "password": "Password123"},
    )
    student = await mock_mongo["students"].find_one({"email": "toverify@example.com"})
    token = student["verification_token"]

    response = await client.post("/api/auth/verify-email", json={"token": token})
    assert response.status_code == 200

    updated = await mock_mongo["students"].find_one({"email": "toverify@example.com"})
    assert updated["is_verified"] is True


@pytest.mark.asyncio
async def test_verify_with_invalid_token_fails(client):
    response = await client.post("/api/auth/verify-email", json={"token": "bogus-token"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_forgot_and_reset_password_flow(client, mock_mongo, verified_student):
    forgot = await client.post("/api/auth/forgot-password", json={"email": verified_student["email"]})
    assert forgot.status_code == 200

    student = await mock_mongo["students"].find_one({"email": verified_student["email"]})
    reset_token = student["password_reset_token"]
    assert reset_token is not None

    reset = await client.post(
        "/api/auth/reset-password", json={"token": reset_token, "new_password": "NewPassword123"}
    )
    assert reset.status_code == 200

    login = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": "NewPassword123"},
    )
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_forgot_password_unknown_email_does_not_leak(client):
    response = await client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert response.status_code == 200  # Same response regardless of existence
