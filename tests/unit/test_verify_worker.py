import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import AuditLog, Bid, Document, Extraction, Tender, User, VerificationRun
from app.services.verify import get_verify_dispatcher
from worker.extraction.ocr import OcrLine
from worker.tasks import run_extract_document_job, run_verify_bid_job


class _CountingOcrEngine:
    def __init__(self, fail: bool = False) -> None:
        self.calls = 0
        self.fail = fail

    def read_document(self, _data: bytes, _ext: str) -> list[OcrLine]:
        self.calls += 1
        if self.fail:
            raise RuntimeError("Simulated OCR crash")
        return [
            OcrLine("SYNTHETIC PAN CARD", 0.99, 1, [40, 28, 360, 62]),
            OcrLine("PAN: ABCDE1234F", 0.98, 1, [60, 240, 260, 270]),
        ]


class _FakeStorage:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files

    def save(self, data: bytes, ext: str) -> str:
        key = f"{uuid.uuid4().hex}{ext}"
        self.files[key] = data
        return key

    def open(self, key: str):
        import io

        if key not in self.files:
            raise FileNotFoundError(key)
        return io.BytesIO(self.files[key])

    def delete(self, key: str) -> None:
        self.files.pop(key, None)


class _FakeDb:
    def __init__(self, *, users=(), tenders=(), bids=(), docs=(), runs=(), extractions=()) -> None:
        self.users = {u.id: u for u in users}
        self.tenders = {t.id: t for t in tenders}
        self.bids = {b.id: b for b in bids}
        self.docs = {d.id: d for d in docs}
        self.runs = {r.id: r for r in runs}
        self.extractions = list(extractions)
        self.audits: list[AuditLog] = []

    def get(self, model: type, ident: uuid.UUID):
        if model is User:
            return self.users.get(ident)
        if model is Tender:
            return self.tenders.get(ident)
        if model is Bid:
            return self.bids.get(ident)
        if model is Document:
            return self.docs.get(ident)
        if model is VerificationRun:
            return self.runs.get(ident)
        return None

    def scalar(self, stmt):
        text = str(stmt)
        params = stmt.compile().params
        if "FROM verification_runs" in text:
            bid_id = next((v for k, v in params.items() if "bid_id" in k), None)
            for run in self.runs.values():
                if run.bid_id == bid_id and run.status in ("queued", "running"):
                    return run
            return None
        if "FROM extractions" in text:
            doc_id = next((v for k, v in params.items() if "document_id" in k), None)
            for ext in self.extractions:
                if ext.document_id == doc_id:
                    return ext
            return None
        return None

    def scalars(self, stmt):
        text = str(stmt)
        params = stmt.compile().params
        if "FROM checks" in text:
            return []
        bid_id = next((v for k, v in params.items() if "bid_id" in k), None)
        return [d for d in self.docs.values() if d.bid_id == bid_id]

    def add(self, obj) -> None:
        if isinstance(obj, VerificationRun):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.runs[obj.id] = obj
        elif isinstance(obj, Extraction):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.extractions.append(obj)
        elif isinstance(obj, AuditLog):
            self.audits.append(obj)

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def refresh(self, _obj) -> None:
        pass


def _user(role: str) -> User:
    return User(
        id=uuid.uuid4(),
        email=f"{role}@example.com",
        password_hash=hash_password("pw"),
        role=role,
        created_at=datetime.now(UTC),
    )


def _auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


def test_verify_endpoint_returns_202_conflicts_on_active_and_checks_role() -> None:
    officer = _user("officer")
    reviewer = _user("reviewer")
    tender = Tender(
        id=uuid.uuid4(),
        title="Sample",
        deadline=datetime.now(UTC).date(),
        required_documents=["pan_card"],
        current_rule_version=2,
        created_at=datetime.now(UTC),
    )
    bid = Bid(
        id=uuid.uuid4(),
        tender_id=tender.id,
        bidder_name="Acme",
        status="draft",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db = _FakeDb(users=[officer, reviewer], tenders=[tender], bids=[bid])
    dispatched: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = []

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_verify_dispatcher] = lambda: (
        lambda r, b, a: dispatched.append((r, b, a))
    )
    client = TestClient(app)

    # Reviewer blocked.
    assert client.post(f"/api/v1/bids/{bid.id}/verify", headers=_auth(reviewer)).status_code == 403

    # Officer queues run -> 202 Accepted.
    resp = client.post(f"/api/v1/bids/{bid.id}/verify", headers=_auth(officer))
    assert resp.status_code == 202
    run_id = resp.json()["run_id"]
    assert resp.json()["status"] == "queued"
    assert len(dispatched) == 1
    assert db.runs[uuid.UUID(run_id)].rule_version == 2

    # Second verify while queued -> 409 Conflict.
    conflict = client.post(f"/api/v1/bids/{bid.id}/verify", headers=_auth(officer))
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "conflict"

    # Polling run status works for any authenticated user.
    status_resp = client.get(f"/api/v1/bids/{bid.id}/runs/{run_id}", headers=_auth(reviewer))
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "queued"
    assert status_resp.json()["rule_version"] == 2

    # Wrong bid id -> 404.
    assert (
        client.get(f"/api/v1/bids/{uuid.uuid4()}/runs/{run_id}", headers=_auth(officer)).status_code
        == 404
    )


