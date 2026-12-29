from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_serializer

DocType = Literal["pan_card", "gst_certificate", "msme_udyam", "other"]
DocumentStatus = Literal["uploaded", "extracting", "extracted", "failed"]


class DocumentSummary(BaseModel):
    """Document metadata returned by upload, list, and detail endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bid_id: UUID
    doc_type: DocType | None
    doc_type_confidence: float | None
    original_name: str
    sha256: str
    status: DocumentStatus
    created_at: datetime


class ExtractionField(BaseModel):
    """Single extracted field matching docs/contracts/extraction.schema.json."""

    model_config = ConfigDict(extra="forbid")

    value: str | None
    confidence: float = Field(ge=0.0, le=1.0)
    format_valid: bool | None = None
    page: int = Field(ge=1)
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)

    @model_serializer
    def _serialize(self) -> dict[str, object]:
        # Always preserve "value" (even when null) per extraction.schema.json,
        # while omitting optional properties when unset.
        data: dict[str, object] = {
            "value": self.value,
            "confidence": self.confidence,
            "page": self.page,
        }
        if self.format_valid is not None:
            data["format_valid"] = self.format_valid
        if self.bbox is not None:
            data["bbox"] = self.bbox
        return data


class ExtractionResponse(BaseModel):
    """Extraction result matching docs/contracts/extraction.schema.json."""

    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    doc_type: DocType
    doc_type_confidence: float = Field(ge=0.0, le=1.0)
    method: str
    model_version: str
    fields: dict[str, ExtractionField]
