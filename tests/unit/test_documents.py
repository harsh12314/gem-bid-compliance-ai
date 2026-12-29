import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import AuditLog, Bid, Document, Extraction, User
from app.services.documents import MAX_UPLOAD_BYTES, sanitize_filename
from app.services.storage import LocalStorageBackend, get_storage

SAMPLE_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
SAMPLE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
SAMPLE_JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"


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


class _InMemoryDb:
    def __init__(self, users: list[User], bid: Bid | None = None) -> None:
        self.users = {u.id: u for u in users}
        self.bids: dict[uuid.UUID, Bid] = {bid.id: bid} if bid else {}
        self.documents: dict[uuid.UUID, Document] = {}
        self.extractions: list[Extraction] = []
        self.audit_logs: list[AuditLog] = []

    def get(self, model: type, ident: uuid.UUID) -> object | None:
        if model is User:
            return self.users.get(ident)
        if model is Bid:
            return self.bids.get(ident)
        if model is Document:
            return self.documents.get(ident)
        return None

    def scalar(self, stmt: object) -> object | None:
        text_sql = str(stmt)
        params = stmt.compile().params  # type: ignore[attr-defined]
        if "FROM documents" in text_sql and "sha256" in text_sql:
            bid_id = next((v for k, v in params.items() if "bid_id" in k), None)
            sha = next((v for k, v in params.items() if "sha256" in k), None)
            for doc in self.documents.values():
                if doc.bid_id == bid_id and doc.sha256 == sha:
                    return doc
            return None
        if "FROM extractions" in text_sql:
            doc_id = next((v for k, v in params.items() if "document_id" in k), None)
            matches = [e for e in self.extractions if e.document_id == doc_id]
            return matches[-1] if matches else None
        return None

    def scalars(self, stmt: object) -> list[object]:
        params = stmt.compile().params  # type: ignore[attr-defined]
        bid_id = next((v for k, v in params.items() if "bid_id" in k), None)
        return [d for d in self.documents.values() if d.bid_id == bid_id]

    def add(self, obj: object) -> None:
        now = datetime.now(UTC)
        if isinstance(obj, Document):
            if obj.id is None:
                obj.id = uuid.uuid4()
            obj.created_at = now
            self.documents[obj.id] = obj
        elif isinstance(obj, AuditLog):
            self.audit_logs.append(obj)
        elif isinstance(obj, Extraction):
            if obj.id is None:
                obj.id = uuid.uuid4()
            obj.created_at = now
            self.extractions.append(obj)

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass

    def refresh(self, _obj: object) -> None:
        pass


def _make_bid() -> Bid:
    now = datetime.now(UTC)
    return Bid(
        id=uuid.uuid4(),
        tender_id=uuid.uuid4(),
        bidder_name="Sample Synthetic Pvt Ltd",
        status="draft",
        created_at=now,
        updated_at=now,
    )


def _client(db: _InMemoryDb, storage: LocalStorageBackend) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_storage] = lambda: storage
    return TestClient(app)


def test_local_storage_roundtrip_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    key = storage.save(SAMPLE_PDF, ".pdf")
    assert key.endswith(".pdf")
    assert storage.open(key) == SAMPLE_PDF

    jpg_key = storage.save(SAMPLE_JPG, ".jpeg")
    assert jpg_key.endswith(".jpg")

    storage.delete(key)
    with pytest.raises(FileNotFoundError):
        storage.open(key)

    for bad_key in ("", "../secret.pdf", "sub/file.pdf", "sub\\file.pdf", ".."):
        with pytest.raises(ValueError):
            storage.open(bad_key)

    with pytest.raises(ValueError):
        storage.save(b"data", ".exe")


def test_sanitize_filename() -> None:
    assert sanitize_filename(r"C:\fakepath\pan_card.pdf") == "pan_card.pdf"
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("bad\x00name\n.png") == "badname.png"
    assert sanitize_filename("") == "document"
    assert sanitize_filename("..") == "document"
    long_name = "a" * 250 + ".pdf"
    assert len(sanitize_filename(long_name)) <= 200
    assert sanitize_filename(long_name).endswith(".pdf")


def test_upload_pdf_png_jpg_and_duplicate_rejected(tmp_path: Path) -> None:
    officer = _make_user("officer")
    admin = _make_user("admin")
    bid = _make_bid()
    db = _InMemoryDb([officer, admin], bid)
    storage = LocalStorageBackend(tmp_path / "uploads")
    client = _client(db, storage)

    r_pdf = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("pan.pdf", SAMPLE_PDF, "application/pdf")},
        data={"doc_type": "pan_card"},
        headers=_auth_header(officer),
    )
    assert r_pdf.status_code == 201
    body = r_pdf.json()
    assert body["doc_type"] == "pan_card"
    assert body["doc_type_confidence"] == 1.0
    assert body["status"] == "uploaded"
    assert body["sha256"] == hashlib.sha256(SAMPLE_PDF).hexdigest()

    # Duplicate upload returns 409 and does NOT write a second file
    r_dup = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("pan_copy.pdf", SAMPLE_PDF, "application/pdf")},
        headers=_auth_header(officer),
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "conflict"
    assert len(list((tmp_path / "uploads").iterdir())) == 1

    # PNG and JPG also succeed; admin can act as officer
    r_png = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("gst.png", SAMPLE_PNG, "image/png")},
        headers=_auth_header(officer),
    )
    assert r_png.status_code == 201
    assert r_png.json()["doc_type"] is None

    r_jpg = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("udyam.jpg", SAMPLE_JPG, "image/jpeg")},
        headers=_auth_header(admin),
    )
    assert r_jpg.status_code == 201

    assert len(db.audit_logs) == 3
    assert all(log.action == "document.uploaded" for log in db.audit_logs)
    assert "original_name" not in (db.audit_logs[0].details or {})

    # Stored keys are random, never original filenames
    stored_names = {p.name for p in (tmp_path / "uploads").iterdir()}
    assert "pan.pdf" not in stored_names
    assert len(stored_names) == 3


