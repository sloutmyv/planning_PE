"""Planning PE — Point d'entrée FastAPI."""
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
from pathlib import Path

import redis.asyncio as aioredis
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.exceptions import AppError
from app.core.middleware import AdminGuardMiddleware
from app.routers.admin import router as admin_router
from app.routers.assignments import router as assignments_router
from app.routers.auth import router as auth_router
from app.routers.base_vie import router as base_vie_router
from app.routers.export import router as export_router
from app.routers.planning import router as planning_router
from app.routers.suivi import router as suivi_router
from app.routers.transport import router as transport_router
from app.services.transport_scheduler import transport_scheduler_loop

APP_VERSION = "0.1.0"
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    stop_event = asyncio.Event()
    scheduler_task: asyncio.Task[None] | None = None
    if settings.TRANSPORT_SCHEDULER_ENABLED and "PYTEST_CURRENT_TEST" not in os.environ:
        scheduler_task = asyncio.create_task(transport_scheduler_loop(stop_event))
    try:
        yield
    finally:
        if scheduler_task is not None:
            stop_event.set()
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="Planning PE", version=APP_VERSION, lifespan=lifespan)

# AdminGuardMiddleware ajouté avant CORSMiddleware afin que CORS reste externe
# et pose ses headers même sur les réponses 401/403 du guard.
app.add_middleware(AdminGuardMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "code": exc.code,
            "field": exc.field,
            "context": exc.context or {},
        },
    )


app.include_router(auth_router, prefix="/api/v1/auth")
app.include_router(admin_router, prefix="/api/v1/admin")
app.include_router(planning_router, prefix="/api/v1/planning")
app.include_router(assignments_router, prefix="/api/v1/assignments")
app.include_router(suivi_router, prefix="/api/v1/suivi")
app.include_router(export_router, prefix="/api/v1/export")
app.include_router(transport_router, prefix="/api/v1/transport")
app.include_router(base_vie_router, prefix="/api/v1/base-vie")


@app.get("/api/v1/health")
async def health():
    db_status = "disconnected"
    redis_status = "disconnected"

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        db_status = "disconnected"

    client = None
    try:
        client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        if await client.ping():
            redis_status = "connected"
    except Exception:
        redis_status = "disconnected"
    finally:
        if client is not None:
            await client.aclose()

    if db_status == "connected" and redis_status == "connected":
        return {"status": "ok", "db": db_status, "redis": redis_status}

    return JSONResponse(
        status_code=503,
        content={"status": "degraded", "db": db_status, "redis": redis_status},
    )


@app.get("/api/v1/hello")
async def hello() -> dict[str, str]:
    return {"message": "Hello World", "app": "Planning PE", "version": APP_VERSION}


# Frontend React buildé, servi par le même conteneur (fallback SPA sur index.html)
if STATIC_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")
