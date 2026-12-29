"""Confidence scoring helpers for extracted fields.

Formula (per ARCHITECTURE.md):
- Start from raw OCR confidence clamped to [0.0, 1.0].
- If the extracted value is missing or empty, return 0.0.
- If format validation fails, reduce confidence by FORMAT_FAILURE_PENALTY
  so uncertain fields route to `needs_review` instead of false `fail`.
- If two extraction methods disagree, reduce confidence by DISAGREEMENT_PENALTY.
"""

FORMAT_FAILURE_PENALTY = 0.35
DISAGREEMENT_PENALTY = 0.25


def compute_field_confidence(
    ocr_confidence: float,
    *,
    value: str | None,
    format_valid: bool | None = None,
    methods_agree: bool = True,
) -> float:
    """Compute final normalized field confidence in [0.0, 1.0]."""
    if value is None or not str(value).strip():
        return 0.0

    score = max(0.0, min(1.0, float(ocr_confidence)))
    if format_valid is False:
        score -= FORMAT_FAILURE_PENALTY
    if not methods_agree:
        score -= DISAGREEMENT_PENALTY
    return round(max(0.0, min(1.0, score)), 4)
