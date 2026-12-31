from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.models.entities import User
from app.schemas.verify import VerificationRunResponse, VerifyEnqueueResponse
from app.services import verify as verify_service

router = APIRouter(tags=["verification"])


@router.post(
    "/bids/{bid_id}/verify",
    response_model=VerifyEnqueueResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def verify_bid(
    bid_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    actor: User = Depends(require_roles("officer")),  # noqa: B008
) -> VerifyEnqueueResponse:
    """Queue an asynchronous verification run for a bid (officer or admin)."""
    run = verify_service.enqueue_verification_run(db, bid_id, actor=actor)
    return VerifyEnqueueResponse(run_id=run.id)


@router.get(
    "/bids/{bid_id}/runs/{run_id}",
    response_model=VerificationRunResponse,
)
def get_verification_run(
    bid_id: UUID,
    run_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> VerificationRunResponse:
    """Return status and timestamps for a verification run."""
    run = verify_service.get_verification_run(db, bid_id, run_id)
    return VerificationRunResponse.model_validate(run)
