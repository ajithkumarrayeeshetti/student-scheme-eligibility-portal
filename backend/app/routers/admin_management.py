"""
Admin-only endpoints for student management, the scraped-data verification
queue, and analytics — everything the admin dashboard's stats cards, tables,
and Chart.js charts consume.
"""
import math
from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, Query

from app.core.deps import get_current_admin
from app.core.exceptions import NotFoundException
from app.database import get_database, notifications_collection, schemes_collection, students_collection
from app.models.notification import NotificationType
from app.models.scheme import PaginatedSchemesResponse, SchemeResponse
from app.models.student import StudentResponse
from app.services import analytics_service, reminder_service, scheme_service

router = APIRouter(prefix="/api/admin", tags=["Admin - Management & Analytics"])


# ---- Student management -----------------------------------------------------------

@router.get("/students", response_model=List[StudentResponse])
async def list_students(
    state: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None, description="Matches against name or email"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin: dict = Depends(get_current_admin),
):
    query = {}
    if state:
        query["profile.state"] = state
    if category:
        query["profile.category"] = category
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
        ]

    skip = (page - 1) * page_size
    cursor = students_collection().find(query).sort("created_at", -1).skip(skip).limit(page_size)
    docs = [doc async for doc in cursor]
    return [StudentResponse.from_mongo(doc) for doc in docs]


@router.delete("/students/{student_id}")
async def remove_student(student_id: str, admin: dict = Depends(get_current_admin)):
    if not ObjectId.is_valid(student_id):
        raise NotFoundException("Student not found")
    result = await students_collection().delete_one({"_id": ObjectId(student_id)})
    if result.deleted_count == 0:
        raise NotFoundException("Student not found")
    return {"success": True, "message": "Student removed"}


# ---- Scraped-data verification queue -----------------------------------------------

@router.get("/schemes/pending-verification", response_model=PaginatedSchemesResponse)
async def get_pending_verification_queue(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin: dict = Depends(get_current_admin),
):
    """Scraped schemes awaiting a human review before they go live to students."""
    schemes = schemes_collection()
    query = {"verified": False}
    total = await schemes.count_documents(query)
    skip = (page - 1) * page_size
    cursor = schemes.find(query).sort("created_at", -1).skip(skip).limit(page_size)
    docs = [doc async for doc in cursor]

    return PaginatedSchemesResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(math.ceil(total / page_size), 1) if page_size else 1,
        results=[SchemeResponse.from_mongo(doc) for doc in docs],
    )


@router.post("/schemes/{scheme_id}/verify", response_model=SchemeResponse)
async def verify_scraped_scheme(scheme_id: str, admin: dict = Depends(get_current_admin)):
    """Approves a scraped scheme: marks it verified and activates it for students."""
    scheme = await scheme_service.get_scheme_by_id(schemes_collection(), scheme_id)
    await schemes_collection().update_one(
        {"_id": scheme["_id"]}, {"$set": {"verified": True, "is_active": True}}
    )
    updated = await scheme_service.get_scheme_by_id(schemes_collection(), scheme_id)

    # Best-effort: notify eligible students that a new scheme is live. A
    # failure here must never block the publish action itself.
    try:
        await reminder_service.notify_eligible_students(
            students_collection(),
            notifications_collection(),
            updated,
            NotificationType.new_scheme,
            f'A new scheme you\'re eligible for is now live: "{updated["title"]}"',
        )
    except Exception:  # noqa: BLE001
        pass

    return SchemeResponse.from_mongo(updated)


@router.post("/schemes/{scheme_id}/reject")
async def reject_scraped_scheme(scheme_id: str, admin: dict = Depends(get_current_admin)):
    """Rejects a scraped scheme (e.g. bad parse, duplicate, irrelevant) by deleting it."""
    await scheme_service.delete_scheme(schemes_collection(), scheme_id)
    return {"success": True, "message": "Scheme rejected and removed from the queue"}


# ---- Analytics ----------------------------------------------------------------------

@router.get("/analytics/overview")
async def analytics_overview(admin: dict = Depends(get_current_admin)):
    return await analytics_service.get_overview_stats(get_database())


@router.get("/analytics/students-by-state")
async def analytics_students_by_state(admin: dict = Depends(get_current_admin)):
    return await analytics_service.get_students_by_state(get_database())


@router.get("/analytics/students-by-category")
async def analytics_students_by_category(admin: dict = Depends(get_current_admin)):
    return await analytics_service.get_students_by_category(get_database())


@router.get("/analytics/monthly-registrations")
async def analytics_monthly_registrations(
    months: int = Query(6, ge=1, le=24), admin: dict = Depends(get_current_admin)
):
    return await analytics_service.get_monthly_registrations(get_database(), months=months)


@router.get("/analytics/most-viewed-schemes")
async def analytics_most_viewed_schemes(
    limit: int = Query(10, ge=1, le=50), admin: dict = Depends(get_current_admin)
):
    return await analytics_service.get_most_viewed_schemes(get_database(), limit=limit)
