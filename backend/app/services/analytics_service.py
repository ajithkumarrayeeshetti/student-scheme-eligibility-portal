"""
Aggregation queries backing the admin analytics dashboard: overview counts,
students by state/category, monthly registration trend, and most-viewed
schemes. Each function returns plain lists/dicts shaped directly for
Chart.js consumption on the frontend (labels + values), rather than raw
Mongo aggregation output.
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from motor.motor_asyncio import AsyncIOMotorDatabase


async def get_overview_stats(db: AsyncIOMotorDatabase) -> Dict:
    students = db["students"]
    schemes = db["government_schemes"]
    scraper_logs = db["scraper_logs"]

    total_students = await students.count_documents({})
    verified_students = await students.count_documents({"is_verified": True})
    total_schemes = await schemes.count_documents({})
    active_schemes = await schemes.count_documents({"is_active": True})
    pending_verification = await schemes.count_documents({"verified": False})

    last_scraper_log = await scraper_logs.find_one(sort=[("started_at", -1)])

    return {
        "total_students": total_students,
        "verified_students": verified_students,
        "total_schemes": total_schemes,
        "active_schemes": active_schemes,
        "pending_verification": pending_verification,
        "last_scraper_run": last_scraper_log.get("started_at") if last_scraper_log else None,
        "last_scraper_status": last_scraper_log.get("status") if last_scraper_log else None,
    }


async def get_students_by_state(db: AsyncIOMotorDatabase) -> List[Dict]:
    pipeline = [
        {"$match": {"profile.state": {"$exists": True, "$ne": None}}},
        {"$group": {"_id": "$profile.state", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    results = [doc async for doc in db["students"].aggregate(pipeline)]
    return [{"label": r["_id"], "count": r["count"]} for r in results]


async def get_students_by_category(db: AsyncIOMotorDatabase) -> List[Dict]:
    pipeline = [
        {"$match": {"profile.category": {"$exists": True, "$ne": None}}},
        {"$group": {"_id": "$profile.category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    results = [doc async for doc in db["students"].aggregate(pipeline)]
    return [{"label": r["_id"], "count": r["count"]} for r in results]


async def get_monthly_registrations(db: AsyncIOMotorDatabase, months: int = 6) -> List[Dict]:
    now = datetime.now(timezone.utc)
    since = (now.replace(day=1) - timedelta(days=30 * months)).replace(day=1)

    pipeline = [
        {"$match": {"created_at": {"$gte": since}}},
        {
            "$group": {
                "_id": {"year": {"$year": "$created_at"}, "month": {"$month": "$created_at"}},
                "count": {"$sum": 1},
            }
        },
        {"$sort": {"_id.year": 1, "_id.month": 1}},
    ]
    results = [doc async for doc in db["students"].aggregate(pipeline)]

    month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return [
        {"label": f"{month_names[r['_id']['month']]} {r['_id']['year']}", "count": r["count"]} for r in results
    ]


async def get_most_viewed_schemes(db: AsyncIOMotorDatabase, limit: int = 10) -> List[Dict]:
    cursor = (
        db["government_schemes"]
        .find({"is_active": True}, {"title": 1, "view_count": 1})
        .sort("view_count", -1)
        .limit(limit)
    )
    results = [doc async for doc in cursor]
    return [{"label": r["title"], "count": r.get("view_count", 0)} for r in results]
