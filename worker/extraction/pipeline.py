from typing import Any
from uuid import UUID

from worker.extraction.classifier import classify_document
from worker.extraction.extractor import extract_fields
from worker.extraction.ocr import OcrRunner, run_ocr

EXTRACTION_METHOD = "paddleocr+template"
MODEL_VERSION = "paddleocr-3.8/pp-ocrv4-template-v1"
_VALID_DOC_TYPES = frozenset({"pan_card", "gst_certificate", "msme_udyam", "other"})


def extract_document(
    document_id: UUID | str,
    data: bytes,
    suffix: str,
    *,
    hint_doc_type: str | None = None,
    ocr_fn: OcrRunner = run_ocr,
) -> dict[str, Any]:
    """Run OCR, classify document type, and extract fields matching extraction.schema.json."""
    lines = ocr_fn(data, suffix)
    detected_type, detected_conf = classify_document(lines)

    if detected_type == "other" and hint_doc_type in _VALID_DOC_TYPES:
        doc_type = str(hint_doc_type)
        doc_type_conf = detected_conf
    else:
        doc_type = detected_type
        doc_type_conf = detected_conf

    fields = extract_fields(doc_type, lines)
    return {
        "document_id": str(document_id),
        "doc_type": doc_type,
        "doc_type_confidence": doc_type_conf,
        "method": EXTRACTION_METHOD,
        "model_version": MODEL_VERSION,
        "fields": fields,
    }
