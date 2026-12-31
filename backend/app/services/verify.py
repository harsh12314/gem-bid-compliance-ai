from collections.abc import Callable
from uuid import UUID

from fastapi import status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import (
    AuditLog,
    Bid,
    Check,
    Tender,
    TenderClause,
    User,
    VerificationRun,
)
from app.schemas.verify import CheckExplanationResponse, CheckResultResponse, EvidenceItem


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


def _to_check_response(check: Check) -> CheckResultResponse:
    evidence = [EvidenceItem.model_validate(item) for item in (check.evidence or [])]
    return CheckResultResponse(
        check_id=check.id,
        run_id=check.run_id,
        bid_id=check.bid_id,
        rule_id=check.rule_id,
        rule_version=check.rule_version,
        severity=check.severity,  # type: ignore[arg-type]
        result=check.result,  # type: ignore[arg-type]
        resolved_result=check.resolved_result,  # type: ignore[arg-type]
        reason=check.reason,
        evidence=evidence,
    )


def list_bid_checks(
    db: Session,
    bid_id: UUID,
    run_id: UUID | None = None,
) -> list[CheckResultResponse]:
    """Return check results for the specified run (or latest run for the bid)."""
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise AppError("not_found", "Bid not found", status_code=status.HTTP_404_NOT_FOUND)

    target_run_id = run_id
    if target_run_id is None:
        latest_run = db.scalar(
            select(VerificationRun)
            .where(VerificationRun.bid_id == bid.id)
            .order_by(desc(VerificationRun.started_at), desc(VerificationRun.id))
            .limit(1)
        )
        if latest_run is None:
            return []
        target_run_id = latest_run.id
    else:
        get_verification_run(db, bid_id, target_run_id)

    checks = list(
        db.scalars(select(Check).where(Check.run_id == target_run_id).order_by(Check.rule_id))
    )
    return [_to_check_response(c) for c in checks]


def get_check_explanation(db: Session, check_id: UUID) -> CheckExplanationResponse:
    """Return the check's plain-language reason, evidence, and matching tender clause text."""
    check = db.get(Check, check_id)
    if check is None:
        raise AppError("not_found", "Check not found", status_code=status.HTTP_404_NOT_FOUND)

    evidence = [EvidenceItem.model_validate(item) for item in (check.evidence or [])]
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

    simulated_used = any(item.source == "registry_simulated" for item in evidence)
    return CheckExplanationResponse(
        check_id=check.id,
        rule_id=check.rule_id,
        rule_version=check.rule_version,
        severity=check.severity,  # type: ignore[arg-type]
        result=check.result,  # type: ignore[arg-type]
        resolved_result=check.resolved_result,  # type: ignore[arg-type]
        reason=check.reason,
        evidence=evidence,
        clause_ref=clause_ref,
        clause_text=clause_text,
        simulated_registry_used=simulated_used,
    )
