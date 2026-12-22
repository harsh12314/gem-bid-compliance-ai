from fastapi import APIRouter, Response, status

from app.core.db import check_db
from app.core.redis import check_redis
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(response: Response) -> HealthResponse:
    """Report service health including PostgreSQL and Redis connectivity."""
    db_ok = check_db()
    redis_ok = check_redis()
    all_ok = db_ok and redis_ok

    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if all_ok else "degraded",
        db="ok" if db_ok else "error",
        redis="ok" if redis_ok else "error",
    )