def test_verify_endpoint_marks_run_failed_when_queue_unavailable() -> None:
    officer = _user("officer")
    bid = Bid(
        id=uuid.uuid4(),
        tender_id=uuid.uuid4(),
        bidder_name="Acme",
        status="draft",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db = _FakeDb(users=[officer], bids=[bid])

    def _broken_dispatcher(_r: uuid.UUID, _b: uuid.UUID, _a: uuid.UUID) -> None:
        raise ConnectionError("Redis unreachable")

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_verify_dispatcher] = lambda: _broken_dispatcher
    client = TestClient(app)

    resp = client.post(f"/api/v1/bids/{bid.id}/verify", headers=_auth(officer))
    assert resp.status_code == 503
    run = next(iter(db.runs.values()))
    assert run.status == "failed"
    assert db.audits[-1].action == "verification.enqueue_failed"


def test_verify_job_is_idempotent_and_skips_finished_documents() -> None:
    officer = _user("officer")
    bid = Bid(
        id=uuid.uuid4(),
        tender_id=uuid.uuid4(),
        bidder_name="Acme",
        status="draft",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    key1 = f"{uuid.uuid4().hex}.png"
    key2 = f"{uuid.uuid4().hex}.png"
    doc_done = Document(
        id=uuid.uuid4(),
        bid_id=bid.id,
        doc_type="pan_card",
        doc_type_confidence=0.98,
        storage_key=key1,
        original_name="already_done.png",
        sha256="1" * 64,
        status="extracted",
        created_at=datetime.now(UTC),
    )
    doc_new = Document(
        id=uuid.uuid4(),
        bid_id=bid.id,
        doc_type=None,
        doc_type_confidence=None,
        storage_key=key2,
        original_name="new_pan.png",
        sha256="2" * 64,
        status="uploaded",
        created_at=datetime.now(UTC),
    )
    existing_ext = Extraction(
        id=uuid.uuid4(),
        document_id=doc_done.id,
        fields={},
        method="paddleocr+template",
        model_version="paddleocr-3.8.0/template-v1",
        created_at=datetime.now(UTC),
    )
    run = VerificationRun(id=uuid.uuid4(), bid_id=bid.id, rule_version=1, status="queued")
    db = _FakeDb(
        users=[officer],
        bids=[bid],
        docs=[doc_done, doc_new],
        runs=[run],
        extractions=[existing_ext],
    )
    storage = _FakeStorage({key1: b"img1", key2: b"img2"})
    ocr = _CountingOcrEngine()

    res1 = run_verify_bid_job(db, storage, ocr, str(run.id), str(bid.id), str(officer.id))  # type: ignore[arg-type]
    assert res1 == {
        "run_id": str(run.id),
        "status": "done",
        "verdict": "draft",
        "check_count": 0,
        "extracted_count": 1,
        "skipped_count": 1,
    }
    assert ocr.calls == 1
    assert run.status == "done"
    assert doc_new.status == "extracted"
    assert bid.status == "draft"

    # Re-running a completed run is a safe no-op.
    res2 = run_verify_bid_job(db, storage, ocr, str(run.id), str(bid.id), str(officer.id))  # type: ignore[arg-type]
    assert res2 == {"run_id": str(run.id), "status": "skipped"}
    assert ocr.calls == 1

    # Single-document task also skips already-extracted docs.
    single = run_extract_document_job(db, storage, ocr, str(doc_new.id), str(officer.id))  # type: ignore[arg-type]
    assert single == {"document_id": str(doc_new.id), "status": "skipped"}
    assert ocr.calls == 1


def test_verify_job_records_failure_and_reraises_for_celery_retry() -> None:
    officer = _user("officer")
    bid = Bid(
        id=uuid.uuid4(),
        tender_id=uuid.uuid4(),
        bidder_name="Acme",
        status="draft",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    key = f"{uuid.uuid4().hex}.png"
    doc = Document(
        id=uuid.uuid4(),
        bid_id=bid.id,
        doc_type=None,
        doc_type_confidence=None,
        storage_key=key,
        original_name="bad.png",
        sha256="3" * 64,
        status="uploaded",
        created_at=datetime.now(UTC),
    )
    run = VerificationRun(id=uuid.uuid4(), bid_id=bid.id, rule_version=1, status="queued")
    db = _FakeDb(users=[officer], bids=[bid], docs=[doc], runs=[run])
    storage = _FakeStorage({key: b"bad"})
    ocr = _CountingOcrEngine(fail=True)

    try:
        run_verify_bid_job(db, storage, ocr, str(run.id), str(bid.id), str(officer.id))  # type: ignore[arg-type]
        raise AssertionError("Expected exception so Celery can retry")
    except Exception:
        pass

    assert run.status == "failed"
    assert bid.status == "draft"
    assert any(a.action == "verification.failed" for a in db.audits)
