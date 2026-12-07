"""
Semantic search and personalized recommendation endpoints.
"""
from fastapi import APIRouter, Depends

from app.core.deps import get_current_admin, get_current_student
from app.core.exceptions import BadRequestException
from app.database import schemes_collection
from app.models.scheme import SchemeResponse
from app.models.search import (
    PersonalizedSearchRequest,
    PersonalizedSearchResponse,
    RankedSchemeResult,
    SemanticSearchRequest,
    SemanticSearchResponse,
    SemanticSearchResult,
)
from app.services import semantic_search_service

router = APIRouter(prefix="/api/search", tags=["Search"])


@router.post("/semantic", response_model=SemanticSearchResponse)
async def semantic_search_endpoint(payload: SemanticSearchRequest):
    """Public natural-language search — pure semantic similarity ranking, no personalization."""
    result = await semantic_search_service.semantic_search(payload.query, schemes_collection(), top_k=payload.top_k)
    return SemanticSearchResponse(
        query=payload.query,
        using_fallback_encoder=result["using_fallback_encoder"],
        results=[
            SemanticSearchResult(
                scheme=SchemeResponse.from_mongo(item["scheme_doc"]),
                semantic_score=round(item["semantic_score"], 4),
            )
            for item in result["results"]
        ],
    )


@router.post("/personalized", response_model=PersonalizedSearchResponse)
async def personalized_search_endpoint(
    payload: PersonalizedSearchRequest, current_student: dict = Depends(get_current_student)
):
    """
    'Recommended for you' — combines eligibility + semantic relevance (if a
    query is given) + deadline urgency + benefit amount + preferences.
    """
    if not current_student.get("profile_completed"):
        raise BadRequestException("Please complete your profile before requesting personalized recommendations")

    weight_overrides = {
        "eligibility": payload.weight_eligibility,
        "semantic": payload.weight_semantic,
        "deadline_urgency": payload.weight_deadline_urgency,
        "benefit_amount": payload.weight_benefit_amount,
        "preference_match": payload.weight_preference_match,
    }

    result = await semantic_search_service.personalized_rank(
        schemes_collection(),
        current_student,
        query=payload.query,
        top_k=payload.top_k,
        preferences=payload.preferences,
        weight_overrides=weight_overrides,
    )

    return PersonalizedSearchResponse(
        query=payload.query,
        using_fallback_encoder=result["using_fallback_encoder"],
        weights_used=result["weights_used"],
        results=[
            RankedSchemeResult(
                scheme=SchemeResponse.from_mongo(item["scheme_doc"]),
                final_score=item["final_score"],
                eligibility_score=item["eligibility_score"],
                eligibility_status=item["eligibility_status"],
                semantic_score=item["semantic_score"],
                deadline_urgency_score=item["deadline_urgency_score"],
                benefit_score=item["benefit_score"],
                preference_score=item["preference_score"],
            )
            for item in result["results"]
        ],
    )


@router.post("/reindex")
async def trigger_reindex(admin: dict = Depends(get_current_admin)):
    """Admin-only: rebuild the FAISS semantic index from all active schemes."""
    result = await semantic_search_service.reindex_all_schemes(schemes_collection())
    return {"success": True, **result}