def test_upload_validation_and_rbac(tmp_path: Path) -> None:
    officer = _make_user("officer")
    reviewer = _make_user("reviewer")
    bid = _make_bid()
    db = _InMemoryDb([officer, reviewer], bid)
    storage = LocalStorageBackend(tmp_path / "uploads")
    client = _client(db, storage)

    # Reviewer forbidden
    r_rev = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("pan.pdf", SAMPLE_PDF, "application/pdf")},
        headers=_auth_header(reviewer),
    )
    assert r_rev.status_code == 403

    # Unauthenticated rejected
    r_unauth = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("pan.pdf", SAMPLE_PDF, "application/pdf")},
    )
    assert r_unauth.status_code == 401

    # Disallowed extension
    r_ext = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("malware.exe", b"MZ1234", "application/octet-stream")},
        headers=_auth_header(officer),
    )
    assert r_ext.status_code == 400
    assert r_ext.json()["error"]["code"] == "validation_error"

    # Extension / magic bytes mismatch
    r_spoof = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")},
        headers=_auth_header(officer),
    )
    assert r_spoof.status_code == 422
    assert r_spoof.json()["error"]["code"] == "unprocessable"

    # Empty file
    r_empty = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("empty.pdf", b"", "application/pdf")},
        headers=_auth_header(officer),
    )
    assert r_empty.status_code == 422

    # Oversized (> 10 MB)
    big_pdf = b"%PDF-1.4" + b"0" * MAX_UPLOAD_BYTES
    r_big = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("huge.pdf", big_pdf, "application/pdf")},
        headers=_auth_header(officer),
    )
    assert r_big.status_code == 400
    assert r_big.json()["error"]["code"] == "validation_error"

    # Missing bid
    r_missing = client.post(
        f"/api/v1/bids/{uuid.uuid4()}/documents",
        files={"file": ("pan.pdf", SAMPLE_PDF, "application/pdf")},
        headers=_auth_header(officer),
    )
    assert r_missing.status_code == 404


def test_list_detail_extraction_and_authenticated_file_stream(tmp_path: Path) -> None:
    officer = _make_user("officer")
    reviewer = _make_user("reviewer")
    bid = _make_bid()
    db = _InMemoryDb([officer, reviewer], bid)
    storage = LocalStorageBackend(tmp_path / "uploads")
    client = _client(db, storage)

    uploaded = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("sample_gst.png", SAMPLE_PNG, "image/png")},
        data={"doc_type": "gst_certificate"},
        headers=_auth_header(officer),
    ).json()
    doc_id = uuid.UUID(uploaded["id"])

    # List & metadata
    lst = client.get(f"/api/v1/bids/{bid.id}/documents", headers=_auth_header(reviewer))
    assert lst.status_code == 200
    assert len(lst.json()) == 1

    meta = client.get(f"/api/v1/documents/{doc_id}", headers=_auth_header(reviewer))
    assert meta.status_code == 200
    assert meta.json()["original_name"] == "sample_gst.png"

    # Extraction 404 before worker runs
    ext_404 = client.get(f"/api/v1/documents/{doc_id}/extraction", headers=_auth_header(officer))
    assert ext_404.status_code == 404

    # Extraction conforms to schema: preserves null "value", omits unset optional keys
    db.add(
        Extraction(
            document_id=doc_id,
            method="paddleocr+template",
            model_version="paddleocr-3.8.0/template-v1",
            fields={
                "gstin": {
                    "value": "36ABCDE1234F1Z5",
                    "confidence": 0.91,
                    "format_valid": True,
                    "page": 1,
                    "bbox": [10, 20, 200, 50],
                },
                "registration_date": {
                    "value": None,
                    "confidence": 0.0,
                    "page": 1,
                },
            },
        )
    )
    ext_ok = client.get(f"/api/v1/documents/{doc_id}/extraction", headers=_auth_header(officer))
    assert ext_ok.status_code == 200
    ext_json = ext_ok.json()
    assert ext_json["document_id"] == str(doc_id)
    assert ext_json["fields"]["gstin"]["format_valid"] is True
    assert "value" in ext_json["fields"]["registration_date"]
    assert ext_json["fields"]["registration_date"]["value"] is None
    assert "format_valid" not in ext_json["fields"]["registration_date"]
    assert "bbox" not in ext_json["fields"]["registration_date"]

    # File endpoint requires authentication
    assert client.get(f"/api/v1/documents/{doc_id}/file").status_code == 401

    f_resp = client.get(f"/api/v1/documents/{doc_id}/file", headers=_auth_header(reviewer))
    assert f_resp.status_code == 200
    assert f_resp.content == SAMPLE_PNG
    assert f_resp.headers["content-type"] == "image/png"
    assert f_resp.headers["x-content-type-options"] == "nosniff"
    assert "private" in f_resp.headers["cache-control"]
