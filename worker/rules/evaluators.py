"""Pure deterministic evaluators for each supported tender rule type.

Safety invariants (see ARCHITECTURE.md §4 and RULES.md §3):
- Never return ``fail`` when any required input field has confidence below ``conf_threshold``.
- Lookup errors, timeouts, and unknown IDs (404) always return ``needs_review`` unless
  explicitly configured otherwise.
- Every result carries plain-language reason text and traceable evidence items.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from worker.rules.models import (
    CheckResult,
    DocumentSnapshot,
    EvidenceItem,
    FieldSnapshot,
    RuleContext,
    RuleResult,
    Severity,
)


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().upper()


def _normalize_id(value: str) -> str:
    return re.sub(r"\s+", "", value).strip().upper()


def _clause_evidence(rule: dict[str, Any]) -> list[EvidenceItem]:
    clause_ref = rule.get("clause_ref")
    if clause_ref:
        return [EvidenceItem(source="tender_clause", clause_ref=str(clause_ref))]
    return []


def _doc_evidence(doc: DocumentSnapshot, field_name: str, fld: FieldSnapshot) -> EvidenceItem:
    return EvidenceItem(
        source="document",
        document_id=doc.document_id,
        field=field_name,
        page=max(1, fld.page),
        value=fld.value if fld.value is not None else "",
        confidence=round(max(0.0, min(1.0, fld.confidence)), 4),
    )


def _make_result(
    rule: dict[str, Any],
    ctx: RuleContext,
    result: RuleResult,
    reason: str,
    evidence: list[EvidenceItem],
) -> CheckResult:
    severity: Severity = "optional" if rule.get("severity") == "optional" else "mandatory"
    return CheckResult(
        rule_id=str(rule["id"]),
        rule_version=ctx.rule_version,
        severity=severity,
        result=result,
        reason=reason,
        evidence=[*evidence, *_clause_evidence(rule)],
    )


def _apply_slice(value: str, params: dict[str, Any]) -> str:
    bounds = params.get("slice")
    if (
        isinstance(bounds, (list, tuple))
        and len(bounds) == 2
        and isinstance(bounds[0], int)
        and isinstance(bounds[1], int)
    ):
        return value[bounds[0] : bounds[1]]
    return value


def _get_field_or_review(
    doc: DocumentSnapshot | None,
    doc_type: str,
    field_name: str,
    ctx: RuleContext,
    *,
    missing_doc_is_fail: bool = False,
) -> tuple[DocumentSnapshot, FieldSnapshot] | tuple[RuleResult, str, list[EvidenceItem]]:
    """Fetch a document field or return a safe needs_review / missing-doc outcome."""
    if doc is None:
        if missing_doc_is_fail:
            return "fail", f"Required document '{doc_type}' was not uploaded.", []
        return (
            "needs_review",
            f"Cannot verify rule because document '{doc_type}' is missing.",
            [],
        )

    fld = doc.fields.get(field_name)
    if fld is None or fld.value is None or not fld.value.strip():
        ev = [_doc_evidence(doc, field_name, fld)] if fld is not None else []
        return (
            "needs_review",
            f"Field '{field_name}' could not be read from '{doc_type}'.",
            ev,
        )

    if fld.confidence < ctx.conf_threshold:
        return (
            "needs_review",
            f"Cannot verify '{field_name}' because OCR confidence is below threshold.",
            [_doc_evidence(doc, field_name, fld)],
        )

    return doc, fld


def eval_presence(rule: dict[str, Any], ctx: RuleContext) -> CheckResult:
    """Verify a required document and field were submitted and read reliably."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    missing_doc_is_fail = params.get("on_missing", "fail") == "fail"

    doc = ctx.find_document(doc_type)
    resolved = _get_field_or_review(
        doc,
        doc_type,
        field_name,
        ctx,
        missing_doc_is_fail=missing_doc_is_fail,
    )
    if len(resolved) == 3:
        outcome, reason, ev = resolved
        return _make_result(rule, ctx, outcome, reason, ev)

    found_doc, fld = resolved
    return _make_result(
        rule,
        ctx,
        "pass",
        f"Field '{field_name}' is present in '{doc_type}'.",
        [_doc_evidence(found_doc, field_name, fld)],
    )


