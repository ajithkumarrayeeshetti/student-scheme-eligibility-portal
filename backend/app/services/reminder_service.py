"""
Deadline reminder job: for every active scheme whose deadline falls exactly
7, 3, or 1 day(s) from now, notify every student who is currently Eligible
for it — both an in-app Notification (Notification Center) and an email.

Dedup: each (student, scheme, days_before) combination gets a unique
`dedupe_key`, enforced by a unique sparse index on Notifications.dedupe_key
(see database.py) — so re-running this job on the same day (e.g. after a
restart) never sends duplicate reminders. The email is only sent when a
notification is actually created; if it already existed, we already
emailed for this exact reminder and never send it again on its own.

Kept intentionally simple (O(students × upcoming schemes)) rather than a
more complex targeted query — appropriate at this project's scale; a larger
deployment would pre-filter schemes by student category/state before the
full eligibility check.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import List

from motor.motor_asyncio import AsyncIOMotorCollection

from app.models.notification import NotificationType
from app.services import eligibility_service, email_service, notification_service

logger = logging.getLogger(__name__)

REMINDER_OFFSETS_DAYS = [7, 3, 1]
LOOKAHEAD_DAYS = max(REMINDER_OFFSETS_DAYS) + 1


def _days_until(deadline: datetime, now: datetime) -> int:
    """Whole-day difference, comparing calendar dates so a job that runs once
    daily reliably hits each offset exactly once regardless of time-of-day."""
    return (deadline.date() - now.date()).days


async def notify_eligible_students(
    students: AsyncIOMotorCollection,
    notifications: AsyncIOMotorCollection,
    scheme: dict,
    notif_type: NotificationType,
    message: str,
) -> int:
    """
    Broadcasts a notification (new_scheme / scheme_update) to every student
    currently Eligible for the given scheme. Used when an admin publishes a
    new scheme or approves one from the verification queue. Deduped per
    (student, scheme, type) so re-triggering an update doesn't spam.
    """
    count = 0
    student_cursor = students.find({"is_verified": True, "profile_completed": True})
    async for student in student_cursor:
        profile = eligibility_service.profile_from_student_doc(student)
        try:
            result = eligibility_service.evaluate_eligibility(profile, scheme)
        except Exception:  # noqa: BLE001
            continue
        if result.status.value != "Eligible":
            continue

        dedupe_key = f"{notif_type.value}:{student['_id']}:{scheme['_id']}"
        created = await notification_service.create_notification(
            notifications,
            student_id=str(student["_id"]),
            notif_type=notif_type,
            message=message,
            scheme_id=str(scheme["_id"]),
            dedupe_key=dedupe_key,
        )
        if created:
            count += 1
    return count


async def send_deadline_reminders(
    students: AsyncIOMotorCollection,
    schemes: AsyncIOMotorCollection,
    notifications: AsyncIOMotorCollection,
) -> dict:
    now = datetime.now(timezone.utc)
    window_end = now + timedelta(days=LOOKAHEAD_DAYS)

    upcoming_cursor = schemes.find(
        {"is_active": True, "deadline": {"$gte": now, "$lte": window_end}}
    )
    upcoming_schemes: List[dict] = [doc async for doc in upcoming_cursor]

    notifications_created = 0
    emails_sent = 0
    errors: List[str] = []

    relevant_schemes = [
        s for s in upcoming_schemes if _days_until(s["deadline"], now) in REMINDER_OFFSETS_DAYS
    ]

    if not relevant_schemes:
        return {"notifications_created": 0, "emails_sent": 0, "errors": [], "schemes_checked": 0}

    student_cursor = students.find({"is_verified": True, "profile_completed": True})
    async for student in student_cursor:
        profile = eligibility_service.profile_from_student_doc(student)

        for scheme in relevant_schemes:
            try:
                result = eligibility_service.evaluate_eligibility(profile, scheme)
                if result.status.value != "Eligible":
                    continue

                days_left = _days_until(scheme["deadline"], now)
                dedupe_key = f"deadline:{student['_id']}:{scheme['_id']}:{days_left}"
                message = (
                    f"Deadline for \"{scheme['title']}\" is in {days_left} day"
                    f"{'s' if days_left != 1 else ''} — you're eligible!"
                )

                created = await notification_service.create_notification(
                    notifications,
                    student_id=str(student["_id"]),
                    notif_type=NotificationType.deadline_reminder,
                    message=message,
                    scheme_id=str(scheme["_id"]),
                    dedupe_key=dedupe_key,
                )

                if created:
                    notifications_created += 1
                    try:
                        await email_service.send_deadline_reminder_email(
                            to_email=student["email"],
                            name=student["name"],
                            scheme_title=scheme["title"],
                            days_left=days_left,
                            deadline_str=scheme["deadline"].strftime("%d %B %Y"),
                            application_link=scheme.get("application_link") or scheme.get("source_url") or "",
                        )
                        emails_sent += 1
                    except Exception as exc:  # noqa: BLE001 — one failed email must not stop the rest
                        logger.warning("Failed to send reminder email to %s: %s", student["email"], exc)
                        errors.append(f"Email failed for {student['email']}: {exc}")

            except Exception as exc:  # noqa: BLE001 — one bad student/scheme pair must not abort the job
                logger.exception("Error processing reminder for student %s / scheme %s", student.get("_id"), scheme.get("_id"))
                errors.append(str(exc))

    return {
        "notifications_created": notifications_created,
        "emails_sent": emails_sent,
        "errors": errors,
        "schemes_checked": len(relevant_schemes),
    }
