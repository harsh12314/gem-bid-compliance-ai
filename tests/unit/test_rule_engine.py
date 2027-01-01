import uuid
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import Bid, Check, TenderClause, User, VerificationRun
from app.schemas.verify import CheckResultResponse
from worker.registry_client import RegistryLookupResult
from worker.rules import (
    DocumentSnapshot,
    FieldSnapshot,
    RuleContext,
    aggregate_verdict,
    evaluate_all_rules,
    evaluate_rule,
)


class _FakeRegistry:
    def __init__(
        self,
        *,
        gst: RegistryLookupResult | None = None,
        pan: RegistryLookupResult | None = None,
        udyam: RegistryLookupResult | None = None,
    ) -> None:
        self._gst = gst or RegistryLookupResult(
            status="ok",
            data={"gstin": "36ABCDE1234F1Z5", "status": "active", "simulated": True},
        )
        self._pan = pan or RegistryLookupResult(
            status="ok",
            data={"pan": "ABCDE1234F", "valid": True, "simulated": True},
        )
        self._udyam = udyam or RegistryLookupResult(
            status="ok",
            data={"udyam": "UDYAM-TS-09-1234567", "category": "Micro", "simulated": True},
        )

    def lookup_gst(self, _gstin: str) -> RegistryLookupResult:
        return self._gst

    def lookup_pan(self, _pan: str) -> RegistryLookupResult:
        return self._pan

    def lookup_udyam(self, _udyam_id: str) -> RegistryLookupResult:
        return self._udyam


def _ctx(
    docs: list[DocumentSnapshot],
    *,
    registry: _FakeRegistry | None = None,
    threshold: float = 0.80,
    deadline: date | None = date(2027, 3, 31),
) -> RuleContext:
    return RuleContext(
        bid_id=str(uuid.uuid4()),
        run_id=str(uuid.uuid4()),
        rule_version=1,
        tender_deadline=deadline,
        documents=docs,
        registry_client=registry or _FakeRegistry(),
        conf_threshold=threshold,
    )


def _pan_doc(pan: str | None = "ABCDE1234F", conf: float = 0.98) -> DocumentSnapshot:
    return DocumentSnapshot(
        document_id=str(uuid.uuid4()),
        doc_type="pan_card",
        status="extracted",
        fields={
            "pan": FieldSnapshot(pan, conf, True, 1),
            "legal_name": FieldSnapshot("SAMPLE TRADERS", conf, True, 1),
            "registration_date": FieldSnapshot("2020-04-01", conf, True, 1),
        },
    )


def _gst_doc(
    gstin: str | None = "36ABCDE1234F1Z5",
    name: str = "SAMPLE TRADERS",
    conf: float = 0.98,
    reg_date: str = "2020-04-01",
) -> DocumentSnapshot:
    return DocumentSnapshot(
        document_id=str(uuid.uuid4()),
        doc_type="gst_certificate",
        status="extracted",
        fields={
            "gstin": FieldSnapshot(gstin, conf, True, 1),
            "legal_name": FieldSnapshot(name, conf, True, 1),
            "registration_date": FieldSnapshot(reg_date, conf, True, 1),
        },
    )


def test_presence_rule_pass_missing_doc_fail_and_low_conf_review() -> None:
    rule = {
        "id": "R-PAN-REQ",
        "type": "presence",
        "doc_type": "pan_card",
        "field": "pan",
        "severity": "mandatory",
        "clause_ref": "ITB 4.1(a)",
    }

    assert evaluate_rule(rule, _ctx([_pan_doc()])).result == "pass"
    assert evaluate_rule(rule, _ctx([])).result == "fail"
    assert evaluate_rule(rule, _ctx([_pan_doc(pan=None)])).result == "needs_review"
    assert evaluate_rule(rule, _ctx([_pan_doc(conf=0.55)])).result == "needs_review"


