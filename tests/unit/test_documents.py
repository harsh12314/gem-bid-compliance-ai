import hashlib
import io
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.errors import AppError
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import AuditLog, Bid, Document, Extraction, User
from app.services.documents import MAX_UPLOAD_BYTES, sanitize_filename, upload_document
from app.services.storage import LocalStorageBackend, get_storage

VALID_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF"
VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
VALID_JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 16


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
    def __init__(
        self,
        users: list[User],
        bids: list[Bid] | None = None,
        documents: list[Document] | None = None,
        extractions: list[Extraction] | None = None,
    ) -> None:
        self.users = {u.id: u for u in users}
        self.bids = {b.id: b for b in (bids or [])}
        self.documents = {d.id: d for d in (documents or [])}
        self.extractions = list(extractions or [])
        self.audit_logs: list[AuditLog] = []
        self._last_doc: Document | None = None

    def get(self, model: type, ident: uuid.UUID) -> object | None:
        if model is User:
            return self.users.get(ident)
        if model is Bid:
            return self.bids.get(ident)
        if model is Document:
            return self.documents.get(ident)
        return None

    def scalar(self, stmt: object) -> object | None:
        stmt_text = str(stmt)
        if "FROM documents" in stmt_text and "sha256" in stmt_text:
            params = stmt.compile().params  # type: ignore[attr-defined]
            bid_id = next((v for k, v in params.items() if "bid_id" in k), None)
            sha = next((v for k, v in params.items() if "sha256" in k), None)
            for doc in self.documents.values():
                if doc.bid_id == bid_id and doc.sha256 == sha:
                    return doc
            return None
        if "FROM extractions" in stmt_text:
            params = stmt.compile().params  # type: ignore[attr-defined]
            doc_id = next((v for k, v in params.items() if "document_id" in k), None)
            matches = [e for e in self.extractions if e.document_id == doc_id]
            return matches[-1] if matches else None
        return None

    def scalars(self, stmt: object) -> list[Document]:
        params = stmt.compile().params  # type: ignore[attr-defined]
        bid_id = next((v for k, v in params.items() if "bid_id" in k), None)
        return [d for d in self.documents.values() if d.bid_id == bid_id]

    def add(self, obj: object) -> None:
        now = datetime.now(UTC)
        if isinstance(obj, Document):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = now
            self.documents[obj.id] = obj
            self._last_doc = obj
        elif isinstance(obj, AuditLog):
            self.audit_logs.append(obj)

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        if self._last_doc is not None:
            self.documents.pop(self._last_doc.id, None)

    def refresh(self, _obj: object) -> None:
        pass


def _make_bid() -> Bid:
    now = datetime.now(UTC)
    return Bid(
        id=uuid.uuid4(),
        tender_id=uuid.uuid4(),
        bidder_name="Synthetic Corp",
        status="draft",
        created_at=now,
        updated_at=now,
    )


def _make_client(fake_db: _FakeDb, storage: LocalStorageBackend) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_storage] = lambda: storage
    return TestClient(app)


def test_local_storage_save_open_delete_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalStorageBackend(tmp_path)
    key = storage.save(VALID_PNG, ".png")
    assert key.endswith(".png")
    assert (tmp_path / key).is_file()

    with storage.open(key) as fh:
        assert fh.read() == VALID_PNG

    storage.delete(key)
    assert not (tmp_path / key).exists()

    with pytest.raises(ValueError):
        storage.open("../secret.txt")
    with pytest.raises(ValueError):
        storage.delete("..\\secret.txt")
    with pytest.raises(ValueError):
        storage.save(b"abc", ".exe")


def test_sanitize_filename_strips_paths_and_unsafe_chars() -> None:
    assert sanitize_filename(r"C:\fakepath\my pan?.pdf") == "my pan_.pdf"
    assert sanitize_filename("../../etc/passwd.png") == "passwd.png"
    assert sanitize_filename(None) == "document"


def test_upload_document_and_duplicate_returns_409(tmp_path: Path) -> None:
    officer = _make_user("officer")
    bid = _make_bid()
    db = _FakeDb([officer], [bid])
    storage = LocalStorageBackend(tmp_path)
    client = _make_client(db, storage)

    resp = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("pan_card.png", io.BytesIO(VALID_PNG), "image/png")},
        data={"doc_type": "pan_card"},
        headers=_auth_header(officer),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["doc_type"] == "pan_card"
    assert body["status"] == "uploaded"
    assert body["sha256"] == hashlib.sha256(VALID_PNG).hexdigest()
    assert len(db.audit_logs) == 1
    assert db.audit_logs[0].action == "document.uploaded"

    # Uploading identical bytes for the same bid must return 409 without saving a second file.
    dup = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("pan_copy.png", io.BytesIO(VALID_PNG), "image/png")},
        headers=_auth_header(officer),
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "conflict"
    assert len(list(tmp_path.iterdir())) == 1


