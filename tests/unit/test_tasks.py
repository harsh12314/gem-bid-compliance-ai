import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import (
    AuditLog,
    Bid,
    Document,
    Extraction,
    Tender,
    User,
    VerificationRun,
)
from app.services.storage import LocalStorageBackend
from app.services.verify import enqueue_verification_run, get_verification_run
from worker.tasks import (
    MAX_RETRIES,
    RETRY_BACKOFF_SECONDS,
    execute_bid_verification,
    execute_document_extraction,
    extract_document_task,
)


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
        *,
        users: dict[uuid.UUID, User] | None = None,
        tenders: dict[uuid.UUID, Tender] | None = None,
        bids: dict[uuid.UUID, Bid] | None = None,
        docs: dict[uuid.UUID, Document] | None = None,
        extractions: list[Extraction] | None = None,
        runs: dict[uuid.UUID, VerificationRun] | None = None,
    ) -> None:
        self.users = users or {}
        self.tenders = tenders or {}
        self.bids = bids or {}
        self.docs = docs or {}
        self.extractions = list(extractions or [])
        self.runs = runs or {}
        self.added: list[object] = []
        self._scalar_result: object | None = None
        self._scalars_result: list[object] | None = None

    def get(self, model: type, ident: uuid.UUID) -> object | None:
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

    def scalar(self, stmt: object) -> object | None:
        text = str(stmt)
        if "FROM extractions" in text:
            return self.extractions[0] if self.extractions else None
        if "FROM verification_runs" in text:
            return self._scalar_result
        return self._scalar_result

    def scalars(self, stmt: object) -> list[object]:
        if "FROM checks" in str(stmt):
            return []
        if self._scalars_result is not None:
            return list(self._scalars_result)
        return list(self.docs.values())

    def add(self, obj: object) -> None:
        self.added.append(obj)
        if isinstance(obj, Extraction):
            self.extractions.append(obj)
        elif isinstance(obj, VerificationRun):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.runs[obj.id] = obj

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass

    def refresh(self, _obj: object) -> None:
        pass


def test_execute_document_extraction_is_idempotent(tmp_path) -> None:
    officer = _make_user("officer")
    storage = LocalStorageBackend(tmp_path)
    key = storage.save(b"\x89PNG\r\n\x1a\nfake", ".png")
    doc = Document(
        id=uuid.uuid4(),
        bid_id=uuid.uuid4(),
        doc_type="pan_card",
        doc_type_confidence=0.95,
        storage_key=key,
        original_name="pan.png",
        sha256="a" * 64,
        status="uploaded",
        created_at=datetime.now(UTC),
    )
    fake_db = _FakeDb(users={officer.id: officer}, docs={doc.id: doc})
    calls = 0

    def _fake_extractor(document_id, _data, _suffix, hint_doc_type=None):
        nonlocal calls
        calls += 1
        return {
            "document_id": str(document_id),
            "doc_type": "pan_card",
            "doc_type_confidence": 0.96,
            "method": "paddleocr+template",
            "model_version": "test-v1",
            "fields": {
                "pan": {"value": "ABCCD1234E", "confidence": 0.99, "format_valid": True, "page": 1}
            },
        }

    first = execute_document_extraction(
        fake_db,  # type: ignore[arg-type]
        doc.id,
        actor_id=officer.id,
        storage=storage,
        extractor_fn=_fake_extractor,
    )
    second = execute_document_extraction(
        fake_db,  # type: ignore[arg-type]
        doc.id,
        actor_id=officer.id,
        storage=storage,
        extractor_fn=_fake_extractor,
    )

    assert first["skipped"] is False
    assert second["skipped"] is True
    assert calls == 1
    assert len(fake_db.extractions) == 1

    forced = execute_document_extraction(
        fake_db,  # type: ignore[arg-type]
        doc.id,
        actor_id=officer.id,
        storage=storage,
        extractor_fn=_fake_extractor,
        force=True,
    )
    assert forced["skipped"] is False
    assert calls == 2


def test_execute_bid_verification_idempotent_and_isolates_failures(tmp_path) -> None:
    officer = _make_user("officer")
    storage = LocalStorageBackend(tmp_path)
    bid_id = uuid.uuid4()
    tender_id = uuid.uuid4()
    now = datetime.now(UTC)

    good_key = storage.save(b"\x89PNG\r\n\x1a\ngood", ".png")
    bad_key = storage.save(b"\x89PNG\r\n\x1a\nbad", ".png")

    good_doc = Document(
        id=uuid.uuid4(),
        bid_id=bid_id,
        doc_type=None,
        doc_type_confidence=None,
        storage_key=good_key,
        original_name="good.png",
        sha256="1" * 64,
        status="uploaded",
        created_at=now,
    )
    bad_doc = Document(
        id=uuid.uuid4(),
        bid_id=bid_id,
        doc_type=None,
        doc_type_confidence=None,
        storage_key=bad_key,
        original_name="bad.png",
        sha256="2" * 64,
        status="uploaded",
        created_at=now,
    )
    bid = Bid(
        id=bid_id,
        tender_id=tender_id,
        bidder_name="Sample Corp",
        status="draft",
        created_at=now,
        updated_at=now,
    )
    run = VerificationRun(
        id=uuid.uuid4(),
        bid_id=bid_id,
        rule_version=1,
        status="queued",
    )
    fake_db = _FakeDb(
        users={officer.id: officer},
        bids={bid_id: bid},
        docs={good_doc.id: good_doc, bad_doc.id: bad_doc},
        runs={run.id: run},
    )

    def _extractor(document_id, _data, _suffix, hint_doc_type=None):
        if document_id == bad_doc.id:
            raise RuntimeError("corrupt image")
        return {
            "document_id": str(document_id),
            "doc_type": "pan_card",
            "doc_type_confidence": 0.9,
            "method": "paddleocr+template",
            "model_version": "test-v1",
            "fields": {},
        }

    result = execute_bid_verification(
        fake_db,  # type: ignore[arg-type]
        run.id,
        actor_id=officer.id,
        storage=storage,
        extractor_fn=_extractor,
    )
    assert result["status"] == "done"
    assert result["processed_docs"] == 1
    assert result["failed_docs"] == 1
    assert good_doc.status == "extracted"
    assert bad_doc.status == "failed"
    assert bid.status == "pending_review"
    assert any(
        isinstance(x, AuditLog) and x.action == "verification.run_finished" for x in fake_db.added
    )

    # Re-running a completed run is a no-op
    rerun = execute_bid_verification(
        fake_db,  # type: ignore[arg-type]
        run.id,
        actor_id=officer.id,
        storage=storage,
        extractor_fn=_extractor,
    )
    assert rerun["skipped"] is True


