"""FastAPI application entry point for BarabaraWatch v1.

This module sets up:
- Lifespan context manager for database initialization
- API routers under /api/v1 prefix
- Static files mount at /static
- Health check endpoint
- Root redirect to the PWA frontend
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.db import init_db
from app.routers import reports, telemetry


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager.

    Handles startup and shutdown events:
    - Startup: Initialize SQLite database schema
    """
    # Startup: Initialize database
    await init_db()
    yield
    # Shutdown: No cleanup needed for SQLite


# Create FastAPI app with lifespan
app = FastAPI(
    title="BarabaraWatch",
    description="Kenya Road & Pothole Telemetry API",
    version="0.1.0",
    lifespan=lifespan,
)

# Include API routers under /api/v1 prefix
app.include_router(telemetry.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")

# Mount static files at /static
static_dir = Path(__file__).parent.parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint.

    Returns:
        JSON object with status and version
    """
    return {
        "status": "ok",
        "version": get_settings().app_version,
    }


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    """Root endpoint redirect.

    Redirects to the PWA frontend (index.html).

    Returns:
        RedirectResponse to /static/index.html
    """
    return RedirectResponse(url="/static/index.html")