def eval_format(rule: dict[str, Any], ctx: RuleContext) -> CheckResult:
    """Validate an extracted field value against a regex pattern."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    pattern = params.get("pattern")

    doc = ctx.find_document(doc_type)
    resolved = _get_field_or_review(doc, doc_type, field_name, ctx)
    if len(resolved) == 3:
        outcome, reason, ev = resolved
        return _make_result(rule, ctx, outcome, reason, ev)

    found_doc, fld = resolved
    assert fld.value is not None
    ev = [_doc_evidence(found_doc, field_name, fld)]

    if not pattern:
        return _make_result(
            rule,
            ctx,
            "needs_review",
            f"Format rule for '{field_name}' is missing a regex pattern.",
            ev,
        )

    value = _normalize_id(fld.value)
    if re.match(str(pattern), value):
        return _make_result(
            rule,
            ctx,
            "pass",
            f"Field '{field_name}' matches the required format.",
            ev,
        )
    return _make_result(
        rule,
        ctx,
        "fail",
        f"Field '{field_name}' does not match the required format.",
        ev,
    )


def eval_cross_field(rule: dict[str, Any], ctx: RuleContext) -> CheckResult:
    """Compare two extracted fields on the same document."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    other_field = str(params.get("other_field", ""))

    doc = ctx.find_document(doc_type)
    left_res = _get_field_or_review(doc, doc_type, field_name, ctx)
    if len(left_res) == 3:
        outcome, reason, ev = left_res
        return _make_result(rule, ctx, outcome, reason, ev)

    right_res = _get_field_or_review(doc, doc_type, other_field, ctx)
    if len(right_res) == 3:
        outcome, reason, ev = right_res
        return _make_result(rule, ctx, outcome, reason, ev)

    found_doc, left_fld = left_res
    _, right_fld = right_res
    assert left_fld.value is not None and right_fld.value is not None

    left_val = _apply_slice(_normalize_text(left_fld.value), params)
    right_val = _normalize_text(right_fld.value)
    ev = [
        _doc_evidence(found_doc, field_name, left_fld),
        _doc_evidence(found_doc, other_field, right_fld),
    ]

    if left_val == right_val:
        return _make_result(
            rule,
            ctx,
            "pass",
            f"Field '{field_name}' matches '{other_field}' on '{doc_type}'.",
            ev,
        )
    return _make_result(
        rule,
        ctx,
        "fail",
        f"Field '{field_name}' does not match '{other_field}' on '{doc_type}'.",
        ev,
    )


def eval_cross_document(rule: dict[str, Any], ctx: RuleContext) -> CheckResult:
    """Compare a field (or substring slice) across two different documents."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    match_doc_type = str(params.get("match_doc", ""))
    match_field = str(params.get("match_field", ""))

    left_doc = ctx.find_document(doc_type)
    left_res = _get_field_or_review(left_doc, doc_type, field_name, ctx)
    if len(left_res) == 3:
        outcome, reason, ev = left_res
        return _make_result(rule, ctx, outcome, reason, ev)

    right_doc = ctx.find_document(match_doc_type)
    right_res = _get_field_or_review(right_doc, match_doc_type, match_field, ctx)
    if len(right_res) == 3:
        outcome, reason, ev = right_res
        return _make_result(rule, ctx, outcome, reason, ev)

    l_doc, l_fld = left_res
    r_doc, r_fld = right_res
    assert l_fld.value is not None and r_fld.value is not None

    is_id = field_name in {"pan", "gstin", "udyam"} or match_field in {"pan", "gstin", "udyam"}
    raw_left = _normalize_id(l_fld.value) if is_id else _normalize_text(l_fld.value)
    raw_right = _normalize_id(r_fld.value) if is_id else _normalize_text(r_fld.value)
    left_val = _apply_slice(raw_left, params)

    ev = [
        _doc_evidence(l_doc, field_name, l_fld),
        _doc_evidence(r_doc, match_field, r_fld),
    ]

    if left_val == raw_right:
        return _make_result(
            rule,
            ctx,
            "pass",
            f"'{field_name}' on '{doc_type}' matches '{match_field}' on '{match_doc_type}'.",
            ev,
        )
    return _make_result(
        rule,
        ctx,
        "fail",
        f"'{field_name}' on '{doc_type}' does not match '{match_field}' on '{match_doc_type}'.",
        ev,
    )


def eval_date(rule: dict[str, Any], ctx: RuleContext) -> CheckResult:
    """Compare an extracted ISO date against the tender deadline or a target date (D-008)."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    op = str(params.get("op", "lte"))
    compare_to = params.get("compare_to", "bid_deadline")

    doc = ctx.find_document(doc_type)
    resolved = _get_field_or_review(doc, doc_type, field_name, ctx)
    if len(resolved) == 3:
        outcome, reason, ev = resolved
        return _make_result(rule, ctx, outcome, reason, ev)

    found_doc, fld = resolved
    assert fld.value is not None
    ev = [_doc_evidence(found_doc, field_name, fld)]

    try:
        extracted_date = date.fromisoformat(fld.value.strip())
    except ValueError:
        return _make_result(
            rule,
            ctx,
            "needs_review",
            f"Could not parse '{field_name}' as a valid ISO date.",
            ev,
        )

    if compare_to == "bid_deadline":
        target_date = ctx.tender_deadline
        target_label = "the bid deadline"
    else:
        try:
            target_date = date.fromisoformat(str(compare_to))
            target_label = str(compare_to)
        except ValueError:
            target_date = None
            target_label = str(compare_to)

    if target_date is None:
        return _make_result(
            rule,
            ctx,
            "needs_review",
            "Target comparison date is unavailable for this date rule.",
            ev,
        )

    comparisons = {
        "lte": extracted_date <= target_date,
        "lt": extracted_date < target_date,
        "gte": extracted_date >= target_date,
        "gt": extracted_date > target_date,
    }
    if op not in comparisons:
        return _make_result(
            rule,
            ctx,
            "needs_review",
            f"Unsupported date comparison operator '{op}'.",
            ev,
        )

    if comparisons[op]:
        return _make_result(
            rule,
            ctx,
            "pass",
            f"Date '{field_name}' ({extracted_date.isoformat()}) satisfies {op} {target_label}.",
            ev,
        )
    return _make_result(
        rule,
        ctx,
        "fail",
        f"Date '{field_name}' ({extracted_date.isoformat()}) fails {op} {target_label}.",
        ev,
    )


