import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import AuditLog, Document, Extraction, User
from app.schemas.documents import ExtractionResponse
from app.services.documents import run_document_extraction
from app.services.storage import LocalStorageBackend, get_storage
from worker.extraction.classifier import classify_document
from worker.extraction.confidence import (
    DISAGREEMENT_PENALTY,
    FORMAT_FAILURE_PENALTY,
    compute_field_confidence,
)
from worker.extraction.extractor import extract_fields
from worker.extraction.ocr import OcrLine
from worker.extraction.pipeline import extract_document


def _make_user(role: str) -> User:
    return User(
        id=uuid.uuid4(),
        email=f"{role}@example.com",
        password_hash=hash_password("pw"),
        role=role,
        created_at=datetime.now(UTC),
    )


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(user_id=user.id, role=user.role)
    return {"Authorization": f"Bearer {token}"}


class _FakeDb:
    def __init__(self, users: dict[uuid.UUID, User], docs: dict[uuid.UUID, Document]) -> None:
        self.users = users
        self.docs = docs
        self.added: list[object] = []

    def get(self, model: type, ident: uuid.UUID) -> object | None:
        if model is User:
            return self.users.get(ident)
        if model is Document:
            return self.docs.get(ident)
        return None

    def add(self, obj: object) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def refresh(self, _obj: object) -> None:
        pass


def test_compute_field_confidence_rules() -> None:
    assert compute_field_confidence(0.95, value=None) == 0.0
    assert compute_field_confidence(0.95, value="   ") == 0.0
    assert compute_field_confidence(0.92, value="ABCDE1234F", format_valid=True) == 0.92
    assert compute_field_confidence(0.9, value="BAD", format_valid=False) == round(
        0.9 - FORMAT_FAILURE_PENALTY, 4
    )
    assert compute_field_confidence(0.9, value="ABCDE1234F", methods_agree=False) == round(
        0.9 - DISAGREEMENT_PENALTY, 4
    )
    assert compute_field_confidence(0.2, value="BAD", format_valid=False) == 0.0


def test_classifier_identifies_all_doc_types() -> None:
    pan_lines = [
        OcrLine("SYNTHETIC PAN CARD", 0.98, (10, 10, 300, 40), 1),
        OcrLine("PAN:", 0.95, (10, 60, 80, 90), 1),
        OcrLine("ABCCD1234E", 0.96, (10, 100, 200, 130), 1),
    ]
    assert classify_document(pan_lines)[0] == "pan_card"

    gst_lines = [
        OcrLine("SYNTHETIC GST REGISTRATION CERTIFICATE", 0.97, (10, 10, 400, 40), 1),
        OcrLine("GSTIN: 36ABCCD1234E1Z5", 0.94, (10, 60, 300, 90), 1),
    ]
    assert classify_document(gst_lines)[0] == "gst_certificate"

    udyam_lines = [
        OcrLine("SYNTHETIC MSME / UDYAM CERTIFICATE", 0.96, (10, 10, 400, 40), 1),
        OcrLine("UDYAM-TS-01-1234567", 0.95, (10, 60, 300, 90), 1),
    ]
    assert classify_document(udyam_lines)[0] == "msme_udyam"

    assert classify_document([]) == ("other", 0.0)
    assert classify_document([OcrLine("Hello world", 0.9, (0, 0, 50, 20), 1)])[0] == "other"


def test_extract_fields_for_gst_and_malformed_id() -> None:
    lines = [
        OcrLine("Legal Name:", 0.95, (60, 160, 180, 180), 1),
        OcrLine("SAMPLE TRADERS PVT LTD", 0.93, (60, 190, 420, 220), 1),
        OcrLine("GSTIN:", 0.95, (60, 250, 140, 270), 1),
        OcrLine("36ABCCD1234E1Z5", 0.91, (60, 280, 320, 310), 1),
        OcrLine("Registration Date:", 0.95, (60, 340, 220, 360), 1),
        OcrLine("2021-05-14", 0.89, (60, 370, 200, 400), 1),
    ]
    fields = extract_fields("gst_certificate", lines)
    assert fields["gstin"]["value"] == "36ABCCD1234E1Z5"
    assert fields["gstin"]["format_valid"] is True
    assert fields["gstin"]["confidence"] == 0.91
    assert fields["legal_name"]["value"] == "SAMPLE TRADERS PVT LTD"
    assert fields["registration_date"]["value"] == "2021-05-14"

    bad_lines = [
        OcrLine("GSTIN: INVALID-00", 0.9, (60, 280, 320, 310), 1),
    ]
    bad_fields = extract_fields("gst_certificate", bad_lines)
    assert bad_fields["gstin"]["format_valid"] is False
    assert bad_fields["gstin"]["confidence"] < 0.80


