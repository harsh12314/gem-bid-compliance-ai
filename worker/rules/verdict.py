"""Verdict aggregation rules (per ARCHITECTURE.md and DATABASE.md)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Literal

VerdictValue = Literal["compliant", "non_compliant", "pending_review"]


def _get_attr(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, Mapping):
        return item.get(key, default)
    return getattr(item, key, default)


def effective_result(check: Any) -> str:
    """Return the effective result of a check: resolved_result if set, otherwise result."""
    resolved = _get_attr(check, "resolved_result", None)
    if resolved in ("pass", "fail"):
        return str(resolved)
    return str(_get_attr(check, "result", "skipped"))


def aggregate_verdict(checks: Iterable[Any]) -> VerdictValue:
    """Aggregate individual check outcomes into a single bid verdict.

    Decision table:
    - Any mandatory check with effective result `fail` -> `non_compliant`
    - Else any check with effective result `needs_review` -> `pending_review`
    - Else -> `compliant` (optional `fail` checks act as warnings only)
    """
    has_mandatory_fail = False
    has_needs_review = False

    for check in checks:
        severity = str(_get_attr(check, "severity", "mandatory"))
        outcome = effective_result(check)
        if outcome == "fail" and severity == "mandatory":
            has_mandatory_fail = True
        elif outcome == "needs_review":
            has_needs_review = True

    if has_mandatory_fail:
        return "non_compliant"
    if has_needs_review:
        return "pending_review"
    return "compliant"