def eval_lookup(rule: dict[str, Any], ctx: RuleContext) -> CheckResult:
    """Compare an extracted ID against the simulated government registry (always labelled)."""
    doc_type = str(rule.get("doc_type", ""))
    field_name = str(rule.get("field", ""))
    params = rule.get("params") or {}
    registry_kind = str(params.get("registry", "")).lower()
    if not registry_kind:
        registry_kind = {"gstin": "gst", "pan": "pan", "udyam": "udyam"}.get(field_name, "")

    doc = ctx.find_document(doc_type)
    resolved = _get_field_or_review(doc, doc_type, field_name, ctx)
    if len(resolved) == 3:
        outcome, reason, ev = resolved
        return _make_result(rule, ctx, outcome, reason, ev)

    found_doc, fld = resolved
    assert fld.value is not None
    ev = [_doc_evidence(found_doc, field_name, fld)]
    lookup_id = _normalize_id(fld.value)

    if registry_kind == "gst":
        resp = ctx.registry_client.lookup_gst(lookup_id)
    elif registry_kind == "pan":
        resp = ctx.registry_client.lookup_pan(lookup_id)
    elif registry_kind == "udyam":
        resp = ctx.registry_client.lookup_udyam(lookup_id)
    else:
        return _make_result(
            rule,
            ctx,
            "needs_review",
            f"Unsupported registry lookup type for field '{field_name}'.",
            ev,
        )

    if resp.status == "unavailable":
        return _make_result(
            rule,
            ctx,
            "needs_review",
            resp.reason or "Simulated registry lookup is unavailable.",
            ev,
        )

    if resp.status == "not_found":
        on_not_found = params.get("on_not_found", "needs_review")
        outcome: RuleResult = "fail" if on_not_found == "fail" else "needs_review"
        return _make_result(
            rule,
            ctx,
            outcome,
            f"'{lookup_id}' was not found in the simulated {registry_kind.upper()} registry.",
            [*ev, EvidenceItem(source="registry_simulated", field=field_name, value="not_found")],
        )

    data = resp.data or {}
    reg_ev = EvidenceItem(
        source="registry_simulated",
        field=field_name,
        value=str(data.get("status", "valid" if data.get("valid") else "found")),
    )
    all_ev = [*ev, reg_ev]

    if registry_kind == "gst":
        if data.get("status") == "active":
            return _make_result(
                rule,
                ctx,
                "pass",
                "GSTIN is active in the simulated registry.",
                all_ev,
            )
        return _make_result(
            rule,
            ctx,
            "fail",
            "GSTIN is cancelled in the simulated registry.",
            all_ev,
        )

    if registry_kind == "pan":
        if data.get("valid") is True:
            return _make_result(
                rule,
                ctx,
                "pass",
                "PAN is valid in the simulated registry.",
                all_ev,
            )
        return _make_result(
            rule,
            ctx,
            "fail",
            "PAN is marked invalid in the simulated registry.",
            all_ev,
        )

    # Udyam
    return _make_result(
        rule,
        ctx,
        "pass",
        "Udyam number was found in the simulated registry.",
        all_ev,
    )
