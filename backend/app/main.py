from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.bids import router as bids_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.tenders import router as tenders_router
from app.api.verify import router as verify_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Bid Compliance Verification API",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # Feature routers (keep additions sorted to minimize merge conflicts)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(bids_router, prefix="/api/v1")
    app.include_router(documents_router, prefix="/api/v1")
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(tenders_router, prefix="/api/v1")
    app.include_router(verify_router, prefix="/api/v1")

    return app


app = create_app()
