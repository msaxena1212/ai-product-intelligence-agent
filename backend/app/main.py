from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.analytics import router as analytics_router
from app.api.assistant import router as assistant_router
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    products_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    ingestion_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    analytics_router,
    prefix=settings.api_v1_prefix,
)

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