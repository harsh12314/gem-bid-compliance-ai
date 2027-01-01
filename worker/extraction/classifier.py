"""Deterministic keyword/pattern document type classifier."""

from __future__ import annotations

from collections.abc import Sequence

from worker.extraction.ocr import OcrLine
from worker.extraction.validators import GSTIN_SEARCH_RE, PAN_SEARCH_RE, UDYAM_SEARCH_RE

_KEYWORDS: dict[str, tuple[tuple[str, float], ...]] = {
    "pan_card": (
        ("pan card", 0.55),
        ("permanent account number", 0.6),
        ("income tax department", 0.45),
        ("date of incorporation", 0.25),
        ("pan:", 0.35),
    ),
    "gst_certificate": (
        ("gst registration certificate", 0.65),
        ("goods and services tax", 0.6),
        ("gstin", 0.45),
        ("registration certificate", 0.25),
    ),
    "msme_udyam": (
        ("msme / udyam", 0.65),
        ("udyam registration", 0.6),
        ("udyam", 0.45),
        ("enterprise name", 0.3),
        ("msme", 0.35),
    ),
}


def classify_document(lines: Sequence[OcrLine]) -> tuple[str, float]:
    """Classify OCR lines as pan_card, gst_certificate, msme_udyam, or other."""
    if not lines:
        return "other", 0.0

    combined = " ".join(line.text for line in lines)
    lowered = combined.lower()
    uppered = combined.upper()

    scores: dict[str, float] = {doc_type: 0.0 for doc_type in _KEYWORDS}
    for doc_type, entries in _KEYWORDS.items():
        for phrase, weight in entries:
            if phrase in lowered:
                scores[doc_type] += weight

    # Pattern bonuses distinguish documents even when headings are noisy or cropped.
    if GSTIN_SEARCH_RE.search(uppered):
        scores["gst_certificate"] += 0.4
    if UDYAM_SEARCH_RE.search(uppered):
        scores["msme_udyam"] += 0.4
    if PAN_SEARCH_RE.search(uppered) and "gstin" not in lowered:
        scores["pan_card"] += 0.35

    best_type = max(scores, key=lambda key: scores[key])
    best_score = scores[best_type]
    if best_score < 0.35:
        return "other", round(min(best_score, 0.34), 4)

    # Smooth score into [0, 0.99] so classification confidence stays realistic.
    avg_ocr_conf = sum(line.confidence for line in lines) / len(lines)
    raw_conf = min(0.99, best_score) * (0.65 + 0.35 * avg_ocr_conf)
    return best_type, round(max(0.0, min(0.99, raw_conf)), 4)
