from __future__ import annotations

from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app import database as db_module
from app.routers import alerts, auth, buses, cameras, dashboard, events, jobs, settings as settings_router
from app.seed import ensure_bootstrap_users_and_settings, seed_demo_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.data_path.mkdir(parents=True, exist_ok=True)
    settings.uploads_path.mkdir(parents=True, exist_ok=True)
    settings.evidence_path.mkdir(parents=True, exist_ok=True)
    settings.samples_path.mkdir(parents=True, exist_ok=True)
    settings.models_path.mkdir(parents=True, exist_ok=True)

    db_module.Base.metadata.create_all(bind=db_module.engine)
    db = db_module.SessionLocal()
    try:
        ensure_bootstrap_users_and_settings(db)
        # Seed initial demo fleet & cameras on first boot outside automated test suites
        if settings.APP_ENV != "test":
            from app.models import Bus, Camera

            if db.query(Bus).count() == 0 and db.query(Camera).count() == 0:
                seed_demo_data(db)
    finally:
        db.close()

    yield


app = FastAPI(
    title="AI-Based College Bus Entry & Exit Monitoring API",
    version="1.0.0",
    description=(
        "Smart Campus CCTV bus detection, ByteTrack tracking, virtual-line crossing, "
        "number-plate OCR, event logging, review workflow, and rule-based alerts."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Database operation failed safely. Please retry or verify database health.",
            "error_type": exc.__class__.__name__,
        },
    )


@app.get("/evidence/{rel_path:path}", include_in_schema=False)
def serve_evidence_file(rel_path: str):
    base_dir = settings.evidence_path.resolve()
    target = (base_dir / rel_path).resolve()
    if not str(target).startswith(str(base_dir)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    return FileResponse(path=str(target))

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(buses.router)
app.include_router(cameras.router)
app.include_router(jobs.router)
app.include_router(events.router)
app.include_router(alerts.router)
app.include_router(settings_router.router)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": "campus-bus-monitoring-api",
        "campus_name": settings.CAMPUS_NAME,
    }
