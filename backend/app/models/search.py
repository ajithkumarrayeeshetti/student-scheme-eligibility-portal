"""
Pydantic schemas for semantic search and personalized ranking endpoints.
"""
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.scheme import SchemeResponse


class StudentPreferences(BaseModel):
    """
    Soft preferences a student can optionally supply to bias ranking beyond
    what's in their eligibility profile — e.g. "I especially care about
    fellowships" or "I want the highest-value schemes even if the deadline
    is far off". None of these gate eligibility; they only reweight ranking.
    """
    preferred_scheme_types: List[str] = Field(default_factory=list)
    preferred_states: List[str] = Field(default_factory=list)
    prioritize_deadline_urgency: bool = False
    prioritize_benefit_amount: bool = False


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    top_k: int = Field(10, ge=1, le=50)


class SemanticSearchResult(BaseModel):
    scheme: SchemeResponse
    semantic_score: float  # 0-1 cosine similarity from FAISS


class SemanticSearchResponse(BaseModel):
    query: str
    using_fallback_encoder: bool  # true if the deterministic hash fallback is active, not a real ST model
    results: List[SemanticSearchResult]


class PersonalizedSearchRequest(BaseModel):
    query: Optional[str] = Field(None, min_length=2, max_length=500)
    top_k: int = Field(10, ge=1, le=50)
    preferences: StudentPreferences = Field(default_factory=StudentPreferences)
    # Optional weight overrides (0-1 each); if omitted, sensible defaults are used.
    # They are re-normalized to sum to 1 server-side so partial overrides are safe.
    weight_eligibility: Optional[float] = Field(None, ge=0, le=1)
    weight_semantic: Optional[float] = Field(None, ge=0, le=1)
    weight_deadline_urgency: Optional[float] = Field(None, ge=0, le=1)
    weight_benefit_amount: Optional[float] = Field(None, ge=0, le=1)
    weight_preference_match: Optional[float] = Field(None, ge=0, le=1)


class RankedSchemeResult(BaseModel):
    scheme: SchemeResponse
    final_score: float
    eligibility_score: float
    eligibility_status: str
    semantic_score: float
    deadline_urgency_score: float
    benefit_score: float
    preference_score: float


class PersonalizedSearchResponse(BaseModel):
    query: Optional[str]
    using_fallback_encoder: bool
    weights_used: dict
    results: List[RankedSchemeResult]
