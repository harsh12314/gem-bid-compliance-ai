"""Idempotent background Celery tasks for extraction and bid verification."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

# Import celery_app first so backend/ is added to sys.path when invoked standalone.
from worker.celery_app import celery_app
from worker.extraction.ocr import OcrEngine
from worker.registry_client import HttpRegistryClient, RegistryClient
from worker.rules import (
    DocumentSnapshot,
    FieldSnapshot,
    RuleContext,
    aggregate_verdict,
    evaluate_all_rules,
)

# ruff: noqa: E402
# isort: off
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
from app.services.extraction import get_ocr_engine, run_document_extraction
from app.services.storage import StorageBackend, get_storage
# isort: on

logger = get_logger(__name__)


def _has_completed_extraction(db: Session, document: Document) -> bool:
    """Return True when a document already has a persisted extraction row."""
    if document.status != "extracted":
        return False
    existing = db.scalar(select(Extraction).where(Extraction.document_id == document.id))
    return existing is not None


def _resolve_actor(db: Session, actor_id: str | None) -> User:
    """Resolve the triggering user or fall back to an existing system/admin user."""
    if actor_id:
        user = db.get(User, UUID(actor_id))
        if user is not None:
            return user
    # Lightweight non-persisted actor placeholder when triggered without a user id.
    return User(id=None, email="system", password_hash="", role="admin")  # type: ignore[arg-type]


def run_extract_document_job(
    db: Session,
    storage: StorageBackend,
    ocr_engine: OcrEngine,
    document_id: str,
    actor_id: str | None = None,
) -> dict[str, Any]:
    """Idempotent extraction job: skips documents that are already extracted."""
    doc = db.get(Document, UUID(document_id))
    if doc is None:
        logger.warning("extract_document_task: document not found id=%s", document_id)
        return {"document_id": document_id, "status": "not_found"}

    if _has_completed_extraction(db, doc):
        logger.info("extract_document_task: skipping already-extracted doc id=%s", doc.id)
        return {"document_id": document_id, "status": "skipped"}

    actor = _resolve_actor(db, actor_id)
    result = run_document_extraction(
        db=db,
        storage=storage,
        ocr_engine=ocr_engine,
        document_id=doc.id,
        actor=actor,
    )
    return {
        "document_id": document_id,
        "status": "extracted",
        "doc_type": result.doc_type,
        "field_count": len(result.fields),
    }


def _build_document_snapshots(db: Session, docs: list[Document]) -> list[DocumentSnapshot]:
    """Load the latest extraction fields for each bid document into pure rule snapshots."""
    snapshots: list[DocumentSnapshot] = []
    for doc in docs:
        latest = db.scalar(
            select(Extraction)
            .where(Extraction.document_id == doc.id)
            .order_by(Extraction.created_at.desc(), Extraction.id.desc())
        )
        raw_fields = latest.fields if latest is not None else {}
        parsed_fields = {
            name: FieldSnapshot(
                value=vals.get("value"),
                confidence=float(vals.get("confidence", 0.0)),
                format_valid=vals.get("format_valid"),
                page=int(vals.get("page", 1)),
            )
            for name, vals in raw_fields.items()
            if isinstance(vals, dict)
        }
        snapshots.append(
            DocumentSnapshot(
                document_id=str(doc.id),
                doc_type=doc.doc_type,
                status=doc.status,
                fields=parsed_fields,
            )
        )
    return snapshots


def run_verify_bid_job(
    db: Session,
    storage: StorageBackend,
    ocr_engine: OcrEngine,
    run_id: str,
    bid_id: str,
    actor_id: str | None = None,
    *,
    registry_client: RegistryClient | None = None,
    conf_threshold: float | None = None,
) -> dict[str, Any]:
    """Idempotent bid verification job with safe retries and deterministic rule evaluation.

    Extracts any documents that do not yet have an extraction row, loads the tender's
    rule version pinned to ``run.rule_version``, evaluates rules deterministically,
    inserts one ``checks`` row per rule (skipping existing ones on retry), and computes
    the bid verdict.
    """
    settings = get_settings()
    reg_client = (
        registry_client
        if registry_client is not None
        else HttpRegistryClient(
            base_url=settings.mock_gov_url,
            timeout_seconds=settings.mock_gov_timeout_seconds,
        )
    )
    threshold = conf_threshold if conf_threshold is not None else settings.conf_threshold

    run_uuid = UUID(run_id)
    bid_uuid = UUID(bid_id)
    run = db.get(VerificationRun, run_uuid)
    bid = db.get(Bid, bid_uuid)

    if run is None or bid is None:
        logger.warning("verify_bid_task: missing run=%s or bid=%s", run_id, bid_id)
        return {"run_id": run_id, "status": "not_found"}

    if run.status == "done":
        logger.info("verify_bid_task: run=%s already done, skipping", run_id)
        return {"run_id": run_id, "status": "skipped"}

    now = datetime.now(UTC)
    run.status = "running"
    if run.started_at is None:
        run.started_at = now
    bid.status = "processing"
    db.commit()

    actor = _resolve_actor(db, actor_id)
    extracted_count = 0
    skipped_count = 0

    try:
        docs = list(
            db.scalars(
                select(Document).where(Document.bid_id == bid_uuid).order_by(Document.created_at)
            )
        )
        for doc in docs:
            if _has_completed_extraction(db, doc):
                skipped_count += 1
                continue
            run_document_extraction(
                db=db,
                storage=storage,
                ocr_engine=ocr_engine,
                document_id=doc.id,
                actor=actor,
            )
            extracted_count += 1

        tender = db.get(Tender, bid.tender_id)
        rule_ver = db.scalar(
            select(TenderRuleVersion).where(
                TenderRuleVersion.tender_id == bid.tender_id,
                TenderRuleVersion.version == run.rule_version,
            )
        )
        rules = list(rule_ver.rules) if rule_ver is not None else []
        snapshots = _build_document_snapshots(db, docs)

        ctx = RuleContext(
            bid_id=str(bid.id),
            run_id=str(run.id),
            rule_version=run.rule_version,
            tender_deadline=tender.deadline if tender is not None else None,
            documents=snapshots,
            registry_client=reg_client,
            conf_threshold=threshold,
        )
        results = evaluate_all_rules(rules, ctx)

        # Idempotent insert: never duplicate (run_id, rule_id) checks on retries.
        existing_checks = list(db.scalars(select(Check).where(Check.run_id == run.id)))
        existing_by_rule = {c.rule_id: c for c in existing_checks}
        verdict_inputs: list[tuple[str, str, str | None]] = []

        for res in results:
            if res.rule_id in existing_by_rule:
                existing = existing_by_rule[res.rule_id]
                verdict_inputs.append(
                    (existing.severity, existing.result, existing.resolved_result)
                )
                continue
            row = Check(
                run_id=run.id,
                bid_id=bid.id,
                rule_id=res.rule_id,
                rule_version=res.rule_version,
                severity=res.severity,
                result=res.result,
                reason=res.reason,
                evidence=[item.to_dict() for item in res.evidence],
                resolved_result=None,
            )
            db.add(row)
            verdict_inputs.append((row.severity, row.result, row.resolved_result))

        verdict = aggregate_verdict(verdict_inputs)
        finished_at = datetime.now(UTC)
        run.status = "done"
        run.finished_at = finished_at
        bid.status = verdict
        bid.updated_at = finished_at

        db.add(
            AuditLog(
                actor_id=actor.id,
                action="verification.completed",
                entity_type="verification_run",
                entity_id=run.id,
                details={
                    "bid_id": str(bid.id),
                    "rule_version": run.rule_version,
                    "extracted_count": extracted_count,
                    "skipped_count": skipped_count,
                    "check_count": len(verdict_inputs),
                    "verdict": verdict,
                },
            )
        )
        db.commit()
        return {
            "run_id": run_id,
            "status": "done",
            "verdict": verdict,
            "check_count": len(verdict_inputs),
            "extracted_count": extracted_count,
            "skipped_count": skipped_count,
        }
    except Exception as exc:
        failed_at = datetime.now(UTC)
        run.status = "failed"
        run.finished_at = failed_at
        bid.status = "draft"
        bid.updated_at = failed_at
        db.add(
            AuditLog(
                actor_id=actor.id,
                action="verification.failed",
                entity_type="verification_run",
                entity_id=run.id,
                details={"bid_id": str(bid.id), "error_type": type(exc).__name__},
            )
        )
        db.commit()
        logger.exception("verify_bid_task failed: run_id=%s", run_id)
        raise


@celery_app.task(
    bind=True,
    name="worker.tasks.extract_document_task",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    max_retries=3,
)
def extract_document_task(
    _self: Any,
    document_id: str,
    actor_id: str | None = None,
) -> dict[str, Any]:
    """Celery task wrapper for single-document OCR and extraction."""
    session_factory = get_session_factory()
    storage = get_storage()
    ocr_engine = get_ocr_engine()
    with session_factory() as db:
        return run_extract_document_job(
            db=db,
            storage=storage,
            ocr_engine=ocr_engine,
            document_id=document_id,
            actor_id=actor_id,
        )


@celery_app.task(
    bind=True,
    name="worker.tasks.verify_bid_task",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    max_retries=3,
)
def verify_bid_task(
    _self: Any,
    run_id: str,
    bid_id: str,
    actor_id: str | None = None,
) -> dict[str, Any]:
    """Celery task wrapper for asynchronous bid verification."""
    session_factory = get_session_factory()
    storage = get_storage()
    ocr_engine = get_ocr_engine()
    with session_factory() as db:
        return run_verify_bid_job(
            db=db,
            storage=storage,
            ocr_engine=ocr_engine,
            run_id=run_id,
            bid_id=bid_id,
            actor_id=actor_id,
        )