def test_format_rule_pass_fail_missing_and_low_confidence() -> None:
    rule = {
        "id": "R-GST-FMT",
        "type": "format",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"pattern": r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"},
        "severity": "mandatory",
    }

    assert evaluate_rule(rule, _ctx([_gst_doc()])).result == "pass"
    assert evaluate_rule(rule, _ctx([_gst_doc(gstin="INVALID-GST")])).result == "fail"
    assert evaluate_rule(rule, _ctx([_gst_doc(gstin=None)])).result == "needs_review"
    assert (
        evaluate_rule(rule, _ctx([_gst_doc(gstin="INVALID-GST", conf=0.60)])).result
        == "needs_review"
    )


def test_cross_field_and_cross_document_rules() -> None:
    cross_doc = {
        "id": "R-GST-PAN",
        "type": "cross_document",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"match_doc": "pan_card", "match_field": "pan", "slice": [2, 12]},
        "severity": "mandatory",
        "clause_ref": "ITB 4.2(a)",
    }
    assert evaluate_rule(cross_doc, _ctx([_pan_doc("ABCDE1234F"), _gst_doc()])).result == "pass"
    assert evaluate_rule(cross_doc, _ctx([_pan_doc("ZZZZZ9999Z"), _gst_doc()])).result == "fail"
    assert (
        evaluate_rule(cross_doc, _ctx([_pan_doc("ZZZZZ9999Z", conf=0.5), _gst_doc()])).result
        == "needs_review"
    )

    cross_field = {
        "id": "R-SELF-MATCH",
        "type": "cross_field",
        "doc_type": "gst_certificate",
        "field": "legal_name",
        "params": {"other_field": "legal_name"},
        "severity": "optional",
    }
    assert evaluate_rule(cross_field, _ctx([_gst_doc()])).result == "pass"


def test_date_rule_compares_against_bid_deadline() -> None:
    rule = {
        "id": "R-GST-DATE",
        "type": "date",
        "doc_type": "gst_certificate",
        "field": "registration_date",
        "params": {"op": "lte", "compare_to": "bid_deadline"},
        "severity": "mandatory",
    }
    assert evaluate_rule(rule, _ctx([_gst_doc(reg_date="2020-04-01")])).result == "pass"
    assert evaluate_rule(rule, _ctx([_gst_doc(reg_date="2028-01-01")])).result == "fail"
    assert evaluate_rule(rule, _ctx([_gst_doc(reg_date="not-a-date")])).result == "needs_review"
    assert (
        evaluate_rule(rule, _ctx([_gst_doc(reg_date="2028-01-01", conf=0.4)])).result
        == "needs_review"
    )


def test_lookup_rule_handles_active_cancelled_timeout_error_and_404() -> None:
    rule = {
        "id": "R-GST-LOOKUP",
        "type": "lookup",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"registry": "gst"},
        "severity": "mandatory",
    }

    ok = evaluate_rule(rule, _ctx([_gst_doc()]))
    assert ok.result == "pass"
    assert any(ev.source == "registry_simulated" for ev in ok.evidence)

    cancelled = evaluate_rule(
        rule,
        _ctx(
            [_gst_doc()],
            registry=_FakeRegistry(
                gst=RegistryLookupResult(
                    status="ok",
                    data={"gstin": "36ABCDE1234F1Z5", "status": "cancelled", "simulated": True},
                )
            ),
        ),
    )
    assert cancelled.result == "fail"

    unavailable = evaluate_rule(
        rule,
        _ctx(
            [_gst_doc()],
            registry=_FakeRegistry(
                gst=RegistryLookupResult(status="unavailable", reason="timeout")
            ),
        ),
    )
    assert unavailable.result == "needs_review"

    not_found = evaluate_rule(
        rule,
        _ctx(
            [_gst_doc()],
            registry=_FakeRegistry(gst=RegistryLookupResult(status="not_found")),
        ),
    )
    assert not_found.result == "needs_review"


