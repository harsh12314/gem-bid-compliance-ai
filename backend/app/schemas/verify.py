from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal["queued", "running", "done", "failed"]
CheckResultValue = Literal["pass", "fail", "needs_review", "skipped"]
ResolvedResultValue = Literal["pass", "fail"]
CheckSeverity = Literal["mandatory", "optional"]
EvidenceSource = Literal["document", "registry_simulated", "tender_clause"]


class VerifyEnqueueResponse(BaseModel):
    """Response returned by POST /api/v1/bids/{id}/verify (HTTP 202)."""

    run_id: UUID
    status: RunStatus = "queued"


class VerificationRunResponse(BaseModel):
    """Status view returned by GET /api/v1/bids/{id}/runs/{run_id}."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bid_id: UUID
    rule_version: int
    status: RunStatus
    started_at: datetime | None = None
    finished_at: datetime | None = None


class EvidenceItemResponse(BaseModel):
    """Evidence link matching docs/contracts/check_result.schema.json."""

    model_config = ConfigDict(extra="forbid")

    source: EvidenceSource
    document_id: UUID | None = None
    field: str | None = None
    page: int | None = Field(default=None, ge=1)
    value: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    clause_ref: str | None = None


class CheckResultResponse(BaseModel):
    """Check result matching docs/contracts/check_result.schema.json."""

    model_config = ConfigDict(extra="forbid")

    check_id: UUID
    run_id: UUID
    bid_id: UUID
    rule_id: str
    rule_version: int = Field(ge=1)
    severity: CheckSeverity
    result: CheckResultValue
    resolved_result: ResolvedResultValue | None = None
    reason: str
    evidence: list[EvidenceItemResponse] = Field(default_factory=list)


class CheckExplanationResponse(BaseModel):
    """Detailed explanation with evidence and matching tender clause text."""

    check_id: UUID
    bid_id: UUID
    rule_id: str
    rule_version: int
    severity: CheckSeverity
    result: CheckResultValue
    resolved_result: ResolvedResultValue | None = None
    reason: str
    evidence: list[EvidenceItemResponse] = Field(default_factory=list)
    clause_ref: str | None = None
    clause_text: str | None = None
