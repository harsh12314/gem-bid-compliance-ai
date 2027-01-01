"""Verification run creation, conflict protection, and Celery dispatch service."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.logging import get_logger
from app.models.entities import (
    AuditLog,
    Bid,
    Check,
    Tender,
    TenderClause,
    User,
    VerificationRun,
)
from app.schemas.verify import CheckExplanationResponse, CheckResultResponse, EvidenceItemResponse

logger = get_logger(__name__)

VerifyDispatcher = Callable[[UUID, UUID, UUID], None]


def dispatch_verify_bid(run_id: UUID, bid_id: UUID, actor_id: UUID) -> None:
    """Enqueue verify_bid_task on Redis via Celery."""
    from worker.tasks import verify_bid_task

    verify_bid_task.delay(str(run_id), str(bid_id), str(actor_id))


def get_verify_dispatcher() -> VerifyDispatcher:
    """FastAPI dependency returning the Celery dispatcher (overridable in tests)."""
    return dispatch_verify_bid


def start_verification_run(
    db: Session,
    bid_id: UUID,
    actor: User,
    dispatcher: VerifyDispatcher,
) -> VerificationRun:
    """Create a queued verification run and enqueue the background job.

    Returns 409 Conflict if a run is already queued or running for the bid.
    """
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise AppError("not_found", "Bid not found", status_code=status.HTTP_404_NOT_FOUND)

    active = db.scalar(
        select(VerificationRun).where(
            VerificationRun.bid_id == bid_id,
            VerificationRun.status.in_(("queued", "running")),
        )
    )
    if active is not None:
        raise AppError(
            "conflict",
            "A verification run is already in progress for this bid",
            status_code=status.HTTP_409_CONFLICT,
            details={"run_id": str(active.id)},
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
            action="verification.queued",
            entity_type="verification_run",
            entity_id=run.id,
            details={"bid_id": str(bid.id), "rule_version": rule_version},
        )
    )
    db.commit()
    db.refresh(run)

    try:
        dispatcher(run.id, bid.id, actor.id)
    except Exception as exc:
        logger.exception("Failed to enqueue verification run_id=%s", run.id)
        run.status = "failed"
        run.finished_at = datetime.now(UTC)
        db.add(
            AuditLog(
                actor_id=actor.id,
                action="verification.enqueue_failed",
                entity_type="verification_run",
                entity_id=run.id,
                details={"bid_id": str(bid.id), "error_type": type(exc).__name__},
            )
        )
        db.commit()
        raise AppError(
            "internal_error",
            "Background queue is unavailable. Please ensure Redis and the worker are running.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    logger.info("Queued verification run_id=%s bid_id=%s", run.id, bid.id)
    return run


def get_verification_run(db: Session, bid_id: UUID, run_id: UUID) -> VerificationRun:
    """Return a verification run belonging to the given bid or raise 404."""
    run = db.get(VerificationRun, run_id)
    if run is None or run.bid_id != bid_id:
        raise AppError(
            "not_found",
            "Verification run not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return run


def list_bid_checks(
    db: Session,
    bid_id: UUID,
    run_id: UUID | None = None,
) -> list[CheckResultResponse]:
    """Return check results for a specific run (or latest run) matching check_result.schema."""
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise AppError("not_found", "Bid not found", status_code=status.HTTP_404_NOT_FOUND)

    target_run_id = run_id
    if target_run_id is None:
        latest_run = db.scalar(
            select(VerificationRun)
            .where(VerificationRun.bid_id == bid_id)
            .order_by(desc(VerificationRun.started_at), desc(VerificationRun.id))
        )
        if latest_run is None:
            return []
        target_run_id = latest_run.id
    else:
        get_verification_run(db, bid_id, target_run_id)

    checks = list(
        db.scalars(select(Check).where(Check.run_id == target_run_id).order_by(Check.rule_id))
    )
    return [
        CheckResultResponse(
            check_id=c.id,
            run_id=c.run_id,
            bid_id=c.bid_id,
            rule_id=c.rule_id,
            rule_version=c.rule_version,
            severity=c.severity,  # type: ignore[arg-type]
            result=c.result,  # type: ignore[arg-type]
            resolved_result=c.resolved_result,  # type: ignore[arg-type]
            reason=c.reason,
            evidence=[EvidenceItemResponse.model_validate(item) for item in (c.evidence or [])],
        )
        for c in checks
    ]


def get_check_explanation(db: Session, check_id: UUID) -> CheckExplanationResponse:
    """Return a check's reason, evidence trail, and matching tender clause text."""
    check = db.get(Check, check_id)
    if check is None:
        raise AppError("not_found", "Check not found", status_code=status.HTTP_404_NOT_FOUND)

    evidence = [EvidenceItemResponse.model_validate(item) for item in (check.evidence or [])]
    clause_ref = next(
        (
            item.clause_ref
            for item in evidence
            if item.source == "tender_clause" and item.clause_ref
        ),
        None,
    )
    clause_text: str | None = None

    if clause_ref is not None:
        bid = db.get(Bid, check.bid_id)
        if bid is not None:
            clause = db.scalar(
                select(TenderClause).where(
                    TenderClause.tender_id == bid.tender_id,
                    TenderClause.clause_ref == clause_ref,
                )
            )
            if clause is not None:
                clause_text = clause.text

    return CheckExplanationResponse(
        check_id=check.id,
        bid_id=check.bid_id,
        rule_id=check.rule_id,
        rule_version=check.rule_version,
        severity=check.severity,  # type: ignore[arg-type]
        result=check.result,  # type: ignore[arg-type]
        resolved_result=check.resolved_result,  # type: ignore[arg-type]
        reason=check.reason,
        evidence=evidence,
        clause_ref=clause_ref,
        clause_text=clause_text,
    )