def test_extract_document_matches_contract_and_handles_empty_ocr() -> None:
    doc_id = uuid.uuid4()
    lines = [
        OcrLine("SYNTHETIC PAN CARD", 0.99, (10, 10, 300, 40), 1),
        OcrLine("Entity Name:", 0.95, (60, 160, 180, 180), 1),
        OcrLine("DEMO 01 SYSTEMS LLP", 0.94, (60, 190, 400, 220), 1),
        OcrLine("PAN:", 0.95, (60, 250, 120, 270), 1),
        OcrLine("ABCCD1234E", 0.92, (60, 280, 240, 310), 1),
    ]
    result = extract_document(doc_id, b"fake-png", ".png", ocr_fn=lambda _d, _s: lines)
    parsed = ExtractionResponse.model_validate(result)
    assert parsed.document_id == doc_id
    assert parsed.doc_type == "pan_card"
    assert parsed.fields["pan"].value == "ABCCD1234E"
    assert parsed.fields["pan"].bbox == [60.0, 280.0, 240.0, 310.0]

    empty = extract_document(
        doc_id, b"fake-png", ".png", hint_doc_type="gst_certificate", ocr_fn=lambda _d, _s: []
    )
    parsed_empty = ExtractionResponse.model_validate(empty)
    assert parsed_empty.doc_type == "gst_certificate"
    assert parsed_empty.doc_type_confidence == 0.0
    assert parsed_empty.fields["gstin"].value is None
    assert parsed_empty.fields["gstin"].confidence == 0.0


def test_extract_endpoint_rbac_and_persistence(tmp_path) -> None:
    officer = _make_user("officer")
    reviewer = _make_user("reviewer")
    storage = LocalStorageBackend(tmp_path)
    key = storage.save(b"\x89PNG\r\n\x1a\nfake", ".png")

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
    fake_db = _FakeDb({officer.id: officer, reviewer.id: reviewer}, {doc.id: doc})

    app = create_app()
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_storage] = lambda: storage
    client = TestClient(app)

    # Reviewer cannot trigger extraction
    assert (
        client.post(
            f"/api/v1/documents/{doc.id}/extract", headers=_auth_header(reviewer)
        ).status_code
        == 403
    )

    # Direct service test with fake extractor verifies DB persistence + audit log
    def _fake_extractor(document_id, _data, _suffix, hint_doc_type=None):
        assert hint_doc_type is None
        return {
            "document_id": str(document_id),
            "doc_type": "pan_card",
            "doc_type_confidence": 0.96,
            "method": "paddleocr+template",
            "model_version": "paddleocr-3.8/template-v1",
            "fields": {
                "pan": {
                    "value": "ABCCD1234E",
                    "confidence": 0.93,
                    "format_valid": True,
                    "page": 1,
                    "bbox": [10.0, 20.0, 100.0, 40.0],
                }
            },
        }

    resp = run_document_extraction(
        fake_db,  # type: ignore[arg-type]
        doc.id,
        actor=officer,
        storage=storage,
        extractor_fn=_fake_extractor,
    )
    assert resp.doc_type == "pan_card"
    assert doc.status == "extracted"
    assert any(isinstance(x, Extraction) for x in fake_db.added)
    assert any(isinstance(x, AuditLog) and x.action == "document.extracted" for x in fake_db.added)


def test_extract_service_marks_failed_on_ocr_error(tmp_path) -> None:
    officer = _make_user("officer")
    storage = LocalStorageBackend(tmp_path)
    key = storage.save(b"\x89PNG\r\n\x1a\nfake", ".png")
    doc = Document(
        id=uuid.uuid4(),
        bid_id=uuid.uuid4(),
        doc_type=None,
        doc_type_confidence=None,
        storage_key=key,
        original_name="corrupt.png",
        sha256="b" * 64,
        status="uploaded",
        created_at=datetime.now(UTC),
    )
    fake_db = _FakeDb({officer.id: officer}, {doc.id: doc})

    def _boom(_id, _data, _suffix, hint_doc_type=None):
        raise RuntimeError("OCR engine crash")

    try:
        run_document_extraction(
            fake_db,  # type: ignore[arg-type]
            doc.id,
            actor=officer,
            storage=storage,
            extractor_fn=_boom,
        )
        raise AssertionError("Expected AppError")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 422

    assert doc.status == "failed"
    assert any(
        isinstance(x, AuditLog) and x.action == "document.extraction_failed" for x in fake_db.added
    )
