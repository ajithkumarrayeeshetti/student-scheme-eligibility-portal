"""
Pydantic schemas for Admin auth (register is intentionally not exposed
publicly — admins are seeded/created by a super_admin, not self-registered).
"""
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr, Field


class AdminRoleEnum(str, Enum):
    super_admin = "super_admin"
    moderator = "moderator"


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str


class AdminCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: AdminRoleEnum = AdminRoleEnum.moderator


class AdminResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    role: str
    created_at: datetime

    @staticmethod
    def from_mongo(doc: dict) -> "AdminResponse":
        return AdminResponse(
            id=str(doc["_id"]),
            name=doc["name"],
            email=doc["email"],
            role=doc["role"],
            created_at=doc["created_at"],
        )
