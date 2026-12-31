from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_serializer

RunStatus = Literal["queued", "running", "done", "failed"]
CheckResultValue = Literal["pass", "fail", "needs_review", "skipped"]
CheckSeverity = Literal["mandatory", "optional"]
EvidenceSource = Literal["document", "registry_simulated", "tender_clause"]


class VerifyEnqueueResponse(BaseModel):
    """Response payload for POST /api/v1/bids/{bid_id}/verify (202 Accepted)."""

    run_id: UUID


class VerificationRunResponse(BaseModel):
    """Response payload for GET /api/v1/bids/{bid_id}/runs/{run_id}."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bid_id: UUID
    rule_version: int
    status: RunStatus
    started_at: datetime | None
    finished_at: datetime | None


class ExtractEnqueueResponse(BaseModel):
    """Response payload for POST /api/v1/documents/{id}/extract?async_job=true."""

    task_id: str
    document_id: UUID
    status: Literal["queued"] = "queued"


class EvidenceItem(BaseModel):
    """Single evidence entry matching docs/contracts/check_result.schema.json."""

    model_config = ConfigDict(extra="forbid")

    source: EvidenceSource
    document_id: UUID | None = None
    field: str | None = None
    page: int | None = Field(default=None, ge=1)
    value: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    clause_ref: str | None = None

    @model_serializer
    def _serialize(self) -> dict[str, object]:
        data: dict[str, object] = {"source": self.source}
        if self.document_id is not None:
            data["document_id"] = str(self.document_id)
        if self.field is not None:
            data["field"] = self.field
        if self.page is not None:
            data["page"] = self.page
        if self.value is not None:
            data["value"] = self.value
        if self.confidence is not None:
            data["confidence"] = self.confidence
        if self.clause_ref is not None:
            data["clause_ref"] = self.clause_ref
        return data


class CheckResultResponse(BaseModel):
    """Check result item matching docs/contracts/check_result.schema.json."""

    model_config = ConfigDict(extra="forbid")

    check_id: UUID
    run_id: UUID
    bid_id: UUID
    rule_id: str
    rule_version: int = Field(ge=1)
    severity: CheckSeverity
    result: CheckResultValue
    resolved_result: Literal["pass", "fail"] | None = None
    reason: str
    evidence: list[EvidenceItem]


class CheckExplanationResponse(BaseModel):
    """Response payload for GET /api/v1/checks/{check_id}/explanation."""

    check_id: UUID
    rule_id: str
    rule_version: int
    severity: CheckSeverity
    result: CheckResultValue
    resolved_result: Literal["pass", "fail"] | None = None
    reason: str
    evidence: list[EvidenceItem]
    clause_ref: str | None = None
    clause_text: str | None = None
    simulated_registry_used: bool = False
