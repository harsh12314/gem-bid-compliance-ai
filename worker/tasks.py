"""Idempotent Celery background tasks for document extraction and bid verification.

Core task logic lives in plain helper functions (`execute_document_extraction`,
`execute_bid_verification`) so unit tests can verify idempotency, retries, and
failure handling deterministically without a live Redis broker.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.logging import get_logger
from app.models.entities import (
    AuditLog,
    Bid,
    Check,
    Document,
    Extraction,
    Tender,
    TenderRuleVersion,
    User,
    VerificationRun,
)
from app.services.documents import run_document_extraction
from app.services.storage import StorageBackend, get_storage
from worker.celery_app import celery_app
from worker.rules.engine import run_rule_engine
from worker.rules.registry_client import HttpRegistryClient
from worker.rules.types import ExtractedDocument, ExtractedField, RegistryClient
from worker.rules.verdict import aggregate_verdict

logger = get_logger(__name__)

MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 5


def execute_document_extraction(
    db: Session,
    document_id: UUID,
    *,
    actor_id: UUID | None = None,
    storage: StorageBackend | None = None,
    extractor_fn: Callable[..., dict[str, Any]] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Idempotently extract a single document.

    If the document is already `extracted` and has an `extractions` row (and
    `force` is False), skips re-running OCR so retried tasks never duplicate rows.
    """
    doc = db.get(Document, document_id)
    if doc is None:
        logger.warning("Extraction task skipped: document %s not found", document_id)
        return {"document_id": str(document_id), "status": "not_found", "skipped": True}

    if not force and doc.status == "extracted":
        existing = db.scalar(select(Extraction).where(Extraction.document_id == doc.id).limit(1))
        if existing is not None:
            return {
                "document_id": str(doc.id),
                "status": "extracted",
                "skipped": True,
                "doc_type": doc.doc_type,
            }

    actor = db.get(User, actor_id) if actor_id is not None else None
    if actor is None:
        # Lightweight placeholder carrying actor_id=None for automated worker runs.
        actor = User(id=actor_id, email="worker@local", password_hash="", role="admin")  # type: ignore[arg-type]

    resolved_storage = storage if storage is not None else get_storage()
    result = run_document_extraction(
        db,
        doc.id,
        actor=actor,
        storage=resolved_storage,
        extractor_fn=extractor_fn,
    )
    return {
        "document_id": str(doc.id),
        "status": "extracted",
        "skipped": False,
        "doc_type": result.doc_type,
    }


def _build_extracted_documents(db: Session, docs: list[Document]) -> dict[str, ExtractedDocument]:
    """Map doc_type -> ExtractedDocument using each document's latest extraction."""
    result: dict[str, ExtractedDocument] = {}
    for doc in docs:
        if not doc.doc_type:
            continue
        extraction = db.scalar(
            select(Extraction)
            .where(Extraction.document_id == doc.id)
            .order_by(desc(Extraction.created_at), desc(Extraction.id))
            .limit(1)
        )
        if extraction is None:
            continue
        parsed_fields: dict[str, ExtractedField] = {}
        for name, raw in (extraction.fields or {}).items():
            if not isinstance(raw, dict):
                continue
            raw_bbox = raw.get("bbox")
            bbox_tuple: tuple[float, float, float, float] | None = None
            if isinstance(raw_bbox, list) and len(raw_bbox) == 4:
                bbox_tuple = tuple(float(v) for v in raw_bbox)  # type: ignore[assignment]
            parsed_fields[str(name)] = ExtractedField(
                value=str(raw["value"]) if raw.get("value") is not None else None,
                confidence=float(raw.get("confidence", 0.0)),
                page=int(raw.get("page", 1)),
                format_valid=raw.get("format_valid"),
                bbox=bbox_tuple,
            )
        result[doc.doc_type] = ExtractedDocument(
            document_id=str(doc.id),
            doc_type=doc.doc_type,
            doc_type_confidence=float(doc.doc_type_confidence or 0.0),
            fields=parsed_fields,
        )
    return result