@pytest.mark.parametrize("conf", [0.0, 0.25, 0.5, 0.79])
def test_never_fail_when_confidence_below_threshold(conf: float) -> None:
    """Property check (TESTING.md §2): uncertain inputs must never produce fail."""
    rules = [
        {"id": "R1", "type": "presence", "doc_type": "pan_card", "field": "pan"},
        {
            "id": "R2",
            "type": "format",
            "doc_type": "gst_certificate",
            "field": "gstin",
            "params": {"pattern": r"^IMPOSSIBLE$"},
        },
        {
            "id": "R3",
            "type": "cross_document",
            "doc_type": "gst_certificate",
            "field": "gstin",
            "params": {"match_doc": "pan_card", "match_field": "pan", "slice": [2, 12]},
        },
        {
            "id": "R4",
            "type": "date",
            "doc_type": "gst_certificate",
            "field": "registration_date",
            "params": {"op": "lte", "compare_to": "2000-01-01"},
        },
        {
            "id": "R5",
            "type": "lookup",
            "doc_type": "gst_certificate",
            "field": "gstin",
            "params": {"registry": "gst"},
        },
    ]
    ctx = _ctx(
        [_pan_doc("ZZZZZ9999Z", conf=conf), _gst_doc("BAD", conf=conf, reg_date="2028-01-01")],
        registry=_FakeRegistry(
            gst=RegistryLookupResult(status="ok", data={"status": "cancelled", "simulated": True})
        ),
    )
    for res in evaluate_all_rules(rules, ctx):
        assert res.result != "fail"


@pytest.mark.parametrize(
    ("checks", "expected"),
    [
        ([], "draft"),
        ([("mandatory", "pass", None)], "compliant"),
        ([("mandatory", "pass", None), ("optional", "fail", None)], "compliant"),
        ([("mandatory", "needs_review", None)], "pending_review"),
        ([("mandatory", "needs_review", "pass")], "compliant"),
        ([("mandatory", "needs_review", "fail")], "non_compliant"),
        ([("mandatory", "fail", None), ("mandatory", "needs_review", None)], "non_compliant"),
        ([("mandatory", "skipped", None)], "compliant"),
    ],
)
def test_verdict_aggregation_table(
    checks: list[tuple[str, str, str | None]], expected: str
) -> None:
    assert aggregate_verdict(checks) == expected


def test_checks_and_explanation_api_routes() -> None:
    user = User(
        id=uuid.uuid4(),
        email="officer@example.com",
        password_hash=hash_password("pw"),
        role="officer",
        created_at=datetime.now(UTC),
    )
    tender_id = uuid.uuid4()
    bid = Bid(
        id=uuid.uuid4(),
        tender_id=tender_id,
        bidder_name="Acme",
        status="pending_review",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    run = VerificationRun(id=uuid.uuid4(), bid_id=bid.id, rule_version=1, status="done")
    check = Check(
        id=uuid.uuid4(),
        run_id=run.id,
        bid_id=bid.id,
        rule_id="R-GST-PAN",
        rule_version=1,
        severity="mandatory",
        result="needs_review",
        reason="Low OCR confidence on gstin.",
        evidence=[{"source": "tender_clause", "clause_ref": "ITB 4.2(a)"}],
        resolved_result=None,
    )
    clause = TenderClause(
        id=uuid.uuid4(),
        tender_id=tender_id,
        clause_ref="ITB 4.2(a)",
        text="Embedded PAN inside GSTIN must match PAN card.",
    )

    class _FakeDb:
        def get(self, model: type, ident: uuid.UUID):
            if model is User and ident == user.id:
                return user
            if model is Bid and ident == bid.id:
                return bid
            if model is VerificationRun and ident == run.id:
                return run
            if model is Check and ident == check.id:
                return check
            return None

        def scalar(self, stmt):
            if "FROM tender_clauses" in str(stmt):
                return clause
            return run

        def scalars(self, _stmt):
            return [check]

    app = create_app()
    app.dependency_overrides[get_db] = lambda: _FakeDb()
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}

    checks_resp = client.get(f"/api/v1/bids/{bid.id}/checks?run_id={run.id}", headers=headers)
    assert checks_resp.status_code == 200
    parsed = CheckResultResponse.model_validate(checks_resp.json()[0])
    assert parsed.rule_id == "R-GST-PAN"
    assert parsed.result == "needs_review"

    exp_resp = client.get(f"/api/v1/checks/{check.id}/explanation", headers=headers)
    assert exp_resp.status_code == 200
    assert exp_resp.json()["clause_text"] == "Embedded PAN inside GSTIN must match PAN card."
    assert (
        client.get(f"/api/v1/checks/{uuid.uuid4()}/explanation", headers=headers).status_code == 404
    )
