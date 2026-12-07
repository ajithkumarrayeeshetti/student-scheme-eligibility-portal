"""
FastAPI dependencies for extracting and validating the current user from the
Authorization header, plus role guards for student-only / admin-only routes.
"""
from typing import Optional

from fastapi import Depends, Header
from bson import ObjectId

from app.core.exceptions import CredentialsException, ForbiddenException
from app.core.security import decode_access_token
from app.database import admins_collection, students_collection


async def _extract_bearer_token(authorization: Optional[str] = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise CredentialsException("Missing or malformed Authorization header")
    return authorization.split(" ", 1)[1]


async def get_current_payload(token: str = Depends(_extract_bearer_token)) -> dict:
    payload = decode_access_token(token)
    if payload is None or payload.get("type") != "access":
        raise CredentialsException("Invalid or expired access token")
    return payload


async def get_current_student(payload: dict = Depends(get_current_payload)) -> dict:
    if payload.get("role") != "student":
        raise ForbiddenException("This action requires a student account")

    student_id = payload.get("sub")
    if not student_id or not ObjectId.is_valid(student_id):
        raise CredentialsException("Invalid token subject")

    student = await students_collection().find_one({"_id": ObjectId(student_id)})
    if not student:
        raise CredentialsException("Student account no longer exists")
    if not student.get("is_verified", False):
        raise ForbiddenException("Please verify your email before continuing")

    student["_id"] = str(student["_id"])
    return student


async def get_current_admin(payload: dict = Depends(get_current_payload)) -> dict:
    if payload.get("role") != "admin":
        raise ForbiddenException("This action requires an admin account")

    admin_id = payload.get("sub")
    if not admin_id or not ObjectId.is_valid(admin_id):
        raise CredentialsException("Invalid token subject")

    admin = await admins_collection().find_one({"_id": ObjectId(admin_id)})
    if not admin:
        raise CredentialsException("Admin account no longer exists")

    admin["_id"] = str(admin["_id"])
    return admin


async def get_current_super_admin(admin: dict = Depends(get_current_admin)) -> dict:
    if admin.get("role") != "super_admin":
        raise ForbiddenException("This action requires a super admin account")
    return admin
