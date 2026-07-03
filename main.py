"""
Application entrypoint.

Run locally with:
    uvicorn app.main:app --reload

This module wires together configuration, database, and routers. As
the project grows (flights, bookings, etc.), new routers are included
here following the same pattern as `auth_router`.
"""

from fastapi import FastAPI

from app.config import settings
from app.database import Base, engine
from app.routers import auth as auth_router
from app.routers import bookings as bookings_router
from app.routers import flights as flights_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="A production-style flight reservation backend built with "
    "FastAPI, SQLAlchemy, PostgreSQL, and JWT authentication.",
    version="0.1.0",
)


@app.on_event("startup")
def on_startup() -> None:
    """
    Create database tables on startup if they don't already exist.

    NOTE: `create_all` is convenient for early-stage/local development
    but is NOT a substitute for real migrations. As this project grows,
    replace this with Alembic migrations (`alembic upgrade head`) run
    as a separate deploy step, and remove this call.
    """
    Base.metadata.create_all(bind=engine)


# Mount routers under the versioned API prefix (e.g. /api/v1/auth/...).
# Future routers (bookings, etc.) will be included the same way.
app.include_router(auth_router.router, prefix=settings.API_V1_PREFIX)
app.include_router(flights_router.router, prefix=settings.API_V1_PREFIX)
app.include_router(bookings_router.router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["Health"], summary="Liveness/health check")
def health_check() -> dict[str, str]:
    """Simple health check endpoint for load balancers / uptime monitors."""
    return {"status": "ok", "environment": settings.ENVIRONMENT}
