from collections.abc import Iterator
from typing import BinaryIO
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.models.entities import User
from app.schemas.documents import DocType, DocumentResponse, ExtractionResponse
from app.services import documents as document_service
from app.services import extraction as extraction_service
from app.services.storage import StorageBackend, get_storage
from worker.extraction.ocr import OcrEngine

router = APIRouter(tags=["documents"])

_CHUNK_SIZE = 64 * 1024


def _stream_and_close(stream: BinaryIO) -> Iterator[bytes]:
    try:
        while True:
            chunk = stream.read(_CHUNK_SIZE)
            if not chunk:
                break
            yield chunk
    finally:
        stream.close()


@router.post(
    "/bids/{bid_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_bid_document(
    bid_id: UUID,
    file: UploadFile = File(...),  # noqa: B008
    doc_type: DocType | None = Form(default=None),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    storage: StorageBackend = Depends(get_storage),  # noqa: B008
    actor: User = Depends(require_roles("officer")),  # noqa: B008
) -> DocumentResponse:
    """Upload a bidder document (PDF/PNG/JPG, max 10 MB) with SHA-256 duplicate rejection."""
    # Read at most MAX_UPLOAD_BYTES + 1 so oversized payloads never exhaust memory.
    data = await file.read(document_service.MAX_UPLOAD_BYTES + 1)
    doc = document_service.upload_document(
        db=db,
        storage=storage,
        bid_id=bid_id,
        filename=file.filename,
        data=data,
        doc_type=doc_type,
        actor=actor,
    )
    return DocumentResponse.model_validate(doc)


@router.get("/bids/{bid_id}/documents", response_model=list[DocumentResponse])
def list_bid_documents(
    bid_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[DocumentResponse]:
    """List documents uploaded for a bid."""
    docs = document_service.list_bid_documents(db, bid_id)
    return [DocumentResponse.model_validate(d) for d in docs]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> DocumentResponse:
    """Return metadata for a single uploaded document."""
    doc = document_service.get_document(db, document_id)
    return DocumentResponse.model_validate(doc)


@router.post("/documents/{document_id}/extract", response_model=ExtractionResponse)
def extract_document(
    document_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    storage: StorageBackend = Depends(get_storage),  # noqa: B008
    ocr_engine: OcrEngine = Depends(extraction_service.get_ocr_engine),  # noqa: B008
    actor: User = Depends(require_roles("officer")),  # noqa: B008
) -> ExtractionResponse:
    """Run OCR and structured field extraction for a document (sync until Feature #8 Celery)."""
    return extraction_service.run_document_extraction(
        db=db,
        storage=storage,
        ocr_engine=ocr_engine,
        document_id=document_id,
        actor=actor,
    )


@router.get("/documents/{document_id}/extraction", response_model=ExtractionResponse)
def get_document_extraction(
    document_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> ExtractionResponse:
    """Return the latest extraction result matching docs/contracts/extraction.schema.json."""
    return document_service.get_latest_extraction(db, document_id)


@router.get("/documents/{document_id}/file")
def download_document_file(
    document_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    storage: StorageBackend = Depends(get_storage),  # noqa: B008
    _user: User = Depends(require_roles("officer", "reviewer", "admin")),  # noqa: B008
) -> StreamingResponse:
    """Stream an uploaded document privately to authorized roles."""
    doc, stream, media_type = document_service.open_document_file(db, storage, document_id)
    safe_download_name = document_service.sanitize_filename(doc.original_name)
    return StreamingResponse(
        _stream_and_close(stream),
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{safe_download_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