def execute_bid_verification(
    db: Session,
    run_id: UUID,
    *,
    actor_id: UUID | None = None,
    storage: StorageBackend | None = None,
    extractor_fn: Callable[..., dict[str, Any]] | None = None,
    registry_client: RegistryClient | None = None,
) -> dict[str, Any]:
    """Idempotently execute extraction, deterministic rule checks, and verdict aggregation.

    - Skips immediately if the run is already `done`.
    - Skips already-extracted documents so retried runs do not duplicate work.
    - Inserts one `checks` row per rule for `(run_id, rule_id)`, skipping existing rows.
    """
    run = db.get(VerificationRun, run_id)
    if run is None:
        logger.warning("Verification task skipped: run %s not found", run_id)
        return {"run_id": str(run_id), "status": "not_found", "skipped": True}

    if run.status == "done":
        return {"run_id": str(run.id), "status": "done", "skipped": True}

    bid = db.get(Bid, run.bid_id)
    if bid is None:
        run.status = "failed"
        run.finished_at = datetime.now(UTC)
        db.commit()
        return {"run_id": str(run.id), "status": "failed", "skipped": False}

    run.status = "running"
    if run.started_at is None:
        run.started_at = datetime.now(UTC)
    bid.status = "processing"
    db.commit()

    processed = 0
    skipped = 0
    failed_docs = 0

    try:
        docs = list(
            db.scalars(
                select(Document).where(Document.bid_id == bid.id).order_by(Document.created_at)
            )
        )
        for doc in docs:
            try:
                outcome = execute_document_extraction(
                    db,
                    doc.id,
                    actor_id=actor_id,
                    storage=storage,
                    extractor_fn=extractor_fn,
                    force=False,
                )
                if outcome.get("skipped"):
                    skipped += 1
                else:
                    processed += 1
            except Exception as exc:
                failed_docs += 1
                logger.warning(
                    "Document %s failed during run %s: %s",
                    doc.id,
                    run.id,
                    type(exc).__name__,
                )

        # Load the exact tender rule version recorded on this run.
        settings = get_settings()
        tender = db.get(Tender, bid.tender_id)
        bid_deadline = tender.deadline if tender is not None else date.today()
        rule_version_row = db.scalar(
            select(TenderRuleVersion).where(
                TenderRuleVersion.tender_id == bid.tender_id,
                TenderRuleVersion.version == run.rule_version,
            )
        )
        rules_list: list[dict[str, Any]] = (
            list(rule_version_row.rules) if rule_version_row is not None else []
        )

        extracted_docs = _build_extracted_documents(db, docs)
        client = (
            registry_client
            if registry_client is not None
            else HttpRegistryClient(
                settings.mock_gov_url,
                timeout_seconds=settings.mock_gov_timeout_seconds,
            )
        )

        evaluations, _ = run_rule_engine(
            rules_list,
            extracted_docs,
            bid_deadline=bid_deadline,
            rule_version=run.rule_version,
            conf_threshold=settings.conf_threshold,
            registry_client=client,
        )

        existing_checks = list(db.scalars(select(Check).where(Check.run_id == run.id)))
        existing_rule_ids = {c.rule_id for c in existing_checks}
        persisted_checks: list[Any] = list(existing_checks)

        for evaluation in evaluations:
            if evaluation.rule_id in existing_rule_ids:
                continue
            row = Check(
                run_id=run.id,
                bid_id=bid.id,
                rule_id=evaluation.rule_id,
                rule_version=evaluation.rule_version,
                severity=evaluation.severity,
                result=evaluation.result,
                reason=evaluation.reason,
                evidence=evaluation.evidence,
            )
            db.add(row)
            persisted_checks.append(row)
            existing_rule_ids.add(evaluation.rule_id)

        verdict = aggregate_verdict(persisted_checks) if persisted_checks else "pending_review"

        run.status = "done"
        run.finished_at = datetime.now(UTC)
        bid.status = verdict
        bid.updated_at = datetime.now(UTC)
        db.add(
            AuditLog(
                actor_id=actor_id,
                action="verification.run_finished",
                entity_type="verification_run",
                entity_id=run.id,
                details={
                    "bid_id": str(bid.id),
                    "rule_version": run.rule_version,
                    "verdict": verdict,
                    "check_count": len(persisted_checks),
                    "processed_docs": processed,
                    "skipped_docs": skipped,
                    "failed_docs": failed_docs,
                },
            )
        )
        db.commit()
        return {
            "run_id": str(run.id),
            "status": "done",
            "skipped": False,
            "verdict": verdict,
            "check_count": len(persisted_checks),
            "processed_docs": processed,
            "skipped_docs": skipped,
            "failed_docs": failed_docs,
        }
    except Exception as exc:
        db.rollback()
        run = db.get(VerificationRun, run_id)
        if run is not None:
            run.status = "failed"
            run.finished_at = datetime.now(UTC)
            db.add(
                AuditLog(
                    actor_id=actor_id,
                    action="verification.run_failed",
                    entity_type="verification_run",
                    entity_id=run.id,
                    details={"error_type": type(exc).__name__},
                )
            )
            db.commit()
        raise


@celery_app.task(
    bind=True,
    name="worker.tasks.extract_document_task",
    max_retries=MAX_RETRIES,
    default_retry_delay=RETRY_BACKOFF_SECONDS,
)
def extract_document_task(
    self: Any,
    document_id: str,
    actor_id: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Celery task wrapper for idempotent document extraction with backoff retries."""
    session_factory = get_session_factory()
    with session_factory() as db:
        try:
            return execute_document_extraction(
                db,
                UUID(document_id),
                actor_id=UUID(actor_id) if actor_id else None,
                force=force,
            )
        except Exception as exc:
            attempt = int(getattr(self.request, "retries", 0))
            if attempt < MAX_RETRIES:
                countdown = RETRY_BACKOFF_SECONDS * (2**attempt)
                logger.warning(
                    "Retrying extract_document_task for %s in %ss (attempt %s/%s)",
                    document_id,
                    countdown,
                    attempt + 1,
                    MAX_RETRIES,
                )
                raise self.retry(exc=exc, countdown=countdown) from exc
            raise


@celery_app.task(
    bind=True,
    name="worker.tasks.verify_bid_task",
    max_retries=MAX_RETRIES,
    default_retry_delay=RETRY_BACKOFF_SECONDS,
)
def verify_bid_task(
    self: Any,
    run_id: str,
    actor_id: str | None = None,
) -> dict[str, Any]:
    """Celery task wrapper for idempotent bid verification with backoff retries."""
    session_factory = get_session_factory()
    with session_factory() as db:
        try:
            return execute_bid_verification(
                db,
                UUID(run_id),
                actor_id=UUID(actor_id) if actor_id else None,
            )
        except Exception as exc:
            attempt = int(getattr(self.request, "retries", 0))
            if attempt < MAX_RETRIES:
                countdown = RETRY_BACKOFF_SECONDS * (2**attempt)
                logger.warning(
                    "Retrying verify_bid_task for %s in %ss (attempt %s/%s)",
                    run_id,
                    countdown,
                    attempt + 1,
                    MAX_RETRIES,
                )
                raise self.retry(exc=exc, countdown=countdown) from exc
            raise
