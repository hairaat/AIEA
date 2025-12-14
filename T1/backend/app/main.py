from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api.v1 import router as api_router
from app.core.config import settings
from app.core.logging_config import RequestIdMiddleware, setup_logging
from app.services.autosync_scheduler import AutosyncScheduler


scheduler = AutosyncScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.AUTOSYNC_ENABLED:
        await scheduler.start()
    try:
        yield
    finally:
        if settings.AUTOSYNC_ENABLED:
            await scheduler.stop()


def create_application() -> FastAPI:
    setup_logging()

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    @app.get("/", include_in_schema=False)
    def read_root() -> dict[str, str]:
        return {"message": "Welcome to the AI Inbox Ops Manager backend"}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.add_middleware(RequestIdMiddleware)
    app.include_router(api_router, prefix="/api/v1")

    return app


app = create_application()
