"""
Pydantic schemas for the Students collection: registration, login, profile
create/update, and the DB-facing / API-facing response models.

Field list per Module 2 spec:
name, email, password, age, gender, state, district, category, income,
college, university, course, year, cgpa, disability status, minority status.
"""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class GenderEnum(str, Enum):
    male = "male"
    female = "female"
    other = "other"


class CategoryEnum(str, Enum):
    general = "General"
    obc = "OBC"
    sc = "SC"
    st = "ST"
    ews = "EWS"


class YearEnum(str, Enum):
    first = "1st Year"
    second = "2nd Year"
    third = "3rd Year"
    fourth = "4th Year"
    postgrad = "Postgraduate"
    other = "Other"


# ---- Auth-related ------------------------------------------------------------

class StudentRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        if not any(c.isalpha() for c in v):
            raise ValueError("Password must contain at least one letter")
        return v


class StudentLoginRequest(BaseModel):
    email: EmailStr
    password: str


# ---- Profile -------------------------------------------------------------

class StudentProfileBase(BaseModel):
    age: int = Field(..., ge=15, le=100)
    gender: GenderEnum
    state: str = Field(..., min_length=2, max_length=100)
    district: str = Field(..., min_length=2, max_length=100)
    category: CategoryEnum
    income: float = Field(..., ge=0, description="Annual family income in INR")
    college: str = Field(..., min_length=2, max_length=200)
    university: str = Field(..., min_length=2, max_length=200)
    course: str = Field(..., min_length=2, max_length=150)
    year: YearEnum
    cgpa: float = Field(..., ge=0, le=10)
    disability_status: bool = False
    minority_status: bool = False


class StudentProfileCreateRequest(StudentProfileBase):
    pass


class StudentProfileUpdateRequest(BaseModel):
    """All fields optional so partial updates (PATCH-style) are supported."""
    age: Optional[int] = Field(None, ge=15, le=100)
    gender: Optional[GenderEnum] = None
    state: Optional[str] = Field(None, min_length=2, max_length=100)
    district: Optional[str] = Field(None, min_length=2, max_length=100)
    category: Optional[CategoryEnum] = None
    income: Optional[float] = Field(None, ge=0)
    college: Optional[str] = Field(None, min_length=2, max_length=200)
    university: Optional[str] = Field(None, min_length=2, max_length=200)
    course: Optional[str] = Field(None, min_length=2, max_length=150)
    year: Optional[YearEnum] = None
    cgpa: Optional[float] = Field(None, ge=0, le=10)
    disability_status: Optional[bool] = None
    minority_status: Optional[bool] = None


class StudentResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    is_verified: bool
    profile_completed: bool
    age: Optional[int] = None
    gender: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    category: Optional[str] = None
    income: Optional[float] = None
    college: Optional[str] = None
    university: Optional[str] = None
    course: Optional[str] = None
    year: Optional[str] = None
    cgpa: Optional[float] = None
    disability_status: Optional[bool] = None
    minority_status: Optional[bool] = None
    created_at: datetime

    @staticmethod
    def from_mongo(doc: dict) -> "StudentResponse":
        profile = doc.get("profile") or {}
        return StudentResponse(
            id=str(doc["_id"]),
            name=doc["name"],
            email=doc["email"],
            is_verified=doc.get("is_verified", False),
            profile_completed=doc.get("profile_completed", False),
            age=profile.get("age"),
            gender=profile.get("gender"),
            state=profile.get("state"),
            district=profile.get("district"),
            category=profile.get("category"),
            income=profile.get("income"),
            college=profile.get("college"),
            university=profile.get("university"),
            course=profile.get("course"),
            year=profile.get("year"),
            cgpa=profile.get("cgpa"),
            disability_status=profile.get("disability_status"),
            minority_status=profile.get("minority_status"),
            created_at=doc["created_at"],
        )