def test_enqueue_verification_run_creates_or_conflicts() -> None:
    officer = _make_user("officer")
    now = datetime.now(UTC)
    tender = Tender(
        id=uuid.uuid4(),
        title="T1",
        deadline=now.date(),
        required_documents=["pan_card"],
        current_rule_version=3,
        created_at=now,
    )
    bid = Bid(
        id=uuid.uuid4(),
        tender_id=tender.id,
        bidder_name="Acme",
        status="draft",
        created_at=now,
        updated_at=now,
    )
    fake_db = _FakeDb(users={officer.id: officer}, tenders={tender.id: tender}, bids={bid.id: bid})
    dispatched: list[tuple[uuid.UUID, uuid.UUID]] = []

    run = enqueue_verification_run(
        fake_db,  # type: ignore[arg-type]
        bid.id,
        actor=officer,
        enqueue_fn=lambda rid, uid: dispatched.append((rid, uid)),
    )
    assert run.status == "queued"
    assert run.rule_version == 3
    assert dispatched == [(run.id, officer.id)]

    # Active run triggers 409 conflict
    fake_db._scalar_result = run
    try:
        enqueue_verification_run(
            fake_db,  # type: ignore[arg-type]
            bid.id,
            actor=officer,
            enqueue_fn=lambda rid, uid: dispatched.append((rid, uid)),
        )
        raise AssertionError("Expected 409 conflict")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 409

    # Mismatched bid_id raises 404
    try:
        get_verification_run(fake_db, uuid.uuid4(), run.id)  # type: ignore[arg-type]
        raise AssertionError("Expected 404 not_found")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 404


def test_verify_endpoints_and_async_extract() -> None:
    officer = _make_user("officer")
    reviewer = _make_user("reviewer")
    bid_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    run_id = uuid.uuid4()
    now = datetime.now(UTC)

    doc = Document(
        id=doc_id,
        bid_id=bid_id,
        doc_type=None,
        doc_type_confidence=None,
        storage_key="fake.png",
        original_name="pan.png",
        sha256="a" * 64,
        status="uploaded",
        created_at=now,
    )
    run = VerificationRun(
        id=run_id,
        bid_id=bid_id,
        rule_version=1,
        status="queued",
        started_at=None,
        finished_at=None,
    )
    fake_db = _FakeDb(
        users={officer.id: officer, reviewer.id: reviewer},
        docs={doc_id: doc},
        runs={run_id: run},
    )

    app = create_app()
    app.dependency_overrides[get_db] = lambda: fake_db
    client = TestClient(app)

    # Reviewer cannot enqueue verification
    assert (
        client.post(f"/api/v1/bids/{bid_id}/verify", headers=_auth_header(reviewer)).status_code
        == 403
    )

    with patch("app.services.verify.enqueue_verification_run", return_value=run):
        r_verify = client.post(f"/api/v1/bids/{bid_id}/verify", headers=_auth_header(officer))
    assert r_verify.status_code == 202
    assert r_verify.json() == {"run_id": str(run_id)}

    r_status = client.get(f"/api/v1/bids/{bid_id}/runs/{run_id}", headers=_auth_header(officer))
    assert r_status.status_code == 200
    assert r_status.json()["status"] == "queued"

    fake_async_result = SimpleNamespace(id="celery-task-123")
    with patch("worker.tasks.extract_document_task.delay", return_value=fake_async_result):
        r_async = client.post(
            f"/api/v1/documents/{doc_id}/extract?async_job=true",
            headers=_auth_header(officer),
        )
    assert r_async.status_code == 202
    assert r_async.json() == {
        "task_id": "celery-task-123",
        "document_id": str(doc_id),
        "status": "queued",
    }


def test_extract_task_retries_with_exponential_backoff() -> None:
    fake_session = MagicMock()
    fake_factory = MagicMock(return_value=MagicMock(__enter__=lambda _s: fake_session))

    with (
        patch("worker.tasks.get_session_factory", return_value=fake_factory),
        patch("worker.tasks.execute_document_extraction", side_effect=RuntimeError("boom")),
        patch.object(
            extract_document_task,
            "retry",
            side_effect=RuntimeError("retry-called"),
        ) as mock_retry,
    ):
        try:
            extract_document_task.run(str(uuid.uuid4()))
            raise AssertionError("Expected retry exception")
        except RuntimeError as exc:
            assert str(exc) == "retry-called"

    assert mock_retry.called
    kwargs = mock_retry.call_args.kwargs
    assert kwargs["countdown"] == RETRY_BACKOFF_SECONDS * (2**0)
    assert extract_document_task.max_retries == MAX_RETRIES
