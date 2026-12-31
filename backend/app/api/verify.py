from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.models.entities import User
from app.schemas.verify import (
    CheckExplanationResponse,
    CheckResultResponse,
    VerificationRunResponse,
    VerifyEnqueueResponse,
)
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


@router.get(
    "/bids/{bid_id}/checks",
    response_model=list[CheckResultResponse],
)
def list_bid_checks(
    bid_id: UUID,
    run_id: UUID | None = Query(default=None),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[CheckResultResponse]:
    """Return check results conforming to docs/contracts/check_result.schema.json."""
    return verify_service.list_bid_checks(db, bid_id, run_id=run_id)


@router.get(
    "/checks/{check_id}/explanation",
    response_model=CheckExplanationResponse,
)
def get_check_explanation(
    check_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> CheckExplanationResponse:
    """Return plain-language reason, evidence trail, and matching tender clause for a check."""
    return verify_service.get_check_explanation(db, check_id)
