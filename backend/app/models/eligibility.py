"""
Response schemas for the Eligibility Engine.
"""
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel

from app.models.scheme import SchemeResponse


class EligibilityStatus(str, Enum):
    eligible = "Eligible"
    partially_eligible = "Partially Eligible"
    not_eligible = "Not Eligible"


class EligibilityReason(BaseModel):
    criterion: str          # e.g. "income", "category", "age"
    passed: bool
    detail: str             # human-readable explanation
    weight: float            # contribution to the score, for transparency


class EligibilityResult(BaseModel):
    scheme_id: str
    scheme_title: str
    status: EligibilityStatus
    score: float  # 0-100
    reasons: List[EligibilityReason]
    scheme: Optional[SchemeResponse] = None
