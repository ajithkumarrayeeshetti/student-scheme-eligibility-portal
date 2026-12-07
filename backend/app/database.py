"""
Motor (async MongoDB) client singleton and collection accessors.
Import `get_database()` or the named collection helpers in routers/services.
"""
import logging

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import settings

logger = logging.getLogger(__name__)


class MongoManager:
    client: AsyncIOMotorClient = None
    db: AsyncIOMotorDatabase = None


mongo_manager = MongoManager()


async def connect_to_mongo() -> None:
    logger.info("Connecting to MongoDB Atlas...")
    mongo_manager.client = AsyncIOMotorClient(settings.MONGO_URI)
    mongo_manager.db = mongo_manager.client[settings.MONGO_DB_NAME]
    # Fail fast if the connection string / cluster is unreachable
    await mongo_manager.client.admin.command("ping")
    await create_indexes()
    logger.info("MongoDB connection established: %s", settings.MONGO_DB_NAME)


async def close_mongo_connection() -> None:
    if mongo_manager.client:
        mongo_manager.client.close()
        logger.info("MongoDB connection closed.")


def get_database() -> AsyncIOMotorDatabase:
    return mongo_manager.db


async def create_indexes() -> None:
    db = mongo_manager.db
    await db["students"].create_index("email", unique=True)
    await db["admins"].create_index("email", unique=True)
    await db["students"].create_index("verification_token")
    await db["students"].create_index("password_reset_token")
    await db["government_schemes"].create_index([("title", "text"), ("description", "text")])
    await db["government_schemes"].create_index("is_active")
    await db["government_schemes"].create_index("deadline")
    await db["government_schemes"].create_index("scheme_type")
    await db["government_schemes"].create_index("dedupe_key", unique=True, sparse=True)
    await db["government_schemes"].create_index("verified")
    await db["scraper_logs"].create_index("source")
    await db["scraper_logs"].create_index("started_at")
    await db["chat_history"].create_index("student_id", unique=True)
    await db["notifications"].create_index("student_id")
    await db["notifications"].create_index("dedupe_key", unique=True, sparse=True)


# Convenience collection accessors -------------------------------------------------

def students_collection():
    return get_database()["students"]


def admins_collection():
    return get_database()["admins"]


def schemes_collection():
    return get_database()["government_schemes"]


def scraper_logs_collection():
    return get_database()["scraper_logs"]


def chat_history_collection():
    return get_database()["chat_history"]


def notifications_collection():
    return get_database()["notifications"]
