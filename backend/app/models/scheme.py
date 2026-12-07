"""
Pydantic schemas for the GovernmentSchemes collection: admin-facing CRUD
payloads, the eligibility-rules sub-document, and public/search-facing
response models.

eligibility_rules fields map 1:1 onto Student.profile fields so the
Eligibility Engine can compare them directly:
min_age, max_age, categories[], max_income, states[], genders[],
education_levels[], courses[], min_cgpa, disability_required,
minority_required.
"""
from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.models.student import CategoryEnum, GenderEnum, YearEnum


class SchemeTypeEnum(str, Enum):
    scholarship = "Scholarship"
    fellowship = "Fellowship"
    grant = "Grant"
    loan_subsidy = "Loan Subsidy"
    stipend = "Stipend"
    other = "Other"


class EligibilityRules(BaseModel):
    min_age: Optional[int] = Field(None, ge=0, le=100)
    max_age: Optional[int] = Field(None, ge=0, le=100)
    categories: List[CategoryEnum] = Field(default_factory=list)  # empty = all categories
    max_income: Optional[float] = Field(None, ge=0)
    states: List[str] = Field(default_factory=list)  # empty = all states; "All" also treated as all
    genders: List[GenderEnum] = Field(default_factory=list)  # empty = all genders
    education_levels: List[YearEnum] = Field(default_factory=list)  # empty = all years
    courses: List[str] = Field(default_factory=list)  # empty = all courses; substring match
    min_cgpa: Optional[float] = Field(None, ge=0, le=10)
    disability_required: bool = False
    minority_required: bool = False

    @field_validator("max_age")
    @classmethod
    def max_age_gte_min_age(cls, v, info):
        min_age = info.data.get("min_age")
        if v is not None and min_age is not None and v < min_age:
            raise ValueError("max_age must be greater than or equal to min_age")
        return v


class SchemeCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=300)
    description: str = Field(..., min_length=10)
    scheme_type: SchemeTypeEnum = SchemeTypeEnum.scholarship
    source_portal: str = Field(..., min_length=2, max_length=150)
    source_url: Optional[str] = Field(None, max_length=500)
    eligibility_rules: EligibilityRules
    benefits: str = Field(..., min_length=2)
    benefit_amount: Optional[float] = Field(None, ge=0, description="Numeric benefit amount in INR, if fixed")
    documents_required: List[str] = Field(default_factory=list)
    deadline: Optional[datetime] = None
    application_link: Optional[str] = Field(None, max_length=500)
    is_active: bool = True


class SchemeUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=300)
    description: Optional[str] = Field(None, min_length=10)
    scheme_type: Optional[SchemeTypeEnum] = None
    source_portal: Optional[str] = Field(None, min_length=2, max_length=150)
    source_url: Optional[str] = Field(None, max_length=500)
    eligibility_rules: Optional[EligibilityRules] = None
    benefits: Optional[str] = Field(None, min_length=2)
    benefit_amount: Optional[float] = Field(None, ge=0)
    documents_required: Optional[List[str]] = None
    deadline: Optional[datetime] = None
    application_link: Optional[str] = Field(None, max_length=500)
    is_active: Optional[bool] = None


class SchemeResponse(BaseModel):
    id: str
    title: str
    description: str
    scheme_type: str
    source_portal: str
    source_url: Optional[str] = None
    eligibility_rules: EligibilityRules
    benefits: str
    benefit_amount: Optional[float] = None
    documents_required: List[str] = Field(default_factory=list)
    deadline: Optional[datetime] = None
    application_link: Optional[str] = None
    is_active: bool
    verified: bool = True
    view_count: int = 0
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def from_mongo(doc: dict) -> "SchemeResponse":
        return SchemeResponse(
            id=str(doc["_id"]),
            title=doc["title"],
            description=doc["description"],
            scheme_type=doc.get("scheme_type", "Other"),
            source_portal=doc["source_portal"],
            source_url=doc.get("source_url"),
            eligibility_rules=EligibilityRules(**doc.get("eligibility_rules", {})),
            benefits=doc["benefits"],
            benefit_amount=doc.get("benefit_amount"),
            documents_required=doc.get("documents_required", []),
            deadline=doc.get("deadline"),
            application_link=doc.get("application_link"),
            is_active=doc.get("is_active", True),
            verified=doc.get("verified", True),
            view_count=doc.get("view_count", 0),
            created_at=doc["created_at"],
            updated_at=doc["updated_at"],
        )


class PaginatedSchemesResponse(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    results: List[SchemeResponse]
