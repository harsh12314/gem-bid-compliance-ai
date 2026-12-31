"""Deterministic rule evaluators for GeM bid compliance verification.

Core invariants enforced across every evaluator:
- Pure functions of (rule, context); external lookups go only through context.registry_client.
- Never return `fail` when any input document/field is missing, unparseable, or below
  `context.conf_threshold` -> return `needs_review`.
- Always mark simulated registry evidence with `source="registry_simulated"` and label it
  explicitly in the plain-language reason.
- Never invent expiry dates for GST or Udyam certificates (Decision D-008).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from worker.rules.types import (
    CheckResultValue,
    ExtractedDocument,
    ExtractedField,
    RuleContext,
    RuleEvaluation,
    SeverityValue,
)

DEFAULT_PATTERNS: dict[str, str] = {
    "pan": r"^[A-Z]{5}[0-9]{4}[A-Z]$",
    "gstin": r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$",
    "udyam": r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$",
}

_CORPORATE_SUFFIX_RE = re.compile(
    r"\b(PRIVATE LIMITED|PVT LTD|LIMITED|LTD|LLP|ENTERPRISES|SOLUTIONS|INCORPORATED|INC)\b"
)
_NON_ALNUM_RE = re.compile(r"[^A-Z0-9 ]+")


def _normalize_name(name: str) -> str:
    upper = name.upper()
    cleaned = _NON_ALNUM_RE.sub(" ", upper)
    collapsed = " ".join(cleaned.split())
    stripped = _CORPORATE_SUFFIX_RE.sub("", collapsed)
    return " ".join(stripped.split()) or collapsed


def _clause_evidence(rule: dict[str, Any]) -> list[dict[str, Any]]:
    clause_ref = rule.get("clause_ref")
    if clause_ref:
        return [{"source": "tender_clause", "clause_ref": str(clause_ref)}]
    return []


def _doc_evidence(doc: ExtractedDocument, field_name: str, field: ExtractedField) -> dict[str, Any]:
    item: dict[str, Any] = {
        "source": "document",
        "document_id": doc.document_id,
        "field": field_name,
        "page": max(1, int(field.page)),
        "confidence": round(max(0.0, min(1.0, float(field.confidence))), 4),
    }
    if field.value is not None:
        item["value"] = str(field.value)
    return item


def _make_result(
    rule: dict[str, Any],
    context: RuleContext,
    result: CheckResultValue,
    reason: str,
    evidence: list[dict[str, Any]],
) -> RuleEvaluation:
    severity_raw = str(rule.get("severity", "mandatory"))
    severity: SeverityValue = "optional" if severity_raw == "optional" else "mandatory"
    return RuleEvaluation(
        rule_id=str(rule["id"]),
        rule_version=context.rule_version,
        severity=severity,
        result=result,
        reason=reason,
        evidence=evidence + _clause_evidence(rule),
    )


def _get_doc_field(
    context: RuleContext,
    doc_type: str,
    field_name: str,
) -> tuple[ExtractedDocument | None, ExtractedField | None]:
    doc = context.documents.get(doc_type)
    if doc is None:
        return (None, None)
    field = doc.fields.get(field_name)
    return (doc, field)


def _is_usable(field: ExtractedField | None, threshold: float) -> bool:
    if field is None or field.value is None or not str(field.value).strip():
        return False
    return float(field.confidence) >= threshold


def _doc_label(doc_type: str) -> str:
    return doc_type.replace("_", " ").upper()


def eval_presence(rule: dict[str, Any], context: RuleContext) -> RuleEvaluation:
    """Ensure a required document and field were extracted with sufficient confidence."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    doc, field = _get_doc_field(context, doc_type, field_name)

    if doc is None:
        return _make_result(
            rule,
            context,
            "needs_review",
            f"{_doc_label(doc_type)} document is missing or not yet extracted.",
            [],
        )
    if field is None or field.value is None or not str(field.value).strip():
        evidence = [_doc_evidence(doc, field_name, field)] if field is not None else []
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Could not extract {field_name} from {_doc_label(doc_type)}.",
            evidence,
        )
    evidence = [_doc_evidence(doc, field_name, field)]
    if float(field.confidence) < context.conf_threshold:
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Extracted {field_name} on {_doc_label(doc_type)} has low confidence.",
            evidence,
        )
    return _make_result(
        rule,
        context,
        "pass",
        f"{field_name.upper()} is present on {_doc_label(doc_type)}.",
        evidence,
    )


