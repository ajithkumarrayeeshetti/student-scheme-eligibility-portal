"""
Business logic for GovernmentSchemes CRUD and search/filtering.
"""
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorCollection

from app.core.exceptions import NotFoundException
from app.models.scheme import SchemeCreateRequest, SchemeUpdateRequest


async def create_scheme(schemes: AsyncIOMotorCollection, payload: SchemeCreateRequest, admin_id: str) -> dict:
    now = datetime.now(timezone.utc)
    doc = payload.model_dump(mode="python")
    doc.update(
        {
            "created_by": admin_id,
            "verified": True,  # admin-authored schemes are trusted immediately, unlike scraped ones
            "view_count": 0,
            "created_at": now,
            "updated_at": now,
        }
    )
    result = await schemes.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def increment_view_count(schemes: AsyncIOMotorCollection, scheme_id: str) -> None:
    if ObjectId.is_valid(scheme_id):
        await schemes.update_one({"_id": ObjectId(scheme_id)}, {"$inc": {"view_count": 1}})


async def get_scheme_by_id(schemes: AsyncIOMotorCollection, scheme_id: str) -> dict:
    if not ObjectId.is_valid(scheme_id):
        raise NotFoundException("Scheme not found")
    scheme = await schemes.find_one({"_id": ObjectId(scheme_id)})
    if not scheme:
        raise NotFoundException("Scheme not found")
    return scheme


async def update_scheme(schemes: AsyncIOMotorCollection, scheme_id: str, payload: SchemeUpdateRequest) -> dict:
    if not ObjectId.is_valid(scheme_id):
        raise NotFoundException("Scheme not found")

    changes = payload.model_dump(mode="python", exclude_unset=True, exclude_none=True)
    if changes:
        changes["updated_at"] = datetime.now(timezone.utc)
        result = await schemes.update_one({"_id": ObjectId(scheme_id)}, {"$set": changes})
        if result.matched_count == 0:
            raise NotFoundException("Scheme not found")

    return await get_scheme_by_id(schemes, scheme_id)


async def delete_scheme(schemes: AsyncIOMotorCollection, scheme_id: str) -> None:
    if not ObjectId.is_valid(scheme_id):
        raise NotFoundException("Scheme not found")
    result = await schemes.delete_one({"_id": ObjectId(scheme_id)})
    if result.deleted_count == 0:
        raise NotFoundException("Scheme not found")


def _build_search_filter(
    keyword: Optional[str],
    state: Optional[str],
    course: Optional[str],
    max_income: Optional[float],
    category: Optional[str],
    gender: Optional[str],
    scheme_type: Optional[str],
    deadline_before: Optional[datetime],
    deadline_after: Optional[datetime],
    min_benefit_amount: Optional[float],
    max_benefit_amount: Optional[float],
    is_active: Optional[bool],
) -> Dict[str, Any]:
    """
    Builds a Mongo filter. For array-type eligibility fields (states,
    categories, genders, courses), an empty array on the scheme means
    "open to everyone", so we match either an empty/absent restriction
    OR a restriction that contains the requested value.
    """
    query: Dict[str, Any] = {}

    if keyword:
        query["$or"] = [
            {"title": {"$regex": keyword, "$options": "i"}},
            {"description": {"$regex": keyword, "$options": "i"}},
        ]

    if is_active is not None:
        query["is_active"] = is_active

    if scheme_type:
        query["scheme_type"] = scheme_type

    if state:
        query["$and"] = query.get("$and", []) + [
            {
                "$or": [
                    {"eligibility_rules.states": {"$size": 0}},
                    {"eligibility_rules.states": {"$regex": f"^{state}$", "$options": "i"}},
                    {"eligibility_rules.states": {"$regex": "^all$", "$options": "i"}},
                ]
            }
        ]

    if course:
        query["$and"] = query.get("$and", []) + [
            {
                "$or": [
                    {"eligibility_rules.courses": {"$size": 0}},
                    {"eligibility_rules.courses": {"$regex": course, "$options": "i"}},
                ]
            }
        ]

    if category:
        query["$and"] = query.get("$and", []) + [
            {
                "$or": [
                    {"eligibility_rules.categories": {"$size": 0}},
                    {"eligibility_rules.categories": category},
                ]
            }
        ]

    if gender:
        query["$and"] = query.get("$and", []) + [
            {
                "$or": [
                    {"eligibility_rules.genders": {"$size": 0}},
                    {"eligibility_rules.genders": gender},
                ]
            }
        ]

    if max_income is not None:
        query["$and"] = query.get("$and", []) + [
            {
                "$or": [
                    {"eligibility_rules.max_income": None},
                    {"eligibility_rules.max_income": {"$gte": max_income}},
                ]
            }
        ]

    if deadline_before is not None:
        query["deadline"] = {**query.get("deadline", {}), "$lte": deadline_before}

    if deadline_after is not None:
        query["deadline"] = {**query.get("deadline", {}), "$gte": deadline_after}

    if min_benefit_amount is not None:
        query["benefit_amount"] = {**query.get("benefit_amount", {}), "$gte": min_benefit_amount}

    if max_benefit_amount is not None:
        query["benefit_amount"] = {**query.get("benefit_amount", {}), "$lte": max_benefit_amount}

    return query


async def search_schemes(
    schemes: AsyncIOMotorCollection,
    keyword: Optional[str] = None,
    state: Optional[str] = None,
    course: Optional[str] = None,
    max_income: Optional[float] = None,
    category: Optional[str] = None,
    gender: Optional[str] = None,
    scheme_type: Optional[str] = None,
    deadline_before: Optional[datetime] = None,
    deadline_after: Optional[datetime] = None,
    min_benefit_amount: Optional[float] = None,
    max_benefit_amount: Optional[float] = None,
    is_active: Optional[bool] = True,
    page: int = 1,
    page_size: int = 20,
) -> Dict[str, Any]:
    query = _build_search_filter(
        keyword, state, course, max_income, category, gender, scheme_type,
        deadline_before, deadline_after, min_benefit_amount, max_benefit_amount, is_active,
    )

    total = await schemes.count_documents(query)
    skip = max(page - 1, 0) * page_size

    cursor = schemes.find(query).sort("created_at", -1).skip(skip).limit(page_size)
    results = [doc async for doc in cursor]

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(math.ceil(total / page_size), 1) if page_size else 1,
        "results": results,
    }


async def list_all_schemes_for_matching(schemes: AsyncIOMotorCollection) -> List[dict]:
    """Used by the recommendation/matching flow — only active schemes."""
    cursor = schemes.find({"is_active": True})
    return [doc async for doc in cursor]
