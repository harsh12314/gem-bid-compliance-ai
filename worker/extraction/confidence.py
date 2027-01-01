"""Confidence scoring formula for extracted fields (see ARCHITECTURE.md §5)."""

from __future__ import annotations

FORMAT_PENALTY_FACTOR = 0.4
FORMAT_FAILURE_CAP = 0.55
DISAGREEMENT_PENALTY_FACTOR = 0.65
DISAGREEMENT_CAP = 0.70


def compute_field_confidence(
    ocr_confidence: float,
    *,
    format_valid: bool,
    methods_agree: bool = True,
) -> float:
    """Compute final field confidence in [0.0, 1.0].

    Starts from OCR confidence, reduces it when format validation fails, and reduces
    it further when two extraction methods (e.g. template label vs regex scan) disagree.
    """
    score = max(0.0, min(1.0, float(ocr_confidence)))

    if not format_valid:
        score = min(score * FORMAT_PENALTY_FACTOR, FORMAT_FAILURE_CAP)

    if not methods_agree:
        score = min(score * DISAGREEMENT_PENALTY_FACTOR, DISAGREEMENT_CAP)

    return round(max(0.0, min(1.0, score)), 4)
