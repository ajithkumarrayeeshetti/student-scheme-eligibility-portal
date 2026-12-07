"""
Business logic for authentication: registration, login, verification,
password reset, and token refresh. Kept separate from routers so it can be
unit-tested and reused (e.g., by an admin-created-student flow later).
"""
from datetime import datetime, timezone

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorCollection

from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    CredentialsException,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    generate_url_safe_token,
    get_expiry,
    hash_password,
    is_expired,
    verify_password,
)
from app.models.student import StudentRegisterRequest
from app.services.email_service import send_password_reset_email, send_verification_email


async def register_student(students: AsyncIOMotorCollection, payload: StudentRegisterRequest) -> dict:
    existing = await students.find_one({"email": payload.email.lower()})
    if existing:
        raise ConflictException("An account with this email already exists")

    verification_token = generate_url_safe_token()
    now = datetime.now(timezone.utc)

    doc = {
        "name": payload.name.strip(),
        "email": payload.email.lower(),
        "password_hash": hash_password(payload.password),
        "is_verified": False,
        "profile_completed": False,
        "profile": {},
        "verification_token": verification_token,
        "verification_token_expires": get_expiry(1440),  # 24h fallback constant
        "password_reset_token": None,
        "password_reset_token_expires": None,
        "created_at": now,
        "updated_at": now,
    }
    result = await students.insert_one(doc)
    doc["_id"] = result.inserted_id

    await send_verification_email(doc["email"], doc["name"], verification_token)
    return doc


async def verify_student_email(students: AsyncIOMotorCollection, token: str) -> None:
    student = await students.find_one({"verification_token": token})
    if not student:
        raise BadRequestException("Invalid or already-used verification token")
    if is_expired(student.get("verification_token_expires")):
        raise BadRequestException("Verification token has expired. Please request a new one.")

    await students.update_one(
        {"_id": student["_id"]},
        {
            "$set": {"is_verified": True, "updated_at": datetime.now(timezone.utc)},
            "$unset": {"verification_token": "", "verification_token_expires": ""},
        },
    )


async def resend_verification(students: AsyncIOMotorCollection, email: str) -> None:
    student = await students.find_one({"email": email.lower()})
    if not student:
        # Do not reveal whether the email exists
        return
    if student.get("is_verified"):
        return

    token = generate_url_safe_token()
    await students.update_one(
        {"_id": student["_id"]},
        {"$set": {"verification_token": token, "verification_token_expires": get_expiry(1440)}},
    )
    await send_verification_email(student["email"], student["name"], token)


async def authenticate_student(students: AsyncIOMotorCollection, email: str, password: str) -> dict:
    student = await students.find_one({"email": email.lower()})
    if not student or not verify_password(password, student["password_hash"]):
        raise CredentialsException("Incorrect email or password")
    if not student.get("is_verified", False):
        raise CredentialsException("Please verify your email before logging in")
    return student


async def authenticate_admin(admins: AsyncIOMotorCollection, email: str, password: str) -> dict:
    admin = await admins.find_one({"email": email.lower()})
    if not admin or not verify_password(password, admin["password_hash"]):
        raise CredentialsException("Incorrect email or password")
    return admin


def issue_token_pair(user_id: str, role: str) -> dict:
    return {
        "access_token": create_access_token(subject=user_id, role=role),
        "refresh_token": create_refresh_token(subject=user_id, role=role),
        "token_type": "bearer",
        "role": role,
    }


async def refresh_access_token(students, admins, refresh_token: str) -> dict:
    payload = decode_refresh_token(refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise CredentialsException("Invalid or expired refresh token")

    user_id, role = payload.get("sub"), payload.get("role")
    if not user_id or not ObjectId.is_valid(user_id):
        raise CredentialsException("Invalid refresh token subject")

    collection = students if role == "student" else admins
    user = await collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise CredentialsException("Account no longer exists")

    return {"access_token": create_access_token(subject=user_id, role=role), "token_type": "bearer"}


async def start_password_reset(students: AsyncIOMotorCollection, email: str) -> None:
    student = await students.find_one({"email": email.lower()})
    if not student:
        return  # Do not reveal whether the email exists

    token = generate_url_safe_token()
    await students.update_one(
        {"_id": student["_id"]},
        {"$set": {"password_reset_token": token, "password_reset_token_expires": get_expiry(30)}},
    )
    await send_password_reset_email(student["email"], student["name"], token)


async def complete_password_reset(students: AsyncIOMotorCollection, token: str, new_password: str) -> None:
    student = await students.find_one({"password_reset_token": token})
    if not student:
        raise BadRequestException("Invalid or already-used reset token")
    if is_expired(student.get("password_reset_token_expires")):
        raise BadRequestException("Reset token has expired. Please request a new one.")

    await students.update_one(
        {"_id": student["_id"]},
        {
            "$set": {"password_hash": hash_password(new_password), "updated_at": datetime.now(timezone.utc)},
            "$unset": {"password_reset_token": "", "password_reset_token_expires": ""},
        },
    )
