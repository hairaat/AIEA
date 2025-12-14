"""Version 1 API routers."""

from fastapi import APIRouter

from .routes import router as core_router
from .routes_auth import router as auth_router
from .routes_emails import router as email_router
from .routes_ingestion import router as ingestion_router
from .routes_sync_schedule import router as sync_schedule_router
from .routes_gmail import router as gmail_router
from .routes_threads import router as threads_router
from .routes_me import router as me_router
from .routes_admin import router as admin_router

router = APIRouter()
router.include_router(core_router)
router.include_router(auth_router)
router.include_router(email_router, prefix="/emails")
router.include_router(ingestion_router)
router.include_router(gmail_router)
router.include_router(sync_schedule_router)
router.include_router(threads_router)
router.include_router(me_router)
router.include_router(admin_router)

__all__ = ["router"]
