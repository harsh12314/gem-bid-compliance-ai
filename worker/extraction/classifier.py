import re

from worker.extraction.ocr import OcrLine

_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_GSTIN_RE = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
_UDYAM_RE = re.compile(r"\bUDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}\b")

_KEYWORDS: dict[str, tuple[str, ...]] = {
    "gst_certificate": ("gst", "gstin", "goods and services tax", "registration certificate"),
    "msme_udyam": ("udyam", "msme", "micro", "enterprise name"),
    "pan_card": ("pan", "permanent account number", "income tax", "date of incorporation"),
}


def classify_document(lines: list[OcrLine]) -> tuple[str, float]:
    """Classify a document into pan_card, gst_certificate, msme_udyam, or other."""
    if not lines:
        return ("other", 0.0)

    joined = " ".join(line.text for line in lines)
    upper = joined.upper()
    lower = joined.lower()

    scores: dict[str, float] = {
        "pan_card": 0.0,
        "gst_certificate": 0.0,
        "msme_udyam": 0.0,
    }

    # Strong pattern signals
    if _GSTIN_RE.search(upper):
        scores["gst_certificate"] += 0.65
    if _UDYAM_RE.search(upper):
        scores["msme_udyam"] += 0.65
    if _PAN_RE.search(upper):
        scores["pan_card"] += 0.55

    # Keyword signals
    for doc_type, keywords in _KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in lower)
        if hits:
            scores[doc_type] += min(0.35, hits * 0.18)

    # Prefer explicit GST/Udyam headers over plain PAN substring embedded in GSTIN.
    if _GSTIN_RE.search(upper) and "gst" in lower:
        scores["gst_certificate"] += 0.15
    if _UDYAM_RE.search(upper) and "udyam" in lower:
        scores["msme_udyam"] += 0.15

    best_type = max(scores, key=lambda k: scores[k])
    best_score = min(0.99, round(scores[best_type], 2))

    if best_score < 0.30:
        return ("other", best_score)
    return (best_type, best_score)
