"""Document upload, retrieval, and validation service."""

from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath, PureWindowsPath
from typing import BinaryIO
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

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB per API.md and SECURITY.md

_MEDIA_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_EXT_BY_KEY_SUFFIX: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
}
_UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9._ -]+")


def sanitize_filename(raw_name: str | None) -> str:
    """Strip directory segments and unsafe characters from an uploaded filename."""
    if not raw_name:
        return "document"
    # Handle both Windows and POSIX path separators safely.
    name = PureWindowsPath(raw_name).name
    name = PurePosixPath(name).name
    cleaned = _UNSAFE_NAME_CHARS.sub("_", name).strip(" .")
    if not cleaned:
        return "document"
    return cleaned[:255]


def _detect_ext_and_media(filename: str, data: bytes) -> tuple[str, str]:
    """Validate extension, size, and magic bytes for PDF, PNG, and JPG uploads."""
    if len(data) == 0:
        raise AppError(
            "validation_error",
            "Uploaded file is empty",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError(
            "validation_error",
            "File exceeds the 10 MB size limit",
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"max_bytes": MAX_UPLOAD_BYTES},
        )

    ext = PurePosixPath(filename.lower()).suffix
    if ext not in _MEDIA_TYPES:
        raise AppError(
            "validation_error",
            "Only PDF, PNG, and JPG files are allowed",
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"allowed_extensions": [".pdf", ".png", ".jpg", ".jpeg"]},
        )

    normalized_ext = ".jpg" if ext == ".jpeg" else ext
    if normalized_ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise AppError(
            "unprocessable",
            "File content is not a valid PDF document",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if normalized_ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AppError(
            "unprocessable",
            "File content is not a valid PNG image",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if normalized_ext == ".jpg" and not data.startswith(b"\xff\xd8\xff"):
        raise AppError(
            "unprocessable",
            "File content is not a valid JPEG image",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    return normalized_ext, _MEDIA_TYPES[normalized_ext]


def _get_bid_or_404(db: Session, bid_id: UUID) -> Bid:
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise AppError("not_found", "Bid not found", status_code=status.HTTP_404_NOT_FOUND)
    return bid


def upload_document(
    db: Session,
    storage: StorageBackend,
    bid_id: UUID,
    filename: str | None,
    data: bytes,
    doc_type: DocType | None,
    actor: User,
) -> Document:
    """Validate, deduplicate by SHA-256, store privately, and record a bid document."""
    _get_bid_or_404(db, bid_id)
    safe_name = sanitize_filename(filename)
    ext, _media_type = _detect_ext_and_media(safe_name, data)

    digest = hashlib.sha256(data).hexdigest()
    duplicate = db.scalar(
        select(Document).where(Document.bid_id == bid_id, Document.sha256 == digest)
    )
    if duplicate is not None:
        raise AppError(
            "conflict",
            "This document has already been uploaded for this bid",
            status_code=status.HTTP_409_CONFLICT,
            details={"existing_document_id": str(duplicate.id)},
        )

    storage_key = storage.save(data, ext)
    doc = Document(
        bid_id=bid_id,
        doc_type=doc_type,
        doc_type_confidence=None,
        storage_key=storage_key,
        original_name=safe_name,
        sha256=digest,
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
                    "sha256_prefix": digest[:8],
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
            "This document has already been uploaded for this bid",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc
    except Exception:
        db.rollback()
        storage.delete(storage_key)
        raise

    logger.info(
        "Document uploaded: id=%s bid_id=%s size_bytes=%d",
        doc.id,
        bid_id,
        len(data),
    )
    return doc


def list_bid_documents(db: Session, bid_id: UUID) -> list[Document]:
    """List documents belonging to a bid ordered oldest first."""
    _get_bid_or_404(db, bid_id)
    return list(
        db.scalars(select(Document).where(Document.bid_id == bid_id).order_by(Document.created_at))
    )


def get_document(db: Session, document_id: UUID) -> Document:
    """Return a single document record or raise 404."""
    doc = db.get(Document, document_id)
    if doc is None:
        raise AppError("not_found", "Document not found", status_code=status.HTTP_404_NOT_FOUND)
    return doc


def get_latest_extraction(db: Session, document_id: UUID) -> ExtractionResponse:
    """Return the latest extraction for a document matching extraction.schema.json."""
    doc = get_document(db, document_id)
    extraction = db.scalar(
        select(Extraction)
        .where(Extraction.document_id == document_id)
        .order_by(desc(Extraction.created_at), desc(Extraction.id))
    )
    if extraction is None:
        raise AppError(
            "not_found",
            "No extraction available for this document yet",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    parsed_fields = {
        key: ExtractionField.model_validate(value) for key, value in extraction.fields.items()
    }
    return ExtractionResponse(
        document_id=doc.id,
        doc_type=(doc.doc_type or "other"),  # type: ignore[arg-type]
        doc_type_confidence=float(doc.doc_type_confidence or 0.0),
        method=extraction.method,
        model_version=extraction.model_version,
        fields=parsed_fields,
    )


def open_document_file(
    db: Session,
    storage: StorageBackend,
    document_id: UUID,
) -> tuple[Document, BinaryIO, str]:
    """Open a document's stored bytes for authenticated streaming."""
    doc = get_document(db, document_id)
    try:
        stream = storage.open(doc.storage_key)
    except (FileNotFoundError, ValueError) as exc:
        logger.warning("Stored file missing for document id=%s", doc.id)
        raise AppError(
            "not_found",
            "Stored file not found",
            status_code=status.HTTP_404_NOT_FOUND,
        ) from exc

    suffix = PurePosixPath(doc.storage_key.lower()).suffix
    media_type = _EXT_BY_KEY_SUFFIX.get(suffix, "application/octet-stream")
    return doc, stream, media_type
