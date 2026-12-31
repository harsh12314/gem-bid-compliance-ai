from collections.abc import Callable
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import AuditLog, Bid, Tender, User, VerificationRun


def _default_enqueue_verify(run_id: UUID, actor_id: UUID) -> None:
    from worker.tasks import verify_bid_task

    verify_bid_task.delay(str(run_id), actor_id=str(actor_id))


def enqueue_verification_run(
    db: Session,
    bid_id: UUID,
    *,
    actor: User,
    enqueue_fn: Callable[[UUID, UUID], None] | None = None,
) -> VerificationRun:
    """Create a queued verification_runs row and dispatch verify_bid_task.

    Returns 409 conflict if a run for this bid is already queued or running.
    """
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise AppError("not_found", "Bid not found", status_code=status.HTTP_404_NOT_FOUND)

    active = db.scalar(
        select(VerificationRun).where(
            VerificationRun.bid_id == bid.id,
            VerificationRun.status.in_(("queued", "running")),
        )
    )
    if active is not None:
        raise AppError(
            "conflict",
            "A verification run is already in progress for this bid",
            status_code=status.HTTP_409_CONFLICT,
            details={"run_id": str(active.id), "status": active.status},
        )

    tender = db.get(Tender, bid.tender_id)
    rule_version = tender.current_rule_version if tender is not None else 1

    run = VerificationRun(
        bid_id=bid.id,
        rule_version=rule_version,
        status="queued",
    )
    db.add(run)
    db.flush()
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="verification.run_queued",
            entity_type="verification_run",
            entity_id=run.id,
            details={"bid_id": str(bid.id), "rule_version": rule_version},
        )
    )
    db.commit()
    db.refresh(run)

    dispatcher = enqueue_fn if enqueue_fn is not None else _default_enqueue_verify
    dispatcher(run.id, actor.id)
    return run


def get_verification_run(db: Session, bid_id: UUID, run_id: UUID) -> VerificationRun:
    """Return a verification run belonging to the given bid."""
    run = db.get(VerificationRun, run_id)
    if run is None or run.bid_id != bid_id:
        raise AppError(
            "not_found",
            "Verification run not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return run
