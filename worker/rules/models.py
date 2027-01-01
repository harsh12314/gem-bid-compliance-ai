"""Typed models for the deterministic compliance rule engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from worker.registry_client import RegistryClient

RuleResult = Literal["pass", "fail", "needs_review", "skipped"]
Severity = Literal["mandatory", "optional"]
EvidenceSource = Literal["document", "registry_simulated", "tender_clause"]


@dataclass(frozen=True)
class FieldSnapshot:
    """Extracted field value and reliability metadata from OCR."""

    value: str | None
    confidence: float
    format_valid: bool | None = None
    page: int = 1


@dataclass(frozen=True)
class DocumentSnapshot:
    """Uploaded document paired with its latest extracted fields."""

    document_id: str
    doc_type: str | None
    status: str
    fields: dict[str, FieldSnapshot] = field(default_factory=dict)


@dataclass(frozen=True)
class EvidenceItem:
    """Traceable evidence link matching docs/contracts/check_result.schema.json."""

    source: EvidenceSource
    document_id: str | None = None
    field: str | None = None
    page: int | None = None
    value: str | None = None
    confidence: float | None = None
    clause_ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"source": self.source}
        if self.document_id is not None:
            payload["document_id"] = self.document_id
        if self.field is not None:
            payload["field"] = self.field
        if self.page is not None:
            payload["page"] = self.page
        if self.value is not None:
            payload["value"] = self.value
        if self.confidence is not None:
            payload["confidence"] = self.confidence
        if self.clause_ref is not None:
            payload["clause_ref"] = self.clause_ref
        return payload


@dataclass(frozen=True)
class CheckResult:
    """Outcome of evaluating a single tender rule."""

    rule_id: str
    rule_version: int
    severity: Severity
    result: RuleResult
    reason: str
    evidence: list[EvidenceItem] = field(default_factory=list)


@dataclass(frozen=True)
class RuleContext:
    """All inputs needed to evaluate rules for one bid verification run."""

    bid_id: str
    run_id: str
    rule_version: int
    tender_deadline: date | None
    documents: list[DocumentSnapshot]
    registry_client: RegistryClient
    conf_threshold: float = 0.80

    def find_document(self, doc_type: str) -> DocumentSnapshot | None:
        """Return the first matching document by type (preferring extracted ones)."""
        matches = [d for d in self.documents if d.doc_type == doc_type]
        if not matches:
            return None
        for doc in matches:
            if doc.status == "extracted":
                return doc
        return matches[0]
