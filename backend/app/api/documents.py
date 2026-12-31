from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.models.entities import User
from app.schemas.documents import DocType, DocumentSummary, ExtractionResponse
from app.schemas.verify import ExtractEnqueueResponse
from app.services import documents as document_service
from app.services.storage import StorageBackend, get_storage

router = APIRouter(tags=["documents"])


@router.post(
    "/bids/{bid_id}/documents",
    response_model=DocumentSummary,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    bid_id: UUID,
    file: UploadFile = File(...),  # noqa: B008
    doc_type: DocType | None = Form(default=None),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    actor: User = Depends(require_roles("officer")),  # noqa: B008
    storage: StorageBackend = Depends(get_storage),  # noqa: B008
) -> DocumentSummary:
    """Upload a PDF, PNG, or JPG document for a bid (officer or admin)."""
    # Cap read at max + 1 byte so oversized payloads are rejected without unbounded buffering.
    data = await file.read(document_service.MAX_UPLOAD_BYTES + 1)
    doc = document_service.upload_document(
        db,
        bid_id,
        filename=file.filename,
        data=data,
        doc_type=doc_type,
        actor=actor,
        storage=storage,
    )
    return DocumentSummary.model_validate(doc)


@router.get("/bids/{bid_id}/documents", response_model=list[DocumentSummary])
def list_bid_documents(
    bid_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[DocumentSummary]:
    """List documents uploaded for a bid."""
    docs = document_service.list_bid_documents(db, bid_id)
    return [DocumentSummary.model_validate(d) for d in docs]


@router.get("/documents/{document_id}", response_model=DocumentSummary)
def get_document(
    document_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> DocumentSummary:
    """Return metadata for a single document."""
    doc = document_service.get_document(db, document_id)
    return DocumentSummary.model_validate(doc)


@router.post(
    "/documents/{document_id}/extract",
    response_model=ExtractionResponse | ExtractEnqueueResponse,
)
def extract_document_endpoint(
    document_id: UUID,
    async_job: bool = Query(default=False),
    db: Session = Depends(get_db),  # noqa: B008
    actor: User = Depends(require_roles("officer")),  # noqa: B008
    storage: StorageBackend = Depends(get_storage),  # noqa: B008
) -> ExtractionResponse | JSONResponse:
    """Run OCR and field extraction (sync by default; enqueue Celery task if async_job=true)."""
    if async_job:
        document_service.get_document(db, document_id)
        from worker.tasks import extract_document_task

        async_result = extract_document_task.delay(str(document_id), actor_id=str(actor.id))
        payload = ExtractEnqueueResponse(
            task_id=str(async_result.id),
            document_id=document_id,
            status="queued",
        )
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content=payload.model_dump(mode="json"),
        )
    return document_service.run_document_extraction(db, document_id, actor=actor, storage=storage)


@router.get(
    "/documents/{document_id}/extraction",
    response_model=ExtractionResponse,
)
def get_document_extraction(
    document_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> ExtractionResponse:
    """Return the latest extraction matching docs/contracts/extraction.schema.json."""
    return document_service.get_document_extraction(db, document_id)


@router.get("/documents/{document_id}/file")
def get_document_file(
    document_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(require_roles("officer", "reviewer", "admin")),  # noqa: B008
    storage: StorageBackend = Depends(get_storage),  # noqa: B008
) -> Response:
    """Stream the private uploaded document to authorized users only."""
    content, media_type, safe_name = document_service.read_document_file(db, document_id, storage)
    ascii_fallback = safe_name.encode("ascii", "ignore").decode("ascii").replace('"', "") or "file"
    encoded_name = quote(safe_name, safe="")
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f"inline; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded_name}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
