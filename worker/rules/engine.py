from datetime import date
from typing import Any

from worker.rules.registry import evaluate_rules
from worker.rules.types import ExtractedDocument, RegistryClient, RuleContext, RuleEvaluation
from worker.rules.verdict import VerdictValue, aggregate_verdict


def run_rule_engine(
    rules: list[dict[str, Any]],
    documents: dict[str, ExtractedDocument],
    *,
    bid_deadline: date,
    rule_version: int = 1,
    conf_threshold: float = 0.80,
    registry_client: RegistryClient | None = None,
) -> tuple[list[RuleEvaluation], VerdictValue]:
    """Evaluate versioned tender rules deterministically and aggregate the bid verdict."""
    context = RuleContext(
        documents=documents,
        bid_deadline=bid_deadline,
        conf_threshold=conf_threshold,
        registry_client=registry_client,
        rule_version=rule_version,
    )
    evaluations = evaluate_rules(rules, context)
    verdict = aggregate_verdict(evaluations)
    return (evaluations, verdict)
