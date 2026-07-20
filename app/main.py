"""FastAPI application entry point.

Wires CORS, routers, a health check, and (for local SQLite dev convenience)
creates tables on startup when using SQLite so you can run without Alembic.
For Postgres, use Alembic migrations instead.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    analytics,
    auth,
    chat,
    export,
    plans,
    routines,
    tasks,
)
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="PlanPilot API",
    version="0.1.0",
    description="AI-powered daily planner & tracker backend.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _create_tables_for_sqlite() -> None:
    """Auto-create tables for zero-setup SQLite development.

    In production (Postgres) this is a no-op; run Alembic migrations instead.
    """
    if settings.use_sqlite:
        # Ensure all models are imported so metadata is populated.
        import app.models  # noqa: F401

        Base.metadata.create_all(bind=engine)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, object]:
    """Simple health check that also reports whether Gemini is live-configured."""
    return {
        "status": "ok",
        "gemini": "live" if settings.gemini_enabled else "mock",
        "database": "sqlite" if settings.use_sqlite else "postgres",
    }


app.include_router(auth.router)
app.include_router(plans.router)
app.include_router(tasks.router)
app.include_router(analytics.router)
app.include_router(chat.router)
app.include_router(routines.router)
app.include_router(export.router)