def eval_format(rule: dict[str, Any], context: RuleContext) -> RuleEvaluation:
    """Validate an extracted field value against a regex pattern."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    pattern = params.get("pattern") or DEFAULT_PATTERNS.get(field_name)

    if not pattern:
        return _make_result(
            rule,
            context,
            "skipped",
            f"No format pattern configured for {field_name}.",
            [],
        )

    doc, field = _get_doc_field(context, doc_type, field_name)
    if doc is None or field is None or field.value is None or not str(field.value).strip():
        evidence = (
            [_doc_evidence(doc, field_name, field)] if doc is not None and field is not None else []
        )
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot check {field_name} format because the value is missing.",
            evidence,
        )

    evidence = [_doc_evidence(doc, field_name, field)]
    if float(field.confidence) < context.conf_threshold:
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot confirm {field_name} format because it was read with low confidence.",
            evidence,
        )

    candidate = str(field.value).strip().upper()
    if re.match(str(pattern), candidate):
        return _make_result(
            rule,
            context,
            "pass",
            f"{field_name.upper()} matches the required format.",
            evidence,
        )
    return _make_result(
        rule,
        context,
        "fail",
        f"{field_name.upper()} does not match the required format.",
        evidence,
    )


def _apply_slice(value: str, params: dict[str, Any], key: str = "slice") -> str:
    bounds = params.get(key)
    if isinstance(bounds, list) and len(bounds) == 2:
        start, end = int(bounds[0]), int(bounds[1])
        return value[start:end]
    return value


def _compare_values(
    left: str,
    right: str,
    params: dict[str, Any],
) -> tuple[bool, str]:
    mode = str(params.get("compare", "exact")).lower()
    if mode == "normalized_name":
        norm_left = _normalize_name(left)
        norm_right = _normalize_name(right)
        return (norm_left == norm_right, "entity names")
    sliced_left = _apply_slice(left.strip().upper(), params, "slice")
    sliced_right = _apply_slice(right.strip().upper(), params, "match_slice")
    return (sliced_left == sliced_right, "values")


def eval_cross_field(rule: dict[str, Any], context: RuleContext) -> RuleEvaluation:
    """Compare two fields within the same document."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    other_field_name = str(params.get("match_field", ""))

    if not other_field_name:
        return _make_result(
            rule, context, "skipped", "Rule is missing match_field configuration.", []
        )

    doc, field = _get_doc_field(context, doc_type, field_name)
    _, other_field = _get_doc_field(context, doc_type, other_field_name)

    evidence: list[dict[str, Any]] = []
    if doc is not None and field is not None:
        evidence.append(_doc_evidence(doc, field_name, field))
    if doc is not None and other_field is not None:
        evidence.append(_doc_evidence(doc, other_field_name, other_field))

    if doc is None or not _is_usable(field, context.conf_threshold):
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot compare {field_name} and {other_field_name} because "
            f"{field_name} is missing or has low confidence.",
            evidence,
        )
    if not _is_usable(other_field, context.conf_threshold):
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot compare {field_name} and {other_field_name} because "
            f"{other_field_name} is missing or has low confidence.",
            evidence,
        )

    assert field is not None and other_field is not None
    matched, desc = _compare_values(str(field.value), str(other_field.value), params)
    if matched:
        return _make_result(
            rule,
            context,
            "pass",
            f"{field_name} and {other_field_name} on {_doc_label(doc_type)} match.",
            evidence,
        )
    return _make_result(
        rule,
        context,
        "fail",
        f"The {desc} in {field_name} and {other_field_name} on "
        f"{_doc_label(doc_type)} do not match.",
        evidence,
    )


