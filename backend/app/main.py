"""
FastAPI application entrypoint. Wires up CORS, DB lifecycle, exception
handlers, and routers.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core.exceptions import register_exception_handlers
from app.database import close_mongo_connection, connect_to_mongo
from app.routers import admin_management, auth, chatbot, notifications, scraper_admin, schemes, search, students
from app.services.scheduler_service import shutdown_scheduler, start_scheduler

logging.basicConfig(level=logging.INFO if not settings.DEBUG else logging.DEBUG)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_to_mongo()
    start_scheduler()
    yield
    shutdown_scheduler()
    await close_mongo_connection()


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Based Student Government Scheme Eligibility and Recommendation Portal — API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(auth.router)
app.include_router(students.router)
app.include_router(schemes.router)
app.include_router(scraper_admin.router)
app.include_router(search.router)
app.include_router(chatbot.router)
app.include_router(admin_management.router)
app.include_router(notifications.router)


@app.get("/", tags=["Health"])
async def root():
    return {"success": True, "message": f"{settings.APP_NAME} API is running", "environment": settings.ENVIRONMENT}


@app.get("/health", tags=["Health"])
async def health_check():
    return {"success": True, "status": "healthy"}
