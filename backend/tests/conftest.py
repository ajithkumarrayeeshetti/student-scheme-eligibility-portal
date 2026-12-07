"""
Pytest fixtures. Uses mongomock-motor to fully mock MongoDB so tests run
without a real Atlas connection, and monkeypatches the app's DB accessors
to point at the in-memory mock database.
"""
import asyncio
import os

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from mongomock_motor import AsyncMongoMockClient

# Ensure required env vars exist before Settings() is constructed anywhere
os.environ.setdefault("MONGO_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGO_DB_NAME", "test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_secret_key_for_ci_only")
os.environ.setdefault("JWT_REFRESH_SECRET_KEY", "test_refresh_secret_key_for_ci_only")

from app import database  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(autouse=True)
async def mock_mongo(monkeypatch):
    """Replace the real Motor client with an in-memory mock for every test."""
    mock_client = AsyncMongoMockClient()
    mock_db = mock_client["test_db"]

    database.mongo_manager.client = mock_client
    database.mongo_manager.db = mock_db

    await mock_db["students"].create_index("email", unique=True)
    await mock_db["admins"].create_index("email", unique=True)
    await mock_db["government_schemes"].create_index("dedupe_key", unique=True, sparse=True)
    await mock_db["chat_history"].create_index("student_id", unique=True)
    await mock_db["notifications"].create_index("dedupe_key", unique=True, sparse=True)

    yield mock_db

    await mock_client.drop_database("test_db")


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def verified_student(mock_mongo):
    """Insert a pre-verified student directly into the mock DB and return credentials."""
    from datetime import datetime, timezone
    from app.core.security import hash_password

    email = "verified@student.com"
    password = "Password123"
    doc = {
        "name": "Verified Student",
        "email": email,
        "password_hash": hash_password(password),
        "is_verified": True,
        "profile_completed": False,
        "profile": {},
        "verification_token": None,
        "verification_token_expires": None,
        "password_reset_token": None,
        "password_reset_token_expires": None,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    result = await mock_mongo["students"].insert_one(doc)
    return {"id": str(result.inserted_id), "email": email, "password": password}


@pytest_asyncio.fixture
async def verified_admin(mock_mongo):
    """Insert an admin directly into the mock DB and return credentials."""
    from datetime import datetime, timezone
    from app.core.security import hash_password

    email = "admin@portal.com"
    password = "AdminPass123"
    doc = {
        "name": "Portal Admin",
        "email": email,
        "password_hash": hash_password(password),
        "role": "super_admin",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    result = await mock_mongo["admins"].insert_one(doc)
    return {"id": str(result.inserted_id), "email": email, "password": password}
