from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

RunStatus = Literal["queued", "running", "done", "failed"]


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
