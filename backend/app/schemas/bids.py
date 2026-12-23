from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

BidStatus = Literal["draft", "processing", "pending_review", "compliant", "non_compliant"]


class BidCreate(BaseModel):
    """Request body for POST /api/v1/tenders/{id}/bids."""

    bidder_name: str = Field(min_length=1, max_length=255)


class BidSummary(BaseModel):
    """Summary response for bid creation and listing."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tender_id: UUID
    bidder_name: str
    status: BidStatus
    created_at: datetime
    updated_at: datetime


class BidDocumentSummary(BaseModel):
    """Document metadata embedded in GET /api/v1/bids/{id}."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    doc_type: str | None
    doc_type_confidence: float | None
    original_name: str
    status: str
    created_at: datetime


class BidCheckSummary(BaseModel):
    """Check summary embedded in GET /api/v1/bids/{id}."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    rule_id: str
    rule_version: int
    severity: str
    result: str
    resolved_result: str | None
    reason: str


class BidDetail(BidSummary):
    """Detailed bid view returned by GET /api/v1/bids/{id}."""

    documents: list[BidDocumentSummary] = Field(default_factory=list)
    latest_run_id: UUID | None = None
    latest_run_status: str | None = None
    checks: list[BidCheckSummary] = Field(default_factory=list)
