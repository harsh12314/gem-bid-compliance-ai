import os
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Protocol

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class OcrLine:
    """Single recognized text line from OCR with normalized bounding box."""

    text: str
    confidence: float
    bbox: tuple[float, float, float, float]  # x0, y0, x1, y1 in page pixels
    page: int


class OcrRunner(Protocol):
    """Injectable OCR runner so tests stay fast and offline."""

    def __call__(self, data: bytes, suffix: str) -> list[OcrLine]: ...


_ocr_instance: Any | None = None


def _get_paddle_ocr() -> Any:
    """Lazily initialize a CPU-only PaddleOCR instance."""
    global _ocr_instance
    if _ocr_instance is None:
        # Work around PaddlePaddle 3.3.x oneDNN/PIR NotImplementedError on Windows CPU.
        os.environ.setdefault("FLAGS_use_mkldnn", "0")
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        from paddleocr import PaddleOCR

        try:
            _ocr_instance = PaddleOCR(
                ocr_version="PP-OCRv4",
                lang="en",
                device="cpu",
                enable_mkldnn=False,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )
        except TypeError:
            # Compatibility fallback for PaddleOCR 2.x constructor signature.
            _ocr_instance = PaddleOCR(use_angle_cls=True, lang="en", use_gpu=False, show_log=False)
    return _ocr_instance


def _poly_to_bbox(poly: Any) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for pt in poly:
        xs.append(float(pt[0]))
        ys.append(float(pt[1]))
    if not xs or not ys:
        return (0.0, 0.0, 0.0, 0.0)
    return (round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1))


def _clamp_conf(value: float) -> float:
    return round(max(0.0, min(1.0, float(value))), 4)


def _render_pages(data: bytes, suffix: str) -> list[tuple[int, np.ndarray]]:
    """Decode an image or render PDF pages into RGB numpy arrays (1-indexed page numbers)."""
    normalized = suffix.lower()
    if normalized == ".pdf":
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(data)
        pages: list[tuple[int, np.ndarray]] = []
        try:
            for idx in range(len(pdf)):
                page = pdf[idx]
                bitmap = page.render(scale=2.0)
                pil_img = bitmap.to_pil().convert("RGB")
                pages.append((idx + 1, np.array(pil_img)))
        finally:
            pdf.close()
        return pages

    with Image.open(BytesIO(data)) as img:
        return [(1, np.array(img.convert("RGB")))]


def _parse_paddle_output(raw: Any, page: int) -> list[OcrLine]:
    """Parse both PaddleOCR 3.x (predict dicts/objects) and 2.x (nested lists) outputs."""
    lines: list[OcrLine] = []
    if not raw:
        return lines

    # PaddleOCR 3.x: list of OCRResult / dict with rec_texts, rec_scores, rec_polys/dt_polys
    first = raw[0]
    if isinstance(first, dict) or hasattr(first, "get"):
        for res in raw:
            texts = res.get("rec_texts") or []
            scores = res.get("rec_scores") or []
            polys = res.get("rec_polys")
            if polys is None:
                polys = res.get("dt_polys") or []
            for idx, text in enumerate(texts):
                cleaned = str(text).strip()
                if not cleaned:
                    continue
                conf = _clamp_conf(scores[idx] if idx < len(scores) else 0.0)
                poly = polys[idx] if idx < len(polys) else []
                lines.append(
                    OcrLine(
                        text=cleaned,
                        confidence=conf,
                        bbox=_poly_to_bbox(poly),
                        page=page,
                    )
                )
        return lines

    # PaddleOCR 2.x: [[ [poly, (text, score)], ... ]]
    page_items = first if isinstance(first, list) else []
    for item in page_items:
        if not item or len(item) < 2:
            continue
        poly, rec = item[0], item[1]
        if not isinstance(rec, (list, tuple)) or len(rec) < 2:
            continue
        cleaned = str(rec[0]).strip()
        if not cleaned:
            continue
        lines.append(
            OcrLine(
                text=cleaned,
                confidence=_clamp_conf(rec[1]),
                bbox=_poly_to_bbox(poly),
                page=page,
            )
        )
    return lines


def run_ocr(data: bytes, suffix: str) -> list[OcrLine]:
    """Run CPU-only PaddleOCR on PDF, PNG, or JPG bytes and return structured lines."""
    ocr_engine = _get_paddle_ocr()
    pages = _render_pages(data, suffix)
    all_lines: list[OcrLine] = []

    for page_num, image_array in pages:
        if hasattr(ocr_engine, "predict"):
            raw = list(ocr_engine.predict(image_array))
        else:
            raw = ocr_engine.ocr(image_array, cls=True)
        all_lines.extend(_parse_paddle_output(raw, page=page_num))

    return all_lines
