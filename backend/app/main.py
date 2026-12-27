from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.analytics import router as analytics_router
from app.api.assistant import router as assistant_router
from app.api.auth import protect_changes, router as auth_router
from app.api.ingestion import router as ingestion_router
from app.api.products import router as products_router
from app.config.settings import get_settings
from app.database.health import check_database_connection


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Backend API for the AI Product Intelligence Agent. "
        "Provides product intelligence, analytics ingestion, "
        "insights, experimentation, and product recommendations."
    ),
)

allowed_origins = {settings.frontend_url.rstrip("/")}
if "http://localhost:3000" in allowed_origins:
    allowed_origins.add("http://127.0.0.1:3000")


@app.middleware("http")
async def reject_other_sites(request: Request, call_next):
    """Stop other websites from making changes with a signed-in browser."""
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin
        and origin not in allowed_origins
        and origin != str(request.base_url).rstrip("/")  # the /docs page
    ):
        return JSONResponse({"detail": "Requests from this site aren't allowed."}, 403)
    return await call_next(request)


# Added last, so it also covers the responses above.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    auth_router,
    prefix=settings.api_v1_prefix,
)

for router in (
    products_router,
    ingestion_router,
    analytics_router,
):
    app.include_router(
        router,
        prefix=settings.api_v1_prefix,
        dependencies=[Depends(protect_changes)],
    )

# Asking a question is a POST, but changes nothing. It has its own limit.
app.include_router(
    assistant_router,
    prefix=settings.api_v1_prefix,
)


@app.get("/health", tags=["Health"])
async def health_check():
    database_connected = check_database_connection()

    return {
        "status": "healthy" if database_connected else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "connected" if database_connected else "disconnected",
    }