"""Rule evaluator registry, runner, and deterministic verdict aggregation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from worker.rules.evaluators import (
    eval_cross_document,
    eval_cross_field,
    eval_date,
    eval_format,
    eval_lookup,
    eval_presence,
)
from worker.rules.models import CheckResult, RuleContext

EvaluatorFn = Callable[[dict[str, Any], RuleContext], CheckResult]

RULE_EVALUATORS: dict[str, EvaluatorFn] = {
    "presence": eval_presence,
    "format": eval_format,
    "cross_field": eval_cross_field,
    "cross_document": eval_cross_document,
    "date": eval_date,
    "lookup": eval_lookup,
}


def evaluate_rule(rule: dict[str, Any], ctx: RuleContext) -> CheckResult:
    """Evaluate a single rule dictionary using its registered pure evaluator."""
    rule_type = str(rule.get("type", ""))
    evaluator = RULE_EVALUATORS.get(rule_type)
    if evaluator is None:
        severity = "optional" if rule.get("severity") == "optional" else "mandatory"
        return CheckResult(
            rule_id=str(rule.get("id", "UNKNOWN")),
            rule_version=ctx.rule_version,
            severity=severity,  # type: ignore[arg-type]
            result="needs_review",
            reason=f"Unsupported rule type '{rule_type}'.",
            evidence=[],
        )
    return evaluator(rule, ctx)


def evaluate_all_rules(
    rules: Sequence[dict[str, Any]],
    ctx: RuleContext,
) -> list[CheckResult]:
    """Evaluate all rules in order and return their check results."""
    return [evaluate_rule(rule, ctx) for rule in rules]


def aggregate_verdict(checks: Sequence[tuple[str, str, str | None]]) -> str:
    """Aggregate bid verdict from ``(severity, result, resolved_result)`` tuples.

    Effective result is ``resolved_result`` when reviewed, otherwise ``result``.
    Only mandatory rules affect the bid verdict; optional rules add warnings only.
    - Any mandatory ``fail`` -> ``non_compliant``
    - Else any mandatory ``needs_review`` -> ``pending_review``
    - Else (with at least one check) -> ``compliant``
    - No checks -> ``draft``
    """
    if not checks:
        return "draft"

    has_mandatory_fail = False
    has_mandatory_review = False

    for severity, result, resolved_result in checks:
        if severity != "mandatory":
            continue
        effective = resolved_result if resolved_result is not None else result
        if effective == "fail":
            has_mandatory_fail = True
        elif effective == "needs_review":
            has_mandatory_review = True

    if has_mandatory_fail:
        return "non_compliant"
    if has_mandatory_review:
        return "pending_review"
    return "compliant"
