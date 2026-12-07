"""
Authentication endpoints: student register/login, admin login, email
verification, password reset, and token refresh.
"""
from fastapi import APIRouter, status

from app.database import admins_collection, students_collection
from app.models.admin import AdminLoginRequest
from app.models.student import StudentLoginRequest, StudentRegisterRequest, StudentResponse
from app.models.token import (
    EmailVerificationRequest,
    ForgotPasswordRequest,
    MessageResponse,
    RefreshTokenRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: StudentRegisterRequest):
    student = await auth_service.register_student(students_collection(), payload)
    return StudentResponse.from_mongo(student)


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(payload: EmailVerificationRequest):
    await auth_service.verify_student_email(students_collection(), payload.token)
    return MessageResponse(message="Email verified successfully. You can now log in.")


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(payload: ResendVerificationRequest):
    await auth_service.resend_verification(students_collection(), payload.email)
    return MessageResponse(message="If an account exists with this email, a verification link has been sent.")


@router.post("/login", response_model=TokenResponse)
async def login_student(payload: StudentLoginRequest):
    student = await auth_service.authenticate_student(students_collection(), payload.email, payload.password)
    tokens = auth_service.issue_token_pair(str(student["_id"]), "student")
    return TokenResponse(**tokens)


@router.post("/admin/login", response_model=TokenResponse)
async def login_admin(payload: AdminLoginRequest):
    admin = await auth_service.authenticate_admin(admins_collection(), payload.email, payload.password)
    tokens = auth_service.issue_token_pair(str(admin["_id"]), "admin")
    return TokenResponse(**tokens)


@router.post("/refresh")
async def refresh_token(payload: RefreshTokenRequest):
    result = await auth_service.refresh_access_token(
        students_collection(), admins_collection(), payload.refresh_token
    )
    return result


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(payload: ForgotPasswordRequest):
    await auth_service.start_password_reset(students_collection(), payload.email)
    return MessageResponse(message="If an account exists with this email, a password reset link has been sent.")


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(payload: ResetPasswordRequest):
    await auth_service.complete_password_reset(students_collection(), payload.token, payload.new_password)
    return MessageResponse(message="Password has been reset successfully. You can now log in.")
