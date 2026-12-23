import uuid
from datetime import UTC, date, datetime
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import Bid, Tender, TenderClause, TenderRuleVersion, User
from app.schemas.bids import BidCreate, BidDetail
from app.schemas.tenders import (
    RuleSpec,
    RuleVersionResponse,
    RuleVersionUpdate,
    TenderCreate,
    TenderDetail,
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
    def __init__(self, users: dict[uuid.UUID, User]) -> None:
        self.users = users

    def get(self, model: type, ident: uuid.UUID) -> object | None:
        if model is User:
            return self.users.get(ident)
        return None


def _sample_rule(rule_id: str = "R-PAN-REQ") -> dict[str, object]:
    return {
        "id": rule_id,
        "type": "presence",
        "doc_type": "pan_card",
        "field": "pan",
        "params": {},
        "severity": "mandatory",
        "clause_ref": "ITB 4.1(a)",
    }


def _client_with_users(*users: User) -> TestClient:
    fake_db = _FakeDb({u.id: u for u in users})
    app = create_app()
    app.dependency_overrides[get_db] = lambda: fake_db
    return TestClient(app)


def test_create_tender_requires_admin() -> None:
    officer = _make_user("officer")
    reviewer = _make_user("reviewer")
    admin = _make_user("admin")
    client = _client_with_users(officer, reviewer, admin)

    body = {
        "title": "IT Hardware Tender",
        "deadline": "2027-06-30",
        "required_documents": ["pan_card"],
        "rules": [_sample_rule()],
    }

    assert (
        client.post("/api/v1/tenders", json=body, headers=_auth_header(officer)).status_code == 403
    )
    assert (
        client.post("/api/v1/tenders", json=body, headers=_auth_header(reviewer)).status_code == 403
    )

    detail = TenderDetail(
        id=uuid.uuid4(),
        title=body["title"],
        deadline=date(2027, 6, 30),
        required_documents=["pan_card"],
        current_rule_version=1,
        created_at=datetime.now(UTC),
        rules=[RuleSpec.model_validate(_sample_rule())],
    )
    with patch("app.services.tenders.create_tender", return_value=detail) as mock_create:
        resp = client.post("/api/v1/tenders", json=body, headers=_auth_header(admin))

    assert resp.status_code == 201
    assert resp.json()["current_rule_version"] == 1
    assert mock_create.called


def test_update_rules_requires_admin_and_increments_version() -> None:
    officer = _make_user("officer")
    admin = _make_user("admin")
    tender_id = uuid.uuid4()
    client = _client_with_users(officer, admin)

    payload = {"rules": [_sample_rule("R-GST-FMT")]}
    assert (
        client.put(
            f"/api/v1/tenders/{tender_id}/rules",
            json=payload,
            headers=_auth_header(officer),
        ).status_code
        == 403
    )

    version_resp = RuleVersionResponse(
        tender_id=tender_id,
        version=2,
        rules=[RuleSpec.model_validate(_sample_rule("R-GST-FMT"))],
        created_at=datetime.now(UTC),
    )
    with patch("app.services.tenders.add_rule_version", return_value=version_resp):
        resp = client.put(
            f"/api/v1/tenders/{tender_id}/rules",
            json=payload,
            headers=_auth_header(admin),
        )

    assert resp.status_code == 200
    assert resp.json()["version"] == 2
    assert resp.json()["rules"][0]["id"] == "R-GST-FMT"


def test_create_bid_allows_officer_and_admin_blocks_reviewer() -> None:
    officer = _make_user("officer")
    admin = _make_user("admin")
    reviewer = _make_user("reviewer")
    tender_id = uuid.uuid4()
    client = _client_with_users(officer, admin, reviewer)

    assert (
        client.post(
            f"/api/v1/tenders/{tender_id}/bids",
            json={"bidder_name": "Sample Corp"},
            headers=_auth_header(reviewer),
        ).status_code
        == 403
    )

    now = datetime.now(UTC)
    fake_bid = Bid(
        id=uuid.uuid4(),
        tender_id=tender_id,
        bidder_name="Sample Corp",
        status="draft",
        created_at=now,
        updated_at=now,
    )
    with patch("app.services.tenders.create_bid", return_value=fake_bid):
        for user in (officer, admin):
            resp = client.post(
                f"/api/v1/tenders/{tender_id}/bids",
                json={"bidder_name": "Sample Corp"},
                headers=_auth_header(user),
            )
            assert resp.status_code == 201
            assert resp.json()["status"] == "draft"


def test_get_missing_tender_and_bid_return_404() -> None:
    officer = _make_user("officer")
    client = _client_with_users(officer)
    missing_id = uuid.uuid4()

    r1 = client.get(f"/api/v1/tenders/{missing_id}", headers=_auth_header(officer))
    assert r1.status_code == 404
    assert r1.json()["error"]["code"] == "not_found"

    r2 = client.get(f"/api/v1/bids/{missing_id}", headers=_auth_header(officer))
    assert r2.status_code == 404
    assert r2.json()["error"]["code"] == "not_found"


def test_service_add_rule_version_preserves_previous_version() -> None:
    from app.services.tenders import add_rule_version, create_tender

    added: list[object] = []
    admin = _make_user("admin")
    now = datetime.now(UTC)

    class _RecordingSession:
        def __init__(self) -> None:
            self.tenders: dict[uuid.UUID, Tender] = {}

        def add(self, obj: object) -> None:
            added.append(obj)
            if isinstance(obj, Tender):
                if obj.id is None:
                    obj.id = uuid.uuid4()
                obj.created_at = now
                self.tenders[obj.id] = obj
            elif isinstance(obj, TenderRuleVersion):
                obj.created_at = now

        def flush(self) -> None:
            pass

        def commit(self) -> None:
            pass

        def refresh(self, _obj: object) -> None:
            pass

        def get(self, model: type, ident: uuid.UUID) -> object | None:
            if model is Tender:
                return self.tenders.get(ident)
            return None

    db = _RecordingSession()
    t = create_tender(
        db,  # type: ignore[arg-type]
        TenderCreate(
            title="Versioning Test",
            deadline=date(2027, 6, 30),
            required_documents=["pan_card"],
            rules=[RuleSpec.model_validate(_sample_rule("R-1"))],
        ),
        admin,
    )
    assert t.current_rule_version == 1

    v2 = add_rule_version(
        db,  # type: ignore[arg-type]
        t.id,
        RuleVersionUpdate(rules=[RuleSpec.model_validate(_sample_rule("R-2"))]),
        admin,
    )
    assert v2.version == 2

    versions = [obj for obj in added if isinstance(obj, TenderRuleVersion)]
    assert [v.version for v in versions] == [1, 2]
    assert versions[0].rules[0]["id"] == "R-1"
    assert versions[1].rules[0]["id"] == "R-2"


def test_list_clauses_and_get_bid_detail_routes() -> None:
    officer = _make_user("officer")
    client = _client_with_users(officer)
    tid = uuid.uuid4()
    bid_id = uuid.uuid4()
    now = datetime.now(UTC)

    clause = TenderClause(
        id=uuid.uuid4(), tender_id=tid, clause_ref="ITB 4.1", text="PAN required."
    )
    with patch("app.services.tenders.list_tender_clauses", return_value=[clause]):
        c_resp = client.get(f"/api/v1/tenders/{tid}/clauses", headers=_auth_header(officer))
    assert c_resp.status_code == 200
    assert c_resp.json()[0]["clause_ref"] == "ITB 4.1"

    bid_detail = BidDetail(
        id=bid_id,
        tender_id=tid,
        bidder_name="Acme Synthetic",
        status="draft",
        created_at=now,
        updated_at=now,
        documents=[],
        checks=[],
    )
    with patch("app.services.tenders.get_bid_detail", return_value=bid_detail):
        b_resp = client.get(f"/api/v1/bids/{bid_id}", headers=_auth_header(officer))
    assert b_resp.status_code == 200
    assert b_resp.json()["bidder_name"] == "Acme Synthetic"


def test_duplicate_rule_ids_rejected() -> None:
    from app.core.errors import AppError
    from app.services.tenders import _validate_unique_rule_ids

    dup = [
        RuleSpec.model_validate(_sample_rule("R-DUP")),
        RuleSpec.model_validate(_sample_rule("R-DUP")),
    ]
    try:
        _validate_unique_rule_ids(dup)
        raise AssertionError("Expected AppError for duplicate rule id")
    except AppError as exc:
        assert exc.code == "validation_error"
        assert exc.status_code == 400


def test_bid_create_validation_rejects_empty_name() -> None:
    officer = _make_user("officer")
    client = _client_with_users(officer)
    tid = uuid.uuid4()
    resp = client.post(
        f"/api/v1/tenders/{tid}/bids",
        json={"bidder_name": ""},
        headers=_auth_header(officer),
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "validation_error"
    assert BidCreate(bidder_name="Valid Co").bidder_name == "Valid Co"
