"""Format validators for extracted Indian procurement document fields."""

from __future__ import annotations

import re
from datetime import date

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Search variants used when scanning raw OCR text lines.
PAN_SEARCH_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
GSTIN_SEARCH_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
UDYAM_SEARCH_RE = re.compile(r"\b(UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7})\b")
DATE_SEARCH_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def normalize_id(value: str) -> str:
    """Uppercase and strip whitespace from an identifier value."""
    return re.sub(r"\s+", "", value).upper()


def validate_field_format(field_name: str, value: str | None) -> bool:
    """Validate an extracted field value against its expected format."""
    if value is None or not value.strip():
        return False

    cleaned = value.strip()
    if field_name == "pan":
        return bool(PAN_RE.match(normalize_id(cleaned)))
    if field_name == "gstin":
        return bool(GSTIN_RE.match(normalize_id(cleaned)))
    if field_name == "udyam":
        return bool(UDYAM_RE.match(normalize_id(cleaned)))
    if field_name == "registration_date":
        if not ISO_DATE_RE.match(cleaned):
            return False
        try:
            date.fromisoformat(cleaned)
        except ValueError:
            return False
        return True
    if field_name == "legal_name":
        return len(cleaned) >= 2
    return True
