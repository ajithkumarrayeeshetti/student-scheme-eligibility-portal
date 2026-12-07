"""
Student profile endpoints. All routes require a valid, verified student
access token (see core/deps.get_current_student).
"""
import io
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.core.deps import get_current_student
from app.core.exceptions import BadRequestException, NotFoundException
from app.database import schemes_collection, students_collection
from app.models.student import (
    StudentProfileCreateRequest,
    StudentProfileUpdateRequest,
    StudentResponse,
)
from app.services import eligibility_service, report_service
from app.services.scheme_service import list_all_schemes_for_matching

router = APIRouter(prefix="/api/students", tags=["Students"])


@router.get("/me", response_model=StudentResponse)
async def get_my_profile(current_student: dict = Depends(get_current_student)):
    return StudentResponse.from_mongo(current_student)


@router.put("/me/profile", response_model=StudentResponse)
async def create_or_replace_profile(
    payload: StudentProfileCreateRequest,
    current_student: dict = Depends(get_current_student),
):
    """Full profile create/replace — used on first-time profile setup."""
    students = students_collection()
    update = {
        "profile": payload.model_dump(mode="json"),
        "profile_completed": True,
        "updated_at": datetime.now(timezone.utc),
    }
    await students.update_one({"_id": ObjectId(current_student["_id"])}, {"$set": update})
    updated = await students.find_one({"_id": ObjectId(current_student["_id"])})
    return StudentResponse.from_mongo(updated)


@router.patch("/me/profile", response_model=StudentResponse)
async def update_profile(
    payload: StudentProfileUpdateRequest,
    current_student: dict = Depends(get_current_student),
):
    """Partial profile update — only provided fields are changed."""
    students = students_collection()
    changes = payload.model_dump(mode="json", exclude_unset=True, exclude_none=True)

    if not changes:
        updated = await students.find_one({"_id": ObjectId(current_student["_id"])})
        return StudentResponse.from_mongo(updated)

    set_fields = {f"profile.{key}": value for key, value in changes.items()}
    set_fields["updated_at"] = datetime.now(timezone.utc)
    set_fields["profile_completed"] = True

    result = await students.update_one({"_id": ObjectId(current_student["_id"])}, {"$set": set_fields})
    if result.matched_count == 0:
        raise NotFoundException("Student not found")

    updated = await students.find_one({"_id": ObjectId(current_student["_id"])})
    return StudentResponse.from_mongo(updated)


@router.delete("/me")
async def delete_my_account(current_student: dict = Depends(get_current_student)):
    students = students_collection()
    await students.delete_one({"_id": ObjectId(current_student["_id"])})
    return {"success": True, "message": "Account deleted successfully"}


@router.get("/me/report")
async def export_eligible_schemes_report(
    format: str = Query("pdf", pattern="^(pdf|csv|xlsx)$"),
    include_partial: bool = Query(False, description="Include 'Partially Eligible' schemes, not just 'Eligible'"),
    current_student: dict = Depends(get_current_student),
):
    """
    Exports the student's eligible schemes as a PDF, CSV, or Excel file.
    Content is derived the same way as the eligibility engine everywhere
    else in the app (app/services/eligibility_service.py) — this endpoint
    doesn't re-decide eligibility, it just reports the same verdicts.
    """
    if not current_student.get("profile_completed"):
        raise BadRequestException("Please complete your profile before exporting a report")

    profile = eligibility_service.profile_from_student_doc(current_student)
    scheme_docs = await list_all_schemes_for_matching(schemes_collection())

    results = [eligibility_service.evaluate_eligibility(profile, doc) for doc in scheme_docs]
    allowed_statuses = {"Eligible", "Partially Eligible"} if include_partial else {"Eligible"}
    filtered = [r for r in results if r.status.value in allowed_statuses]
    filtered.sort(key=lambda r: r.score, reverse=True)

    student_name = current_student.get("name", "")
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    filename = f"eligible_schemes_{timestamp}.{format}"

    if format == "csv":
        content = report_service.generate_csv(filtered)
        media_type = "text/csv"
    elif format == "xlsx":
        content = report_service.generate_excel(filtered, student_name=student_name)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        content = report_service.generate_pdf(filtered, student_name=student_name)
        media_type = "application/pdf"

    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
