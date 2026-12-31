from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, Protocol

CheckResultValue = Literal["pass", "fail", "needs_review", "skipped"]
SeverityValue = Literal["mandatory", "optional"]


@dataclass(frozen=True)
class ExtractedField:
    """Single extracted field conforming to docs/contracts/extraction.schema.json."""

    value: str | None
    confidence: float
    page: int = 1
    format_valid: bool | None = None
    bbox: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class ExtractedDocument:
    """Document metadata and extracted fields fed into the deterministic rule engine."""

    document_id: str
    doc_type: str
    doc_type_confidence: float
    fields: dict[str, ExtractedField] = field(default_factory=dict)


@dataclass(frozen=True)
class RegistryLookupResult:
    """Outcome of a simulated government registry lookup."""

    status: Literal["found", "not_found", "error", "timeout"]
    registry: Literal["gst", "pan", "udyam"]
    identifier: str
    data: dict[str, Any] = field(default_factory=dict)
    simulated: Literal[True] = True
    error_message: str | None = None


class RegistryClient(Protocol):
    """Injectable client protocol so rule evaluators stay testable and offline."""

    def lookup_gst(self, gstin: str) -> RegistryLookupResult: ...

    def lookup_pan(self, pan: str) -> RegistryLookupResult: ...

    def lookup_udyam(self, udyam_id: str) -> RegistryLookupResult: ...


@dataclass(frozen=True)
class RuleContext:
    """Pure evaluation context passed to each rule evaluator."""

    documents: dict[str, ExtractedDocument]
    bid_deadline: date
    conf_threshold: float = 0.80
    registry_client: RegistryClient | None = None
    rule_version: int = 1


@dataclass(frozen=True)
class RuleEvaluation:
    """Deterministic output of evaluating a single rule against RuleContext."""

    rule_id: str
    rule_version: int
    severity: SeverityValue
    result: CheckResultValue
    reason: str
    evidence: list[dict[str, Any]] = field(default_factory=list)