def test_upload_rejects_bad_type_magic_bytes_empty_and_oversized(tmp_path: Path) -> None:
    officer = _make_user("officer")
    bid = _make_bid()
    db = _FakeDb([officer], [bid])
    storage = LocalStorageBackend(tmp_path)

    with pytest.raises(AppError) as bad_ext:
        upload_document(db, storage, bid.id, "script.exe", b"MZ", None, officer)  # type: ignore[arg-type]
    assert bad_ext.value.status_code == 400

    with pytest.raises(AppError) as empty:
        upload_document(db, storage, bid.id, "empty.pdf", b"", None, officer)  # type: ignore[arg-type]
    assert empty.value.status_code == 400

    with pytest.raises(AppError) as bad_magic:
        upload_document(db, storage, bid.id, "fake.pdf", b"not a pdf", None, officer)  # type: ignore[arg-type]
    assert bad_magic.value.status_code == 422

    with pytest.raises(AppError) as too_big:
        upload_document(
            db,  # type: ignore[arg-type]
            storage,
            bid.id,
            "huge.pdf",
            b"%PDF-" + b"0" * MAX_UPLOAD_BYTES,
            None,
            officer,
        )
    assert too_big.value.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_rbac_upload_and_authenticated_file_stream(tmp_path: Path) -> None:
    officer = _make_user("officer")
    reviewer = _make_user("reviewer")
    admin = _make_user("admin")
    bid = _make_bid()
    db = _FakeDb([officer, reviewer, admin], [bid])
    storage = LocalStorageBackend(tmp_path)
    client = _make_client(db, storage)

    # Unauthenticated request rejected.
    unauth = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("doc.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    assert unauth.status_code == 401

    # Reviewer cannot upload.
    rev_upload = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("doc.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
        headers=_auth_header(reviewer),
    )
    assert rev_upload.status_code == 403

    # Admin can upload (admin inherits officer permissions).
    adm_upload = client.post(
        f"/api/v1/bids/{bid.id}/documents",
        files={"file": ("doc.jpg", io.BytesIO(VALID_JPG), "image/jpeg")},
        headers=_auth_header(admin),
    )
    assert adm_upload.status_code == 201
    doc_id = adm_upload.json()["id"]

    # Reviewer can still view the file via authenticated endpoint.
    file_resp = client.get(f"/api/v1/documents/{doc_id}/file", headers=_auth_header(reviewer))
    assert file_resp.status_code == 200
    assert file_resp.content == VALID_JPG
    assert file_resp.headers["x-content-type-options"] == "nosniff"
    assert file_resp.headers["content-type"] == "image/jpeg"

    # Unauthenticated file download rejected.
    assert client.get(f"/api/v1/documents/{doc_id}/file").status_code == 401


def test_list_get_and_extraction_routes(tmp_path: Path) -> None:
    officer = _make_user("officer")
    bid = _make_bid()
    storage = LocalStorageBackend(tmp_path)
    key = storage.save(VALID_PDF, ".pdf")
    doc = Document(
        id=uuid.uuid4(),
        bid_id=bid.id,
        doc_type="gst_certificate",
        doc_type_confidence=0.97,
        storage_key=key,
        original_name="gst.pdf",
        sha256=hashlib.sha256(VALID_PDF).hexdigest(),
        status="extracted",
        created_at=datetime.now(UTC),
    )
    db = _FakeDb([officer], [bid], [doc])
    client = _make_client(db, storage)

    listed = client.get(f"/api/v1/bids/{bid.id}/documents", headers=_auth_header(officer))
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    meta = client.get(f"/api/v1/documents/{doc.id}", headers=_auth_header(officer))
    assert meta.status_code == 200
    assert meta.json()["original_name"] == "gst.pdf"

    # Missing extraction returns 404.
    no_ext = client.get(f"/api/v1/documents/{doc.id}/extraction", headers=_auth_header(officer))
    assert no_ext.status_code == 404

    # Extraction matching extraction.schema.json is returned cleanly.
    db.extractions.append(
        Extraction(
            id=uuid.uuid4(),
            document_id=doc.id,
            method="paddleocr+template",
            model_version="paddleocr-3.8.0/template-v1",
            fields={
                "gstin": {
                    "value": "36ABCDE1234F1Z5",
                    "confidence": 0.64,
                    "format_valid": True,
                    "page": 1,
                    "bbox": [120, 240, 380, 270],
                }
            },
            created_at=datetime.now(UTC),
        )
    )
    ext_resp = client.get(f"/api/v1/documents/{doc.id}/extraction", headers=_auth_header(officer))
    assert ext_resp.status_code == 200
    assert ext_resp.json()["fields"]["gstin"]["confidence"] == 0.64
