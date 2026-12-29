import re
from typing import Any

from worker.extraction.confidence import compute_field_confidence
from worker.extraction.ocr import OcrLine

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_PAN_SEARCH_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
_GSTIN_SEARCH_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
_UDYAM_SEARCH_RE = re.compile(r"\b(UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7})\b")
_DATE_SEARCH_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

_NAME_LABELS = ("legal name", "entity name", "enterprise name", "name")
_ID_LABELS: dict[str, tuple[str, ...]] = {
    "pan": ("pan", "permanent account number"),
    "gstin": ("gstin",),
    "udyam": ("udyam registration number", "udyam"),
}
_DATE_LABELS = ("registration date", "date of incorporation", "date")


def _clean_after_label(text: str) -> str:
    if ":" in text:
        return text.split(":", 1)[1].strip()
    return ""


def _build_field(
    value: str | None,
    ocr_confidence: float,
    page: int,
    bbox: tuple[float, float, float, float] | None,
    *,
    format_valid: bool | None = None,
) -> dict[str, Any]:
    conf = compute_field_confidence(
        ocr_confidence,
        value=value,
        format_valid=format_valid,
    )
    field: dict[str, Any] = {
        "value": value,
        "confidence": conf,
        "page": max(1, page),
    }
    if format_valid is not None:
        field["format_valid"] = format_valid
    if bbox is not None:
        field["bbox"] = [float(v) for v in bbox]
    return field


def _missing_field(format_valid: bool = False) -> dict[str, Any]:
    return {
        "value": None,
        "confidence": 0.0,
        "format_valid": format_valid,
        "page": 1,
    }


def _find_after_label(
    lines: list[OcrLine],
    labels: tuple[str, ...],
) -> tuple[str | None, float, int, tuple[float, float, float, float] | None]:
    for idx, line in enumerate(lines):
        low = line.text.lower().strip()
        if any(low.startswith(lbl) for lbl in labels):
            inline = _clean_after_label(line.text)
            if inline:
                return (inline, line.confidence, line.page, line.bbox)
            if idx + 1 < len(lines):
                nxt = lines[idx + 1]
                return (nxt.text.strip(), nxt.confidence, nxt.page, nxt.bbox)
    return (None, 0.0, 1, None)


def _find_by_regex(
    lines: list[OcrLine],
    pattern: re.Pattern[str],
    *,
    uppercase: bool = True,
) -> tuple[str | None, float, int, tuple[float, float, float, float] | None]:
    for line in lines:
        hay = line.text.upper() if uppercase else line.text
        match = pattern.search(hay)
        if match:
            return (match.group(1), line.confidence, line.page, line.bbox)
    return (None, 0.0, 1, None)


def _extract_id_field(
    lines: list[OcrLine],
    field_name: str,
    search_re: re.Pattern[str],
    exact_re: re.Pattern[str],
) -> dict[str, Any]:
    # Try regex across all lines first for highest precision.
    value, conf, page, bbox = _find_by_regex(lines, search_re, uppercase=True)
    if value is not None:
        is_valid = bool(exact_re.match(value))
        return _build_field(value, conf, page, bbox, format_valid=is_valid)

    # Fall back to labeled value so malformed IDs are surfaced with low confidence.
    raw, conf, page, bbox = _find_after_label(lines, _ID_LABELS[field_name])
    if raw is not None:
        candidate = raw.upper().replace(" ", "")
        is_valid = bool(exact_re.match(candidate))
        return _build_field(candidate, conf, page, bbox, format_valid=is_valid)

    return _missing_field(format_valid=False)


def _extract_name(lines: list[OcrLine]) -> dict[str, Any]:
    val, conf, page, bbox = _find_after_label(lines, _NAME_LABELS)
    if val is None or not val.strip():
        return _missing_field(format_valid=False)
    cleaned = " ".join(val.split())
    return _build_field(cleaned, conf, page, bbox, format_valid=len(cleaned) >= 2)


def _extract_date(lines: list[OcrLine]) -> dict[str, Any]:
    value, conf, page, bbox = _find_by_regex(lines, _DATE_SEARCH_RE, uppercase=False)
    if value is not None:
        return _build_field(value, conf, page, bbox, format_valid=bool(ISO_DATE_RE.match(value)))

    raw, conf, page, bbox = _find_after_label(lines, _DATE_LABELS)
    if raw is not None:
        cleaned = raw.strip()
        return _build_field(
            cleaned, conf, page, bbox, format_valid=bool(ISO_DATE_RE.match(cleaned))
        )
    return _missing_field(format_valid=False)


def extract_fields(doc_type: str, lines: list[OcrLine]) -> dict[str, dict[str, Any]]:
    """Extract structured fields with confidence and bounding boxes for a document type."""
    if not lines:
        if doc_type == "pan_card":
            return {
                "pan": _missing_field(),
                "legal_name": _missing_field(),
                "registration_date": _missing_field(),
            }
        if doc_type == "gst_certificate":
            return {
                "gstin": _missing_field(),
                "legal_name": _missing_field(),
                "registration_date": _missing_field(),
            }
        if doc_type == "msme_udyam":
            return {
                "udyam": _missing_field(),
                "legal_name": _missing_field(),
                "registration_date": _missing_field(),
            }
        return {}

    if doc_type == "pan_card":
        return {
            "pan": _extract_id_field(lines, "pan", _PAN_SEARCH_RE, PAN_RE),
            "legal_name": _extract_name(lines),
            "registration_date": _extract_date(lines),
        }
    if doc_type == "gst_certificate":
        return {
            "gstin": _extract_id_field(lines, "gstin", _GSTIN_SEARCH_RE, GSTIN_RE),
            "legal_name": _extract_name(lines),
            "registration_date": _extract_date(lines),
        }
    if doc_type == "msme_udyam":
        return {
            "udyam": _extract_id_field(lines, "udyam", _UDYAM_SEARCH_RE, UDYAM_RE),
            "legal_name": _extract_name(lines),
            "registration_date": _extract_date(lines),
        }
    return {
        "legal_name": _extract_name(lines),
    }
