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
def enqueue_bid_verification(
    bid_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    dispatcher: verify_service.VerifyDispatcher = Depends(  # noqa: B008
        verify_service.get_verify_dispatcher
    ),
    actor: User = Depends(require_roles("officer")),  # noqa: B008
) -> VerifyEnqueueResponse:
    """Queue an asynchronous bid verification run (202 Accepted; 409 if already running)."""
    run = verify_service.start_verification_run(db, bid_id, actor, dispatcher)
    return VerifyEnqueueResponse(run_id=run.id, status=run.status)  # type: ignore[arg-type]


@router.get("/bids/{bid_id}/runs/{run_id}", response_model=VerificationRunResponse)
def get_verification_run_status(
    bid_id: UUID,
    run_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> VerificationRunResponse:
    """Poll the status of a queued/running/done/failed verification run."""
    run = verify_service.get_verification_run(db, bid_id, run_id)
    return VerificationRunResponse.model_validate(run)


@router.get("/bids/{bid_id}/checks", response_model=list[CheckResultResponse])
def list_bid_checks(
    bid_id: UUID,
    run_id: UUID | None = Query(default=None),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[CheckResultResponse]:
    """List compliance check results matching docs/contracts/check_result.schema.json."""
    return verify_service.list_bid_checks(db, bid_id, run_id=run_id)


@router.get("/checks/{check_id}/explanation", response_model=CheckExplanationResponse)
def get_check_explanation(
    check_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> CheckExplanationResponse:
    """Return a check's plain-language reason, evidence items, and matching tender clause."""
    return verify_service.get_check_explanation(db, check_id)
