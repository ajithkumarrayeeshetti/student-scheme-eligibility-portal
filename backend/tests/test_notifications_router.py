"""
API-level tests for app/routers/notifications.py.
"""
import pytest

from app.models.notification import NotificationType
from app.services import notification_service


async def _login_student(client, verified_student):
    response = await client.post(
        "/api/auth/login",
        json={"email": verified_student["email"], "password": verified_student["password"]},
    )
    return response.json()["access_token"]


@pytest.mark.asyncio
async def test_list_notifications_requires_auth(client):
    response = await client.get("/api/notifications")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_list_notifications_empty_initially(client, verified_student):
    token = await _login_student(client, verified_student)
    response = await client.get("/api/notifications", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_list_and_count_notifications(client, verified_student, mock_mongo):
    await notification_service.create_notification(
        mock_mongo["notifications"], verified_student["id"], NotificationType.new_scheme, "New scheme available!"
    )
    token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {token}"}

    list_response = await client.get("/api/notifications", headers=headers)
    assert len(list_response.json()) == 1

    count_response = await client.get("/api/notifications/count", headers=headers)
    assert count_response.json() == {"total": 1, "unread": 1}


@pytest.mark.asyncio
async def test_mark_notification_read(client, verified_student, mock_mongo):
    doc = await notification_service.create_notification(
        mock_mongo["notifications"], verified_student["id"], NotificationType.deadline_reminder, "Deadline soon!"
    )
    token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.post(f"/api/notifications/{doc['_id']}/read", headers=headers)
    assert response.status_code == 200

    count_response = await client.get("/api/notifications/count", headers=headers)
    assert count_response.json()["unread"] == 0


@pytest.mark.asyncio
async def test_mark_notification_read_wrong_owner_returns_404(client, verified_student, mock_mongo):
    # Notification belongs to a different student_id — must not be markable by this student.
    doc = await notification_service.create_notification(
        mock_mongo["notifications"], "someone-elses-id", NotificationType.new_scheme, "Not yours"
    )
    token = await _login_student(client, verified_student)
    response = await client.post(
        f"/api/notifications/{doc['_id']}/read", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_mark_all_notifications_read(client, verified_student, mock_mongo):
    for i in range(3):
        await notification_service.create_notification(
            mock_mongo["notifications"], verified_student["id"], NotificationType.new_scheme, f"Notification {i}"
        )
    token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.post("/api/notifications/read-all", headers=headers)
    assert response.status_code == 200
    assert response.json()["marked_read"] == 3

    count_response = await client.get("/api/notifications/count", headers=headers)
    assert count_response.json()["unread"] == 0


@pytest.mark.asyncio
async def test_unread_only_filter(client, verified_student, mock_mongo):
    d1 = await notification_service.create_notification(
        mock_mongo["notifications"], verified_student["id"], NotificationType.new_scheme, "Unread one"
    )
    await notification_service.create_notification(
        mock_mongo["notifications"], verified_student["id"], NotificationType.new_scheme, "Will be read"
    )
    token = await _login_student(client, verified_student)
    headers = {"Authorization": f"Bearer {token}"}

    all_notifs = await notification_service.list_notifications(mock_mongo["notifications"], verified_student["id"])
    second = next(n for n in all_notifs if n["_id"] != d1["_id"])
    await notification_service.mark_as_read(mock_mongo["notifications"], verified_student["id"], second["_id"])

    response = await client.get("/api/notifications", params={"unread_only": True}, headers=headers)
    body = response.json()
    assert len(body) == 1
    assert body[0]["message"] == "Unread one"