def eval_cross_document(rule: dict[str, Any], context: RuleContext) -> RuleEvaluation:
    """Compare a field from one document against a field in another document."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    match_doc_type = str(params.get("match_doc", ""))
    match_field_name = str(params.get("match_field", ""))

    if not match_doc_type or not match_field_name:
        return _make_result(
            rule,
            context,
            "skipped",
            "Rule is missing match_doc or match_field configuration.",
            [],
        )

    doc_a, field_a = _get_doc_field(context, doc_type, field_name)
    doc_b, field_b = _get_doc_field(context, match_doc_type, match_field_name)

    evidence: list[dict[str, Any]] = []
    if doc_a is not None and field_a is not None:
        evidence.append(_doc_evidence(doc_a, field_name, field_a))
    if doc_b is not None and field_b is not None:
        evidence.append(_doc_evidence(doc_b, match_field_name, field_b))

    if doc_a is None or not _is_usable(field_a, context.conf_threshold):
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot cross-check {field_name} against {match_field_name} because "
            f"{field_name} on {_doc_label(doc_type)} is missing or has low confidence.",
            evidence,
        )
    if doc_b is None or not _is_usable(field_b, context.conf_threshold):
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot cross-check {field_name} against {match_field_name} because "
            f"{match_field_name} on {_doc_label(match_doc_type)} is missing or has low confidence.",
            evidence,
        )

    assert field_a is not None and field_b is not None
    matched, desc = _compare_values(str(field_a.value), str(field_b.value), params)
    if matched:
        return _make_result(
            rule,
            context,
            "pass",
            f"{field_name.upper()} on {_doc_label(doc_type)} matches "
            f"{match_field_name.upper()} on {_doc_label(match_doc_type)}.",
            evidence,
        )
    return _make_result(
        rule,
        context,
        "fail",
        f"The {desc} in {field_name.upper()} ({_doc_label(doc_type)}) and "
        f"{match_field_name.upper()} ({_doc_label(match_doc_type)}) do not match.",
        evidence,
    )


def eval_date(rule: dict[str, Any], context: RuleContext) -> RuleEvaluation:
    """Compare a document date (e.g. registration_date) against the tender bid deadline."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    relation = str(params.get("relation", "on_or_before_deadline")).lower()

    doc, field = _get_doc_field(context, doc_type, field_name)
    if doc is None or field is None or field.value is None or not str(field.value).strip():
        evidence = (
            [_doc_evidence(doc, field_name, field)] if doc is not None and field is not None else []
        )
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot check {field_name} on {_doc_label(doc_type)} because the date is missing.",
            evidence,
        )

    evidence = [_doc_evidence(doc, field_name, field)]
    if float(field.confidence) < context.conf_threshold:
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot confirm {field_name} on {_doc_label(doc_type)} due to low confidence.",
            evidence,
        )

    try:
        doc_date = date.fromisoformat(str(field.value).strip())
    except ValueError:
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Could not parse {field_name} as an ISO date (YYYY-MM-DD).",
            evidence,
        )

    deadline = context.bid_deadline
    if relation == "on_or_before_deadline":
        if doc_date <= deadline:
            return _make_result(
                rule,
                context,
                "pass",
                f"{field_name} ({doc_date.isoformat()}) is on or before bid deadline "
                f"({deadline.isoformat()}).",
                evidence,
            )
        return _make_result(
            rule,
            context,
            "fail",
            f"{field_name} ({doc_date.isoformat()}) is after the bid deadline "
            f"({deadline.isoformat()}).",
            evidence,
        )

    if relation == "min_age_days":
        min_days = int(params.get("min_age_days", 0))
        age = (deadline - doc_date).days
        if age >= min_days:
            return _make_result(
                rule,
                context,
                "pass",
                f"Registration age ({age} days) meets the {min_days}-day requirement.",
                evidence,
            )
        return _make_result(
            rule,
            context,
            "fail",
            f"Registration age ({age} days) is below the {min_days}-day requirement.",
            evidence,
        )

    return _make_result(
        rule,
        context,
        "skipped",
        f"Unsupported date relation: {relation}.",
        evidence,
    )


