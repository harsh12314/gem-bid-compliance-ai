from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

RuleType = Literal["presence", "format", "cross_field", "cross_document", "date", "lookup"]
RuleSeverity = Literal["mandatory", "optional"]
DocType = Literal["pan_card", "gst_certificate", "msme_udyam", "other"]


class RuleSpec(BaseModel):
    """Single eligibility rule definition stored in tender_rule_versions.rules."""

    id: str = Field(min_length=1, max_length=64)
    type: RuleType
    doc_type: DocType
    field: str = Field(min_length=1, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)
    severity: RuleSeverity = "mandatory"
    clause_ref: str = Field(min_length=1, max_length=64)


class TenderClauseCreate(BaseModel):
    """Optional clause payload supplied when creating a tender."""

    clause_ref: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1)


class TenderCreate(BaseModel):
    """Request body for POST /api/v1/tenders."""

    title: str = Field(min_length=1, max_length=255)
    deadline: date
    required_documents: list[DocType] = Field(default_factory=list)
    rules: list[RuleSpec] = Field(default_factory=list)
    clauses: list[TenderClauseCreate] = Field(default_factory=list)


class RuleVersionUpdate(BaseModel):
    """Request body for PUT /api/v1/tenders/{id}/rules."""

    rules: list[RuleSpec] = Field(min_length=1)


class TenderSummary(BaseModel):
    """List item for GET /api/v1/tenders."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    deadline: date
    required_documents: list[str]
    current_rule_version: int
    created_at: datetime


class TenderDetail(TenderSummary):
    """Detailed view for GET /api/v1/tenders/{id} including latest rules."""

    rules: list[RuleSpec]


class RuleVersionResponse(BaseModel):
    """Response body for PUT /api/v1/tenders/{id}/rules."""

    tender_id: UUID
    version: int
    rules: list[RuleSpec]
    created_at: datetime


class TenderClauseResponse(BaseModel):
    """Response item for GET /api/v1/tenders/{id}/clauses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tender_id: UUID
    clause_ref: str
    text: str
