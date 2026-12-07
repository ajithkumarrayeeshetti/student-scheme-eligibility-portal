"""
Seeds deterministic test data for E2E test runs (Playwright) and local
manual testing: a pre-verified student, an admin, and one sample scheme.
Idempotent — safe to run multiple times (upserts by email/title).

Usage:
    python scripts/seed_e2e_data.py

Requires the same environment variables as the main app (MONGO_URI,
MONGO_DB_NAME). Intended for a disposable test database only — never run
against a production MONGO_URI.
"""
import asyncio
from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings
from app.core.security import hash_password

E2E_STUDENT_EMAIL = "e2e.student@example.com"
E2E_STUDENT_PASSWORD = "E2ePassword123"
E2E_ADMIN_EMAIL = "e2e.admin@example.com"
E2E_ADMIN_PASSWORD = "E2eAdminPass123"


async def seed():
    client = AsyncIOMotorClient(settings.MONGO_URI)
    db = client[settings.MONGO_DB_NAME]
    now = datetime.now(timezone.utc)

    await db["students"].update_one(
        {"email": E2E_STUDENT_EMAIL},
        {
            "$set": {
                "name": "E2E Test Student",
                "email": E2E_STUDENT_EMAIL,
                "password_hash": hash_password(E2E_STUDENT_PASSWORD),
                "is_verified": True,
                "profile_completed": True,
                "profile": {
                    "age": 21, "gender": "female", "state": "Gujarat", "district": "Surat",
                    "category": "OBC", "income": 200000, "college": "Test College",
                    "university": "Test University", "course": "B.Tech Computer Engineering",
                    "year": "3rd Year", "cgpa": 8.2, "disability_status": False, "minority_status": False,
                },
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )
    print(f"Seeded student: {E2E_STUDENT_EMAIL} / {E2E_STUDENT_PASSWORD}")

    await db["admins"].update_one(
        {"email": E2E_ADMIN_EMAIL},
        {
            "$set": {
                "name": "E2E Test Admin",
                "email": E2E_ADMIN_EMAIL,
                "password_hash": hash_password(E2E_ADMIN_PASSWORD),
                "role": "super_admin",
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )
    print(f"Seeded admin: {E2E_ADMIN_EMAIL} / {E2E_ADMIN_PASSWORD}")

    await db["government_schemes"].update_one(
        {"dedupe_key": "e2e seed::e2e test scholarship"},
        {
            "$set": {
                "title": "E2E Test Scholarship",
                "description": "A seeded scheme used only for automated E2E tests.",
                "scheme_type": "Scholarship",
                "source_portal": "E2E Seed",
                "source_url": "https://example.gov.in",
                "application_link": "https://example.gov.in/apply",
                "benefits": "Full tuition coverage",
                "benefit_amount": 50000,
                "documents_required": ["Income certificate", "Aadhaar card"],
                "deadline": None,
                "eligibility_rules": {
                    "min_age": None, "max_age": None, "categories": [], "max_income": None,
                    "states": [], "genders": [], "education_levels": [], "courses": [],
                    "min_cgpa": None, "disability_required": False, "minority_required": False,
                },
                "dedupe_key": "e2e seed::e2e test scholarship",
                "is_active": True,
                "verified": True,
                "view_count": 0,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now, "created_by": "seed_script"},
        },
        upsert=True,
    )
    print("Seeded sample scheme: E2E Test Scholarship")

    client.close()


if __name__ == "__main__":
    asyncio.run(seed())
