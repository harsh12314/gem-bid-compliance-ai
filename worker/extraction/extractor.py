"""Structured field extraction from OCR lines matching extraction.schema.json."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from worker.extraction.classifier import classify_document
from worker.extraction.confidence import compute_field_confidence
from worker.extraction.ocr import EXTRACTION_METHOD, MODEL_VERSION, OcrLine
from worker.extraction.validators import (
    DATE_SEARCH_RE,
    GSTIN_SEARCH_RE,
    PAN_SEARCH_RE,
    UDYAM_SEARCH_RE,
    normalize_id,
    validate_field_format,
)

_EXPECTED_FIELDS: dict[str, tuple[str, ...]] = {
    "pan_card": ("pan", "legal_name", "registration_date"),
    "gst_certificate": ("gstin", "legal_name", "registration_date"),
    "msme_udyam": ("udyam", "legal_name", "registration_date"),
    "other": (),
}

_LABEL_PATTERNS: dict[str, tuple[str, ...]] = {
    "pan": ("pan", "permanent account number"),
    "gstin": ("gstin", "gst identification number"),
    "udyam": ("udyam registration number", "udyam number", "udyam"),
    "legal_name": ("legal name", "enterprise name", "entity name", "name"),
    "registration_date": ("registration date", "date of incorporation", "date of registration"),
}

_ID_SEARCH_PATTERNS: dict[str, re.Pattern[str]] = {
    "pan": PAN_SEARCH_RE,
    "gstin": GSTIN_SEARCH_RE,
    "udyam": UDYAM_SEARCH_RE,
    "registration_date": DATE_SEARCH_RE,
}


def _extract_by_label(
    lines: Sequence[OcrLine],
    field_name: str,
) -> tuple[str, OcrLine] | None:
    """Find a field value on the same line after a label or on the immediately following line."""
    labels = _LABEL_PATTERNS.get(field_name, ())
    for idx, line in enumerate(lines):
        raw = line.text.strip()
        lowered = raw.lower()

        if ":" in raw:
            left, right = raw.split(":", 1)
            left_clean = left.strip().lower()
            if left_clean in labels:
                value = right.strip()
                if value:
                    return value, line
                if idx + 1 < len(lines):
                    next_line = lines[idx + 1]
                    return next_line.text.strip(), next_line
        elif lowered.rstrip(":") in labels and idx + 1 < len(lines):
            next_line = lines[idx + 1]
            return next_line.text.strip(), next_line

    return None


def _extract_by_regex(
    lines: Sequence[OcrLine],
    field_name: str,
) -> tuple[str, OcrLine] | None:
    """Scan OCR lines for a pattern match for structured ID/date fields."""
    pattern = _ID_SEARCH_PATTERNS.get(field_name)
    if pattern is None:
        return None
    for line in lines:
        match = pattern.search(line.text.upper())
        if match:
            return match.group(1), line
    return None


def _build_field(
    field_name: str,
    label_hit: tuple[str, OcrLine] | None,
    regex_hit: tuple[str, OcrLine] | None,
) -> dict[str, Any]:
    """Combine template-label and regex extraction hits into a contract-compliant field."""
    if label_hit is None and regex_hit is None:
        return {"value": None, "confidence": 0.0, "format_valid": False, "page": 1}

    methods_agree = True
    if label_hit is not None and regex_hit is not None:
        label_val = normalize_id(label_hit[0]) if field_name != "legal_name" else label_hit[0]
        regex_val = normalize_id(regex_hit[0])
        methods_agree = label_val == regex_val
        chosen_value, chosen_line = label_hit
    elif label_hit is not None:
        chosen_value, chosen_line = label_hit
    else:
        assert regex_hit is not None
        chosen_value, chosen_line = regex_hit

    if field_name in {"pan", "gstin", "udyam"}:
        normalized_value = normalize_id(chosen_value)
    else:
        normalized_value = chosen_value.strip()

    format_valid = validate_field_format(field_name, normalized_value)
    confidence = compute_field_confidence(
        chosen_line.confidence,
        format_valid=format_valid,
        methods_agree=methods_agree,
    )

    result: dict[str, Any] = {
        "value": normalized_value,
        "confidence": confidence,
        "format_valid": format_valid,
        "page": max(1, chosen_line.page),
    }
    if chosen_line.bbox is not None:
        result["bbox"] = chosen_line.bbox
    return result


def extract_document(
    document_id: str,
    lines: Sequence[OcrLine],
    *,
    doc_type_hint: str | None = None,
    method: str = EXTRACTION_METHOD,
    model_version: str = MODEL_VERSION,
) -> dict[str, Any]:
    """Classify and extract structured fields matching docs/contracts/extraction.schema.json."""
    detected_type, detected_conf = classify_document(lines)
    effective_type = detected_type if detected_type != "other" else (doc_type_hint or "other")
    effective_conf = detected_conf if detected_type != "other" else (0.0 if not lines else 0.3)

    expected = _EXPECTED_FIELDS.get(effective_type, ())
    fields: dict[str, dict[str, Any]] = {}

    for field_name in expected:
        label_hit = _extract_by_label(lines, field_name)
        regex_hit = _extract_by_regex(lines, field_name)
        fields[field_name] = _build_field(field_name, label_hit, regex_hit)

    if effective_type == "other":
        for field_name in ("pan", "gstin", "udyam", "registration_date"):
            regex_hit = _extract_by_regex(lines, field_name)
            if regex_hit is not None:
                fields[field_name] = _build_field(field_name, None, regex_hit)

    return {
        "document_id": document_id,
        "doc_type": effective_type,
        "doc_type_confidence": effective_conf,
        "method": method,
        "model_version": model_version,
        "fields": fields,
    }
