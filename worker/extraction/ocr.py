"""OCR engine abstraction and PaddleOCR wrapper for Windows CPU.

Applies the D-011 OneDNN/MKLDNN workaround before importing PaddleOCR to avoid the
PaddlePaddle 3.3.1 Windows CPU PIR NotImplementedError.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
from PIL import Image

MODEL_VERSION = "paddleocr-3.8.0/template-v1"
EXTRACTION_METHOD = "paddleocr+template"


@dataclass(frozen=True)
class OcrLine:
    """Single recognized text line from OCR."""

    text: str
    confidence: float
    page: int
    bbox: list[float] | None = None


class OcrEngine(Protocol):
    """Protocol implemented by real and fake OCR engines."""

    def read_document(self, data: bytes, ext: str) -> list[OcrLine]:
        """Run OCR across all pages of a PDF, PNG, or JPG document."""
        ...


def _normalize_bbox(raw_box: Any) -> list[float] | None:
    """Convert a 4-point polygon or [x0, y0, x1, y1] array into [x0, y0, x1, y1]."""
    if raw_box is None:
        return None
    if hasattr(raw_box, "tolist"):
        raw_box = raw_box.tolist()
    if not isinstance(raw_box, (list, tuple)) or len(raw_box) == 0:
        return None
    if len(raw_box) == 4 and all(isinstance(v, (int, float)) for v in raw_box):
        return [round(float(v), 1) for v in raw_box]
    # 4-point polygon [[x, y], ...]
    if all(isinstance(pt, (list, tuple)) and len(pt) >= 2 for pt in raw_box):
        xs = [float(pt[0]) for pt in raw_box]
        ys = [float(pt[1]) for pt in raw_box]
        return [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]
    return None


def _first_present(*candidates: Any) -> Any:
    """Return the first non-None, non-empty sequence without triggering NumPy truthiness."""
    for item in candidates:
        if item is None:
            continue
        if len(item) > 0:
            return item
    return []


def _load_pages(data: bytes, ext: str) -> list[np.ndarray]:
    """Decode PDF, PNG, or JPG bytes into RGB numpy arrays (one per page)."""
    normalized = ext.lower()
    if normalized == ".pdf":
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(data)
        try:
            pages: list[np.ndarray] = []
            for page_idx in range(len(pdf)):
                page = pdf[page_idx]
                try:
                    bitmap = page.render(scale=2.0)
                    pil_image = bitmap.to_pil().convert("RGB")
                    pages.append(np.asarray(pil_image))
                finally:
                    page.close()
            return pages
        finally:
            pdf.close()

    with Image.open(io.BytesIO(data)) as img:
        return [np.asarray(img.convert("RGB"))]


def _parse_prediction_result(res: Any, page_num: int) -> list[OcrLine]:
    """Parse PaddleOCR 3.x prediction output into OcrLine items."""
    if isinstance(res, dict):
        payload = res
    elif hasattr(res, "json"):
        raw_json = res.json
        payload = raw_json.get("res", raw_json) if isinstance(raw_json, dict) else {}
    else:
        payload = {}

    texts = _first_present(payload.get("rec_texts"), getattr(res, "rec_texts", None))
    scores = _first_present(payload.get("rec_scores"), getattr(res, "rec_scores", None))
    boxes = _first_present(
        payload.get("rec_boxes"),
        payload.get("rec_polys"),
        payload.get("dt_polys"),
        getattr(res, "rec_boxes", None),
        getattr(res, "rec_polys", None),
        getattr(res, "dt_polys", None),
    )

    lines: list[OcrLine] = []
    for idx, text in enumerate(texts):
        cleaned = str(text).strip()
        if not cleaned:
            continue
        conf = float(scores[idx]) if idx < len(scores) else 0.0
        conf = max(0.0, min(1.0, conf))
        raw_box = boxes[idx] if idx < len(boxes) else None
        lines.append(
            OcrLine(
                text=cleaned,
                confidence=conf,
                page=page_num,
                bbox=_normalize_bbox(raw_box),
            )
        )
    return lines


class PaddleOcrEngine:
    """Lazy-initialized PaddleOCR wrapper with Windows CPU OneDNN workaround (D-011)."""

    def __init__(self, lang: str = "en") -> None:
        self._lang = lang
        self._ocr: Any = None

    def _get_ocr(self) -> Any:
        if self._ocr is not None:
            return self._ocr

        # Decision D-011: disable OneDNN/MKLDNN on Windows CPU for PaddlePaddle 3.3.1.
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")
        os.environ.setdefault("FLAGS_use_mkldnn", "0")
        os.environ.setdefault("FLAGS_enable_mkldnn", "0")

        from paddleocr import PaddleOCR

        self._ocr = PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            lang=self._lang,
            enable_mkldnn=False,
        )
        return self._ocr

    def read_document(self, data: bytes, ext: str) -> list[OcrLine]:
        """Render pages and execute PaddleOCR across the document."""
        pages = _load_pages(data, ext)
        ocr = self._get_ocr()
        all_lines: list[OcrLine] = []
        for page_num, image in enumerate(pages, start=1):
            results = ocr.predict(image)
            for res in results:
                all_lines.extend(_parse_prediction_result(res, page_num))
        return all_lines
