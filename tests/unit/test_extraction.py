import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import AuditLog, Document, Extraction, User
from app.schemas.documents import ExtractionResponse
from app.services.extraction import get_ocr_engine
from app.services.storage import LocalStorageBackend, get_storage
from worker.extraction.classifier import classify_document
from worker.extraction.confidence import compute_field_confidence
from worker.extraction.extractor import extract_document
from worker.extraction.ocr import OcrLine
from worker.extraction.validators import validate_field_format

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class _FakeOcrEngine:
    def __init__(self, lines: list[OcrLine], fail: bool = False) -> None:
        self._lines = lines
        self._fail = fail

    def read_document(self, _data: bytes, _ext: str) -> list[OcrLine]:
        if self._fail:
            raise RuntimeError("OCR engine failure")
        return self._lines


def _pan_lines() -> list[OcrLine]:
    return [
        OcrLine("SYNTHETIC PAN CARD", 0.99, 1, [40, 28, 360, 62]),
        OcrLine("Entity Name:", 0.98, 1, [60, 160, 200, 184]),
        OcrLine("SAMPLE 01 TRADERS PVT LTD", 0.97, 1, [60, 188, 420, 214]),
        OcrLine("PAN:", 0.99, 1, [60, 248, 120, 272]),
        OcrLine("ABCDE1234F", 0.95, 1, [60, 276, 240, 302]),
        OcrLine("Date of Incorporation:", 0.99, 1, [60, 336, 280, 360]),
        OcrLine("2020-07-23", 0.96, 1, [60, 364, 210, 390]),
    ]


def _gst_lines() -> list[OcrLine]:
    return [
        OcrLine("SYNTHETIC GST REGISTRATION CERTIFICATE", 0.99, 1, [40, 28, 600, 62]),
        OcrLine("Legal Name: DEMO 02 SYSTEMS LLP", 0.94, 1, [60, 160, 480, 186]),
        OcrLine("GSTIN: 36ABCDE1234F1Z5", 0.64, 1, [60, 248, 380, 274]),
        OcrLine("Registration Date: 2021-05-12", 0.92, 1, [60, 336, 360, 362]),
    ]


def _udyam_lines() -> list[OcrLine]:
    return [
        OcrLine("SYNTHETIC MSME / UDYAM CERTIFICATE", 0.98, 1),
        OcrLine("Enterprise Name: ALPHA 03 ENTERPRISES", 0.95, 1),
        OcrLine("Udyam Registration Number:", 0.99, 1),
        OcrLine("UDYAM-TS-09-1234567", 0.93, 1),
        OcrLine("Registration Date: 2022-01-15", 0.91, 1),
    ]


def test_classifier_handles_all_doc_types() -> None:
    pan_type, pan_conf = classify_document(_pan_lines())
    assert pan_type == "pan_card" and pan_conf > 0.7

    gst_type, gst_conf = classify_document(_gst_lines())
    assert gst_type == "gst_certificate" and gst_conf > 0.7

    udyam_type, udyam_conf = classify_document(_udyam_lines())
    assert udyam_type == "msme_udyam" and udyam_conf > 0.7

    other_type, other_conf = classify_document([OcrLine("Hello world receipt", 0.9, 1)])
    assert other_type == "other" and other_conf < 0.35

    empty_type, empty_conf = classify_document([])
    assert empty_type == "other" and empty_conf == 0.0


def test_validators_check_expected_formats() -> None:
    assert validate_field_format("pan", "ABCDE1234F") is True
    assert validate_field_format("pan", "BAD-PAN") is False
    assert validate_field_format("gstin", "36ABCDE1234F1Z5") is True
    assert validate_field_format("gstin", "INVALID-GSTIN-00") is False
    assert validate_field_format("udyam", "UDYAM-TS-09-1234567") is True
    assert validate_field_format("udyam", "UDYAM-123") is False
    assert validate_field_format("registration_date", "2021-05-12") is True
    assert validate_field_format("registration_date", "2021-99-99") is False
    assert validate_field_format("pan", None) is False


def test_confidence_formula_penalizes_invalid_and_disagreement() -> None:
    clean = compute_field_confidence(0.95, format_valid=True, methods_agree=True)
    assert clean == 0.95

    bad_fmt = compute_field_confidence(0.95, format_valid=False, methods_agree=True)
    assert bad_fmt < 0.80 and bad_fmt <= 0.55

    disagree = compute_field_confidence(0.95, format_valid=True, methods_agree=False)
    assert disagree < 0.80 and disagree <= 0.70

    assert compute_field_confidence(1.5, format_valid=True) == 1.0
    assert compute_field_confidence(-0.2, format_valid=True) == 0.0


