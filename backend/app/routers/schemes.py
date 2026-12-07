"""
GovernmentSchemes endpoints.

Write access (create/update/delete) is admin-only via get_current_admin.
Read access (get/search) is open to any authenticated student, and search
is also usable without auth for public browsing (kept public intentionally
so prospective students can browse before registering).
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import get_current_admin, get_current_student
from app.database import notifications_collection, schemes_collection, students_collection
from app.core.exceptions import BadRequestException
from app.models.eligibility import EligibilityResult
from app.models.notification import NotificationType
from app.models.scheme import (
    PaginatedSchemesResponse,
    SchemeCreateRequest,
    SchemeResponse,
    SchemeUpdateRequest,
)
from app.services import eligibility_service, reminder_service, scheme_service
from bson import ObjectId

router = APIRouter(prefix="/api/schemes", tags=["Government Schemes"])


# ---- Admin-only write endpoints ---------------------------------------------

@router.post("", response_model=SchemeResponse, status_code=status.HTTP_201_CREATED)
async def create_scheme(payload: SchemeCreateRequest, admin: dict = Depends(get_current_admin)):
    scheme = await scheme_service.create_scheme(schemes_collection(), payload, admin["_id"])
    return SchemeResponse.from_mongo(scheme)


@router.put("/{scheme_id}", response_model=SchemeResponse)
async def update_scheme(
    scheme_id: str, payload: SchemeUpdateRequest, admin: dict = Depends(get_current_admin)
):
    scheme = await scheme_service.update_scheme(schemes_collection(), scheme_id, payload)

    if scheme.get("is_active"):
        try:
            await reminder_service.notify_eligible_students(
                students_collection(),
                notifications_collection(),
                scheme,
                NotificationType.scheme_update,
                f'A scheme you\'re eligible for was updated: "{scheme["title"]}"',
            )
        except Exception:  # noqa: BLE001
            pass

    return SchemeResponse.from_mongo(scheme)


@router.delete("/{scheme_id}")
async def delete_scheme(scheme_id: str, admin: dict = Depends(get_current_admin)):
    await scheme_service.delete_scheme(schemes_collection(), scheme_id)
    return {"success": True, "message": "Scheme deleted successfully"}


# ---- Read / search endpoints -------------------------------------------------

@router.get("/{scheme_id}", response_model=SchemeResponse)
async def get_scheme(scheme_id: str):
    scheme = await scheme_service.get_scheme_by_id(schemes_collection(), scheme_id)
    await scheme_service.increment_view_count(schemes_collection(), scheme_id)
    return SchemeResponse.from_mongo(scheme)


@router.get("", response_model=PaginatedSchemesResponse)
async def search_schemes(
    keyword: Optional[str] = Query(None, description="Full-text search across title/description"),
    state: Optional[str] = Query(None, description="Student's state"),
    course: Optional[str] = Query(None, description="Student's course, substring match"),
    max_income: Optional[float] = Query(None, ge=0, description="Student's annual income"),
    category: Optional[str] = Query(None, description="Student's category (General/OBC/SC/ST/EWS)"),
    gender: Optional[str] = Query(None, description="Student's gender"),
    scheme_type: Optional[str] = Query(None, description="Scholarship/Fellowship/Grant/etc."),
    deadline_before: Optional[datetime] = Query(None),
    deadline_after: Optional[datetime] = Query(None),
    min_benefit_amount: Optional[float] = Query(None, ge=0),
    max_benefit_amount: Optional[float] = Query(None, ge=0),
    is_active: Optional[bool] = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    result = await scheme_service.search_schemes(
        schemes_collection(),
        keyword=keyword,
        state=state,
        course=course,
        max_income=max_income,
        category=category,
        gender=gender,
        scheme_type=scheme_type,
        deadline_before=deadline_before,
        deadline_after=deadline_after,
        min_benefit_amount=min_benefit_amount,
        max_benefit_amount=max_benefit_amount,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )
    return PaginatedSchemesResponse(
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
        total_pages=result["total_pages"],
        results=[SchemeResponse.from_mongo(doc) for doc in result["results"]],
    )


# ---- Eligibility Engine endpoints --------------------------------------------

@router.get("/{scheme_id}/eligibility", response_model=EligibilityResult)
async def check_eligibility_for_scheme(
    scheme_id: str, current_student: dict = Depends(get_current_student)
):
    """Evaluate the logged-in student's own profile against one scheme."""
    scheme = await scheme_service.get_scheme_by_id(schemes_collection(), scheme_id)
    profile = eligibility_service.profile_from_student_doc(current_student)
    return eligibility_service.evaluate_eligibility(profile, scheme)


@router.get("/eligibility/all", response_model=List[EligibilityResult])
async def check_eligibility_for_all_schemes(
    status_filter: Optional[str] = Query(
        None, alias="status", description="Filter by Eligible / Partially Eligible / Not Eligible"
    ),
    current_student: dict = Depends(get_current_student),
):
    """Evaluate the logged-in student's profile against every active scheme."""
    if not current_student.get("profile_completed"):
        raise BadRequestException("Please complete your profile before checking eligibility")

    profile = eligibility_service.profile_from_student_doc(current_student)
    schemes = await scheme_service.list_all_schemes_for_matching(schemes_collection())

    results = [eligibility_service.evaluate_eligibility(profile, scheme) for scheme in schemes]
    results.sort(key=lambda r: r.score, reverse=True)

    if status_filter:
        results = [r for r in results if r.status.value.lower() == status_filter.lower()]

    return results
