from collections.abc import Callable
from typing import Any

from worker.rules.evaluators import (
    eval_cross_document,
    eval_cross_field,
    eval_date,
    eval_format,
    eval_lookup,
    eval_presence,
)
from worker.rules.types import RuleContext, RuleEvaluation

RuleEvaluator = Callable[[dict[str, Any], RuleContext], RuleEvaluation]

RULE_EVALUATORS: dict[str, RuleEvaluator] = {
    "presence": eval_presence,
    "format": eval_format,
    "cross_field": eval_cross_field,
    "cross_document": eval_cross_document,
    "date": eval_date,
    "lookup": eval_lookup,
}


def evaluate_rule(rule: dict[str, Any], context: RuleContext) -> RuleEvaluation:
    """Evaluate a single rule dictionary using the registered evaluator."""
    rule_type = str(rule.get("type", ""))
    evaluator = RULE_EVALUATORS.get(rule_type)
    if evaluator is None:
        severity_raw = str(rule.get("severity", "mandatory"))
        return RuleEvaluation(
            rule_id=str(rule.get("id", "UNKNOWN")),
            rule_version=context.rule_version,
            severity="optional" if severity_raw == "optional" else "mandatory",
            result="skipped",
            reason=f"Unsupported rule type: {rule_type}.",
            evidence=[],
        )
    return evaluator(rule, context)


def evaluate_rules(rules: list[dict[str, Any]], context: RuleContext) -> list[RuleEvaluation]:
    """Evaluate an ordered list of rules against the given context."""
    return [evaluate_rule(rule, context) for rule in rules]