def test_extract_document_matches_contract_and_handles_empty_ocr() -> None:
    doc_id = str(uuid.uuid4())
    pan_result = extract_document(doc_id, _pan_lines())
    parsed = ExtractionResponse.model_validate(pan_result)
    assert parsed.doc_type == "pan_card"
    assert parsed.fields["pan"].value == "ABCDE1234F"
    assert parsed.fields["pan"].format_valid is True
    assert parsed.fields["pan"].bbox == [60.0, 276.0, 240.0, 302.0]
    assert parsed.fields["legal_name"].value == "SAMPLE 01 TRADERS PVT LTD"
    assert parsed.fields["registration_date"].value == "2020-07-23"

    # Empty OCR must yield zero confidence and doc_type 'other' (never fabricate values).
    empty_result = extract_document(doc_id, [])
    empty_parsed = ExtractionResponse.model_validate(empty_result)
    assert empty_parsed.doc_type == "other"
    assert empty_parsed.doc_type_confidence == 0.0
    assert empty_parsed.fields == {}

    # Low OCR confidence preserved honestly for downstream needs_review routing.
    gst_parsed = ExtractionResponse.model_validate(extract_document(doc_id, _gst_lines()))
    assert gst_parsed.doc_type == "gst_certificate"
    assert gst_parsed.fields["gstin"].value == "36ABCDE1234F1Z5"
    assert gst_parsed.fields["gstin"].confidence == 0.64


def test_extract_endpoint_persists_extraction_and_enforces_roles(tmp_path: Path) -> None:
    officer = User(
        id=uuid.uuid4(),
        email="officer@example.com",
        password_hash=hash_password("pw"),
        role="officer",
        created_at=datetime.now(UTC),
    )
    reviewer = User(
        id=uuid.uuid4(),
        email="reviewer@example.com",
        password_hash=hash_password("pw"),
        role="reviewer",
        created_at=datetime.now(UTC),
    )
    storage = LocalStorageBackend(tmp_path)
    key = storage.save(VALID_PNG, ".png")
    doc = Document(
        id=uuid.uuid4(),
        bid_id=uuid.uuid4(),
        doc_type=None,
        doc_type_confidence=None,
        storage_key=key,
        original_name="pan.png",
        sha256="a" * 64,
        status="uploaded",
        created_at=datetime.now(UTC),
    )

    class _FakeDb:
        def __init__(self) -> None:
            self.extractions: list[Extraction] = []
            self.audits: list[AuditLog] = []

        def get(self, model: type, ident: uuid.UUID) -> object | None:
            if model is User:
                return {officer.id: officer, reviewer.id: reviewer}.get(ident)
            if model is Document and ident == doc.id:
                return doc
            return None

        def add(self, obj: object) -> None:
            if isinstance(obj, Extraction):
                self.extractions.append(obj)
            elif isinstance(obj, AuditLog):
                self.audits.append(obj)

        def commit(self) -> None:
            pass

        def refresh(self, _obj: object) -> None:
            pass

    fake_db = _FakeDb()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_ocr_engine] = lambda: _FakeOcrEngine(_pan_lines())
    client = TestClient(app)

    rev_token = create_access_token(reviewer.id, reviewer.role)
    assert (
        client.post(
            f"/api/v1/documents/{doc.id}/extract",
            headers={"Authorization": f"Bearer {rev_token}"},
        ).status_code
        == 403
    )

    off_token = create_access_token(officer.id, officer.role)
    resp = client.post(
        f"/api/v1/documents/{doc.id}/extract",
        headers={"Authorization": f"Bearer {off_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["doc_type"] == "pan_card"
    assert body["fields"]["pan"]["value"] == "ABCDE1234F"
    assert doc.status == "extracted"
    assert len(fake_db.extractions) == 1
    assert fake_db.audits[-1].action == "document.extracted"
    # Ensure raw PAN value is never written into audit details.
    assert "ABCDE1234F" not in str(fake_db.audits[-1].details)

    # OCR failure sets status to 'failed' and returns 422.
    app.dependency_overrides[get_ocr_engine] = lambda: _FakeOcrEngine([], fail=True)
    fail_resp = client.post(
        f"/api/v1/documents/{doc.id}/extract",
        headers={"Authorization": f"Bearer {off_token}"},
    )
    assert fail_resp.status_code == 422
    assert doc.status == "failed"
    assert fake_db.audits[-1].action == "document.extraction_failed"


def test_parse_prediction_result_handles_numpy_arrays() -> None:
    """Regression test: PaddleOCR 3.x returns NumPy arrays for rec_boxes/rec_polys."""
    import numpy as np

    from worker.extraction.ocr import _parse_prediction_result

    fake_result = {
        "rec_texts": ["PAN:", "ABCDE1234F"],
        "rec_scores": np.array([0.99, 0.96]),
        "rec_boxes": np.array([[60, 248, 120, 272], [60, 276, 240, 302]]),
    }
    lines = _parse_prediction_result(fake_result, page_num=1)
    assert len(lines) == 2
    assert lines[1].text == "ABCDE1234F"
    assert lines[1].confidence == 0.96
    assert lines[1].bbox == [60.0, 276.0, 240.0, 302.0]
