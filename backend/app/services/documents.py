import hashlib
import re
from pathlib import Path
from uuid import UUID

from fastapi import status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.logging import get_logger
from app.models.entities import AuditLog, Bid, Document, Extraction, User
from app.schemas.documents import DocType, ExtractionField, ExtractionResponse
from app.services.storage import StorageBackend

logger = get_logger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB per API.md / SECURITY.md

_ALLOWED_DOC_TYPES = frozenset({"pan_card", "gst_certificate", "msme_udyam", "other"})
_EXT_TO_MEDIA_TYPE: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")


def sanitize_filename(raw_name: str | None) -> str:
    """Strip directory components and control characters from an uploaded filename."""
    if not raw_name:
        return "document"
    # Replace Windows and POSIX path separators before taking basename
    name = raw_name.replace("\\", "/").split("/")[-1]
    name = _CONTROL_CHARS_RE.sub("", name).strip()
    if not name or name in {".", ".."}:
        return "document"
    if len(name) > 200:
        stem = Path(name).stem[:180]
        suffix = Path(name).suffix[:20]
        name = f"{stem}{suffix}"
    return name


def _detect_magic_suffix(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return ".pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return None


def _validate_file(filename: str, data: bytes) -> str:
    """Validate file size, extension, and magic bytes. Returns normalized storage suffix."""
    if len(data) == 0:
        raise AppError(
            "unprocessable",
            "Uploaded file is empty",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError(
            "validation_error",
            "File exceeds maximum size of 10 MB",
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"max_bytes": MAX_UPLOAD_BYTES},
        )

    ext = Path(filename).suffix.lower()
    if ext not in _EXT_TO_MEDIA_TYPE:
        raise AppError(
            "validation_error",
            "Only PDF, PNG, and JPG files are allowed",
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"allowed_extensions": [".pdf", ".png", ".jpg"]},
        )

    normalized_ext = ".jpg" if ext == ".jpeg" else ext
    detected = _detect_magic_suffix(data)
    if detected != normalized_ext:
        raise AppError(
            "unprocessable",
            "File contents do not match the declared file type",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return normalized_ext


def _get_bid_or_404(db: Session, bid_id: UUID) -> Bid:
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise AppError("not_found", "Bid not found", status_code=status.HTTP_404_NOT_FOUND)
    return bid


def _get_document_or_404(db: Session, document_id: UUID) -> Document:
    doc = db.get(Document, document_id)
    if doc is None:
        raise AppError("not_found", "Document not found", status_code=status.HTTP_404_NOT_FOUND)
    return doc


def upload_document(
    db: Session,
    bid_id: UUID,
    *,
    filename: str | None,
    data: bytes,
    doc_type: DocType | None,
    actor: User,
    storage: StorageBackend,
) -> Document:
    """Validate, deduplicate by SHA-256, store privately, and record audit entry."""
    _get_bid_or_404(db, bid_id)

    if doc_type is not None and doc_type not in _ALLOWED_DOC_TYPES:
        raise AppError(
            "validation_error",
            "Invalid document type",
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"allowed_doc_types": sorted(_ALLOWED_DOC_TYPES)},
        )

    safe_name = sanitize_filename(filename)
    storage_suffix = _validate_file(safe_name, data)
    sha256 = hashlib.sha256(data).hexdigest()

    existing = db.scalar(
        select(Document).where(Document.bid_id == bid_id, Document.sha256 == sha256)
    )
    if existing is not None:
        raise AppError(
            "conflict",
            "This file has already been uploaded for this bid",
            status_code=status.HTTP_409_CONFLICT,
            details={"existing_document_id": str(existing.id)},
        )

    storage_key = storage.save(data, storage_suffix)
    doc = Document(
        bid_id=bid_id,
        doc_type=doc_type,
        doc_type_confidence=1.0 if doc_type is not None else None,
        storage_key=storage_key,
        original_name=safe_name,
        sha256=sha256,
        status="uploaded",
    )
    try:
        db.add(doc)
        db.flush()
        db.add(
            AuditLog(
                actor_id=actor.id,
                action="document.uploaded",
                entity_type="document",
                entity_id=doc.id,
                details={
                    "bid_id": str(bid_id),
                    "doc_type": doc_type,
                    "sha256_prefix": sha256[:12],
                    "size_bytes": len(data),
                },
            )
        )
        db.commit()
        db.refresh(doc)
    except IntegrityError as exc:
        db.rollback()
        storage.delete(storage_key)
        raise AppError(
            "conflict",
            "This file has already been uploaded for this bid",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc
    except Exception:
        db.rollback()
        storage.delete(storage_key)
        raise

    logger.info(
        "Document uploaded",
        extra={"document_id": str(doc.id), "bid_id": str(bid_id), "size_bytes": len(data)},
    )
    return doc


def list_bid_documents(db: Session, bid_id: UUID) -> list[Document]:
    """List documents uploaded for a bid ordered oldest first."""
    _get_bid_or_404(db, bid_id)
    return list(
        db.scalars(select(Document).where(Document.bid_id == bid_id).order_by(Document.created_at))
    )


def get_document(db: Session, document_id: UUID) -> Document:
    """Return metadata for a single document."""
    return _get_document_or_404(db, document_id)


def get_document_extraction(db: Session, document_id: UUID) -> ExtractionResponse:
    """Return the latest extraction for a document conforming to extraction.schema.json."""
    doc = _get_document_or_404(db, document_id)
    extraction = db.scalar(
        select(Extraction)
        .where(Extraction.document_id == doc.id)
        .order_by(desc(Extraction.created_at), desc(Extraction.id))
    )
    if extraction is None:
        raise AppError(
            "not_found",
            "No extraction available for this document yet",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    fields = {
        key: ExtractionField.model_validate(value) for key, value in extraction.fields.items()
    }
    doc_type: DocType = doc.doc_type if doc.doc_type in _ALLOWED_DOC_TYPES else "other"  # type: ignore[assignment]
    return ExtractionResponse(
        document_id=doc.id,
        doc_type=doc_type,
        doc_type_confidence=doc.doc_type_confidence if doc.doc_type_confidence is not None else 0.0,
        method=extraction.method,
        model_version=extraction.model_version,
        fields=fields,
    )


def read_document_file(
    db: Session, document_id: UUID, storage: StorageBackend
) -> tuple[bytes, str, str]:
    """Load the raw bytes, media type, and safe display filename for a document."""
    doc = _get_document_or_404(db, document_id)
    try:
        content = storage.open(doc.storage_key)
    except FileNotFoundError as exc:
        raise AppError(
            "not_found",
            "Stored document file not found",
            status_code=status.HTTP_404_NOT_FOUND,
        ) from exc

    suffix = Path(doc.storage_key).suffix.lower()
    media_type = _EXT_TO_MEDIA_TYPE.get(suffix, "application/octet-stream")
    return content, media_type, sanitize_filename(doc.original_name)


def run_document_extraction(
    db: Session,
    document_id: UUID,
    *,
    actor: User,
    storage: StorageBackend,
    extractor_fn: object | None = None,
) -> ExtractionResponse:
    """Run OCR + field extraction on a stored document and persist the result."""
    doc = _get_document_or_404(db, document_id)
    try:
        data = storage.open(doc.storage_key)
    except FileNotFoundError as exc:
        raise AppError(
            "not_found",
            "Stored document file not found",
            status_code=status.HTTP_404_NOT_FOUND,
        ) from exc

    suffix = Path(doc.storage_key).suffix.lower()
    doc.status = "extracting"
    db.flush()

    try:
        if extractor_fn is None:
            from worker.extraction.pipeline import extract_document

            result = extract_document(
                doc.id,
                data,
                suffix,
                hint_doc_type=doc.doc_type,
            )
        else:
            result = extractor_fn(doc.id, data, suffix, hint_doc_type=doc.doc_type)  # type: ignore[operator]
    except Exception as exc:
        doc.status = "failed"
        db.add(
            AuditLog(
                actor_id=actor.id,
                action="document.extraction_failed",
                entity_type="document",
                entity_id=doc.id,
                details={"bid_id": str(doc.bid_id), "error_type": type(exc).__name__},
            )
        )
        db.commit()
        logger.warning("Document extraction failed: %s", type(exc).__name__)
        raise AppError(
            "unprocessable",
            "Document could not be extracted",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc

    doc_type: DocType = result["doc_type"] if result["doc_type"] in _ALLOWED_DOC_TYPES else "other"
    doc.doc_type = doc_type
    doc.doc_type_confidence = float(result["doc_type_confidence"])
    doc.status = "extracted"

    extraction = Extraction(
        document_id=doc.id,
        fields=result["fields"],
        method=result["method"],
        model_version=result["model_version"],
    )
    db.add(extraction)
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="document.extracted",
            entity_type="document",
            entity_id=doc.id,
            details={
                "bid_id": str(doc.bid_id),
                "doc_type": doc_type,
                "field_count": len(result["fields"]),
                "method": result["method"],
            },
        )
    )
    db.commit()
    db.refresh(doc)

    fields = {key: ExtractionField.model_validate(value) for key, value in result["fields"].items()}
    return ExtractionResponse(
        document_id=doc.id,
        doc_type=doc_type,
        doc_type_confidence=doc.doc_type_confidence,
        method=result["method"],
        model_version=result["model_version"],
        fields=fields,
    )
