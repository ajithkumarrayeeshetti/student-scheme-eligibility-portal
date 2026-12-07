"""
Tests for app/services/reminder_service.py.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from bson import ObjectId

from app.services import reminder_service


def _scheme_doc(**overrides):
    now = datetime.now(timezone.utc)
    doc = {
        "_id": ObjectId(),
        "title": "Test Scholarship",
        "description": "A test scholarship for reminder job tests.",
        "scheme_type": "Scholarship",
        "source_portal": "Test Portal",
        "source_url": "https://example.gov.in",
        "application_link": "https://example.gov.in/apply",
        "benefits": "Full tuition coverage",
        "benefit_amount": 10000,
        "documents_required": [],
        "eligibility_rules": {
            "min_age": None, "max_age": None, "categories": [], "max_income": None,
            "states": [], "genders": [], "education_levels": [], "courses": [],
            "min_cgpa": None, "disability_required": False, "minority_required": False,
        },
        "is_active": True,
        "verified": True,
        "view_count": 0,
        "created_at": now,
        "updated_at": now,
    }
    doc.update(overrides)
    return doc


def _student_doc(**overrides):
    doc = {
        "_id": ObjectId(),
        "name": "Test Student",
        "email": "student@example.com",
        "is_verified": True,
        "profile_completed": True,
        "profile": {
            "age": 21, "gender": "female", "state": "Gujarat", "category": "General",
            "income": 200000, "course": "B.Tech", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        },
    }
    doc.update(overrides)
    return doc


@pytest.mark.asyncio
async def test_send_reminders_creates_notification_for_eligible_student_at_7_days(mock_mongo):
    students = mock_mongo["students"]
    schemes = mock_mongo["government_schemes"]
    notifications = mock_mongo["notifications"]

    deadline = datetime.now(timezone.utc) + timedelta(days=7)
    await schemes.insert_one(_scheme_doc(deadline=deadline))
    await students.insert_one(_student_doc())

    with patch("app.services.email_service._send_email", return_value=None) as mock_send:
        result = await reminder_service.send_deadline_reminders(students, schemes, notifications)

    assert result["notifications_created"] == 1
    assert result["emails_sent"] == 1
    mock_send.assert_called_once()

    notif = await notifications.find_one({})
    assert notif["type"] == "deadline_reminder"
    assert "7 day" in notif["message"]


@pytest.mark.asyncio
async def test_send_reminders_skips_ineligible_students(mock_mongo):
    students = mock_mongo["students"]
    schemes = mock_mongo["government_schemes"]
    notifications = mock_mongo["notifications"]

    deadline = datetime.now(timezone.utc) + timedelta(days=3)
    await schemes.insert_one(_scheme_doc(
        deadline=deadline,
        eligibility_rules={**_scheme_doc()["eligibility_rules"], "categories": ["SC"]},
    ))
    await students.insert_one(_student_doc())

    with patch("app.services.email_service._send_email", return_value=None):
        result = await reminder_service.send_deadline_reminders(students, schemes, notifications)

    assert result["notifications_created"] == 0
    assert result["emails_sent"] == 0


@pytest.mark.asyncio
async def test_send_reminders_ignores_deadlines_outside_offset_window(mock_mongo):
    students = mock_mongo["students"]
    schemes = mock_mongo["government_schemes"]
    notifications = mock_mongo["notifications"]

    deadline = datetime.now(timezone.utc) + timedelta(days=5)
    await schemes.insert_one(_scheme_doc(deadline=deadline))
    await students.insert_one(_student_doc())

    result = await reminder_service.send_deadline_reminders(students, schemes, notifications)
    assert result["notifications_created"] == 0
    assert result["schemes_checked"] == 0


@pytest.mark.asyncio
async def test_send_reminders_is_deduped_on_rerun(mock_mongo):
    students = mock_mongo["students"]
    schemes = mock_mongo["government_schemes"]
    notifications = mock_mongo["notifications"]

    deadline = datetime.now(timezone.utc) + timedelta(days=1)
    await schemes.insert_one(_scheme_doc(deadline=deadline))
    await students.insert_one(_student_doc())

    with patch("app.services.email_service._send_email", return_value=None):
        first = await reminder_service.send_deadline_reminders(students, schemes, notifications)
        second = await reminder_service.send_deadline_reminders(students, schemes, notifications)

    assert first["notifications_created"] == 1
    assert second["notifications_created"] == 0
    assert await notifications.count_documents({}) == 1


@pytest.mark.asyncio
async def test_send_reminders_ignores_unverified_students(mock_mongo):
    students = mock_mongo["students"]
    schemes = mock_mongo["government_schemes"]
    notifications = mock_mongo["notifications"]

    deadline = datetime.now(timezone.utc) + timedelta(days=1)
    await schemes.insert_one(_scheme_doc(deadline=deadline))
    await students.insert_one(_student_doc(is_verified=False))

    result = await reminder_service.send_deadline_reminders(students, schemes, notifications)
    assert result["notifications_created"] == 0


@pytest.mark.asyncio
async def test_send_reminders_no_upcoming_schemes_returns_zero(mock_mongo):
    students = mock_mongo["students"]
    schemes = mock_mongo["government_schemes"]
    notifications = mock_mongo["notifications"]

    result = await reminder_service.send_deadline_reminders(students, schemes, notifications)
    assert result == {"notifications_created": 0, "emails_sent": 0, "errors": [], "schemes_checked": 0}


@pytest.mark.asyncio
async def test_send_reminders_email_failure_does_not_block_notification(mock_mongo):
    students = mock_mongo["students"]
    schemes = mock_mongo["government_schemes"]
    notifications = mock_mongo["notifications"]

    deadline = datetime.now(timezone.utc) + timedelta(days=1)
    await schemes.insert_one(_scheme_doc(deadline=deadline))
    await students.insert_one(_student_doc())

    with patch("app.services.email_service.send_deadline_reminder_email", side_effect=Exception("SMTP down")):
        result = await reminder_service.send_deadline_reminders(students, schemes, notifications)

    assert result["notifications_created"] == 1
    assert result["emails_sent"] == 0
    assert len(result["errors"]) == 1


@pytest.mark.asyncio
async def test_notify_eligible_students_broadcasts_new_scheme(mock_mongo):
    students = mock_mongo["students"]
    notifications = mock_mongo["notifications"]
    scheme = _scheme_doc()
    await students.insert_one(_student_doc())

    from app.models.notification import NotificationType

    count = await reminder_service.notify_eligible_students(
        students, notifications, scheme, NotificationType.new_scheme, "A new scheme is live!"
    )
    assert count == 1

    notif = await notifications.find_one({})
    assert notif["type"] == "new_scheme"


@pytest.mark.asyncio
async def test_notify_eligible_students_dedupes_on_rerun(mock_mongo):
    students = mock_mongo["students"]
    notifications = mock_mongo["notifications"]
    scheme = _scheme_doc()
    await students.insert_one(_student_doc())

    from app.models.notification import NotificationType

    await reminder_service.notify_eligible_students(students, notifications, scheme, NotificationType.new_scheme, "msg")
    second_count = await reminder_service.notify_eligible_students(
        students, notifications, scheme, NotificationType.new_scheme, "msg"
    )
    assert second_count == 0
