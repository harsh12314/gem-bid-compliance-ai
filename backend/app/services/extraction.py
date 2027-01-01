"""Backend orchestration service for OCR and field extraction."""

from __future__ import annotations

from functools import lru_cache
from pathlib import PurePosixPath
from uuid import UUID

from fastapi import status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.logging import get_logger
from app.models.entities import AuditLog, Document, Extraction, User
from app.schemas.documents import ExtractionField, ExtractionResponse
from app.services.storage import StorageBackend
from worker.extraction.extractor import extract_document
from worker.extraction.ocr import OcrEngine, PaddleOcrEngine

logger = get_logger(__name__)


@lru_cache
def get_ocr_engine() -> OcrEngine:
    """Return a lazily initialized singleton PaddleOCR engine."""
    return PaddleOcrEngine(lang="en")


def run_document_extraction(
    db: Session,
    storage: StorageBackend,
    ocr_engine: OcrEngine,
    document_id: UUID,
    actor: User,
) -> ExtractionResponse:
    """Run OCR and structured extraction on an uploaded document and persist results."""
    doc = db.get(Document, document_id)
    if doc is None:
        raise AppError("not_found", "Document not found", status_code=status.HTTP_404_NOT_FOUND)

    try:
        with storage.open(doc.storage_key) as stream:
            data = stream.read()
    except (FileNotFoundError, ValueError) as exc:
        logger.warning("Stored file missing for extraction: doc_id=%s", doc.id)
        raise AppError(
            "not_found",
            "Stored file not found",
            status_code=status.HTTP_404_NOT_FOUND,
        ) from exc

    ext = PurePosixPath(doc.storage_key.lower()).suffix
    doc.status = "extracting"
    db.commit()

    try:
        lines = ocr_engine.read_document(data, ext)
        result = extract_document(
            str(doc.id),
            lines,
            doc_type_hint=doc.doc_type,
        )
    except Exception as exc:
        doc.status = "failed"
        db.add(
            AuditLog(
                actor_id=actor.id,
                action="document.extraction_failed",
                entity_type="document",
                entity_id=doc.id,
                details={"error_type": type(exc).__name__},
            )
        )
        db.commit()
        logger.exception("Document extraction failed: doc_id=%s", doc.id)
        raise AppError(
            "unprocessable",
            "Unable to extract text from this document",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc

    extraction_row = Extraction(
        document_id=doc.id,
        fields=result["fields"],
        method=result["method"],
        model_version=result["model_version"],
    )
    doc.doc_type = result["doc_type"]
    doc.doc_type_confidence = result["doc_type_confidence"]
    doc.status = "extracted"

    db.add(extraction_row)
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="document.extracted",
            entity_type="document",
            entity_id=doc.id,
            # Store metadata only — never log document text or raw ID values.
            details={
                "doc_type": result["doc_type"],
                "doc_type_confidence": result["doc_type_confidence"],
                "field_count": len(result["fields"]),
                "line_count": len(lines),
                "method": result["method"],
            },
        )
    )
    db.commit()
    db.refresh(doc)

    logger.info(
        "Document extracted: doc_id=%s doc_type=%s fields=%d",
        doc.id,
        doc.doc_type,
        len(result["fields"]),
    )

    parsed_fields = {
        key: ExtractionField.model_validate(value) for key, value in result["fields"].items()
    }
    return ExtractionResponse(
        document_id=doc.id,
        doc_type=result["doc_type"],
        doc_type_confidence=result["doc_type_confidence"],
        method=result["method"],
        model_version=result["model_version"],
        fields=parsed_fields,
    )