def eval_lookup(rule: dict[str, Any], context: RuleContext) -> RuleEvaluation:
    """Verify an extracted ID against the simulated mock_gov registry."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    registry = str(params.get("registry", "")).lower()

    if not registry:
        if field_name == "gstin":
            registry = "gst"
        elif field_name == "pan":
            registry = "pan"
        elif field_name == "udyam":
            registry = "udyam"

    if registry not in {"gst", "pan", "udyam"}:
        return _make_result(
            rule, context, "skipped", f"Unsupported lookup registry: {registry}.", []
        )

    doc, field = _get_doc_field(context, doc_type, field_name)
    if doc is None or field is None or field.value is None or not str(field.value).strip():
        evidence = (
            [_doc_evidence(doc, field_name, field)] if doc is not None and field is not None else []
        )
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Cannot run simulated {registry.upper()} lookup because {field_name} is missing.",
            evidence,
        )

    evidence = [_doc_evidence(doc, field_name, field)]
    if float(field.confidence) < context.conf_threshold:
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Skipping simulated {registry.upper()} lookup verdict because {field_name} "
            "was read with low confidence.",
            evidence,
        )

    if context.registry_client is None:
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Simulated {registry.upper()} registry lookup is unavailable.",
            evidence,
        )

    identifier = str(field.value).strip().upper()
    if registry == "gst":
        lookup = context.registry_client.lookup_gst(identifier)
    elif registry == "pan":
        lookup = context.registry_client.lookup_pan(identifier)
    else:
        lookup = context.registry_client.lookup_udyam(identifier)

    if lookup.status in ("timeout", "error"):
        return _make_result(
            rule,
            context,
            "needs_review",
            f"Simulated {registry.upper()} registry lookup unavailable ({lookup.status}).",
            evidence
            + [
                {
                    "source": "registry_simulated",
                    "field": field_name,
                    "value": f"lookup_{lookup.status}",
                }
            ],
        )

    if lookup.status == "not_found":
        return _make_result(
            rule,
            context,
            "needs_review",
            f"{identifier} was not found in the simulated {registry.upper()} registry. "
            "Simulated registry response.",
            evidence
            + [
                {
                    "source": "registry_simulated",
                    "field": field_name,
                    "value": "not_found",
                }
            ],
        )

    # Record simulated response explicitly in evidence.
    if registry == "gst":
        gst_status = str(lookup.data.get("status", "")).lower()
        sim_evidence = evidence + [
            {"source": "registry_simulated", "field": "status", "value": gst_status or "unknown"}
        ]
        if gst_status == "active":
            return _make_result(
                rule,
                context,
                "pass",
                "GSTIN status is active. Simulated registry response.",
                sim_evidence,
            )
        if gst_status == "cancelled":
            return _make_result(
                rule,
                context,
                "fail",
                "GSTIN status is cancelled. Simulated registry response.",
                sim_evidence,
            )
        return _make_result(
            rule,
            context,
            "needs_review",
            "Simulated GST registry returned an unrecognized status.",
            sim_evidence,
        )

    if registry == "pan":
        is_valid = lookup.data.get("valid")
        sim_evidence = evidence + [
            {"source": "registry_simulated", "field": "valid", "value": str(is_valid).lower()}
        ]
        if is_valid is True:
            return _make_result(
                rule,
                context,
                "pass",
                "PAN record is valid. Simulated registry response.",
                sim_evidence,
            )
        if is_valid is False:
            return _make_result(
                rule,
                context,
                "fail",
                "PAN record is marked invalid. Simulated registry response.",
                sim_evidence,
            )
        return _make_result(
            rule,
            context,
            "needs_review",
            "Simulated PAN registry returned an incomplete response.",
            sim_evidence,
        )

    # Udyam lookup
    category = str(lookup.data.get("category", "unknown"))
    sim_evidence = evidence + [
        {"source": "registry_simulated", "field": "category", "value": category}
    ]
    return _make_result(
        rule,
        context,
        "pass",
        f"Udyam record found ({category}). Simulated registry response.",
        sim_evidence,
    )
