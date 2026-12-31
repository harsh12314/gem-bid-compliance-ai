import json
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.entities import (
    Bid,
    Check,
    Document,
    Extraction,
    Tender,
    TenderClause,
    TenderRuleVersion,
    User,
    VerificationRun,
)
from app.schemas.verify import CheckResultResponse
from worker.rules.engine import run_rule_engine
from worker.rules.registry import evaluate_rule
from worker.rules.types import (
    ExtractedDocument,
    ExtractedField,
    RegistryLookupResult,
    RuleContext,
)
from worker.rules.verdict import aggregate_verdict
from worker.tasks import execute_bid_verification


class _FakeRegistry:
    def __init__(
        self,
        *,
        gst: RegistryLookupResult | None = None,
        pan: RegistryLookupResult | None = None,
        udyam: RegistryLookupResult | None = None,
    ) -> None:
        self._gst = gst
        self._pan = pan
        self._udyam = udyam

    def lookup_gst(self, gstin: str) -> RegistryLookupResult:
        if self._gst is not None:
            return self._gst
        return RegistryLookupResult(
            status="found",
            registry="gst",
            identifier=gstin,
            data={"gstin": gstin, "status": "active", "simulated": True},
        )

    def lookup_pan(self, pan: str) -> RegistryLookupResult:
        if self._pan is not None:
            return self._pan
        return RegistryLookupResult(
            status="found",
            registry="pan",
            identifier=pan,
            data={"pan": pan, "valid": True, "simulated": True},
        )

    def lookup_udyam(self, udyam_id: str) -> RegistryLookupResult:
        if self._udyam is not None:
            return self._udyam
        return RegistryLookupResult(
            status="found",
            registry="udyam",
            identifier=udyam_id,
            data={"udyam": udyam_id, "category": "Micro", "simulated": True},
        )


def _sample_docs(
    *,
    pan: str = "ABCDE1234F",
    gstin: str = "36ABCDE1234F1Z5",
    udyam: str = "UDYAM-TS-01-0000101",
    pan_name: str = "SAMPLE TRADERS PRIVATE LIMITED",
    gst_name: str = "SAMPLE TRADERS PVT LTD",
    reg_date: str = "2020-04-01",
    confidence: float = 0.95,
) -> dict[str, ExtractedDocument]:
    return {
        "pan_card": ExtractedDocument(
            document_id=str(uuid.uuid4()),
            doc_type="pan_card",
            doc_type_confidence=0.98,
            fields={
                "pan": ExtractedField(pan, confidence, page=1, format_valid=True),
                "legal_name": ExtractedField(pan_name, confidence, page=1),
                "registration_date": ExtractedField(reg_date, confidence, page=1),
            },
        ),
        "gst_certificate": ExtractedDocument(
            document_id=str(uuid.uuid4()),
            doc_type="gst_certificate",
            doc_type_confidence=0.97,
            fields={
                "gstin": ExtractedField(gstin, confidence, page=1, format_valid=True),
                "legal_name": ExtractedField(gst_name, confidence, page=1),
                "registration_date": ExtractedField(reg_date, confidence, page=1),
                "pan_embedded": ExtractedField(gstin[2:12], confidence, page=1),
            },
        ),
        "msme_udyam": ExtractedDocument(
            document_id=str(uuid.uuid4()),
            doc_type="msme_udyam",
            doc_type_confidence=0.96,
            fields={
                "udyam": ExtractedField(udyam, confidence, page=1, format_valid=True),
                "legal_name": ExtractedField(pan_name, confidence, page=1),
                "registration_date": ExtractedField(reg_date, confidence, page=1),
            },
        ),
    }


def _ctx(
    docs: dict[str, ExtractedDocument],
    *,
    deadline: date = date(2027, 3, 31),
    registry: _FakeRegistry | None = None,
) -> RuleContext:
    return RuleContext(
        documents=docs,
        bid_deadline=deadline,
        conf_threshold=0.80,
        registry_client=registry or _FakeRegistry(),
        rule_version=1,
    )


def test_check_result_sample_matches_contract_schema() -> None:
    sample_path = Path("docs/contracts/examples/check_result.sample.json")
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    parsed = CheckResultResponse.model_validate(payload)
    assert parsed.rule_id == "R-GST-PAN"
    assert parsed.result == "needs_review"


def test_presence_evaluator() -> None:
    rule = {
        "id": "R-PAN-REQ",
        "type": "presence",
        "doc_type": "pan_card",
        "field": "pan",
        "severity": "mandatory",
        "clause_ref": "ITB 4.1(a)",
    }
    assert evaluate_rule(rule, _ctx(_sample_docs())).result == "pass"
    assert evaluate_rule(rule, _ctx({})).result == "needs_review"
    assert evaluate_rule(rule, _ctx(_sample_docs(confidence=0.5))).result == "needs_review"
    missing_val = _sample_docs()
    missing_val["pan_card"].fields["pan"] = ExtractedField(None, 0.0, page=1)
    assert evaluate_rule(rule, _ctx(missing_val)).result == "needs_review"


def test_format_evaluator() -> None:
    rule = {
        "id": "R-GST-FMT",
        "type": "format",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"pattern": r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"},
        "severity": "mandatory",
        "clause_ref": "ITB 4.2(a)",
    }
    assert evaluate_rule(rule, _ctx(_sample_docs())).result == "pass"
    assert evaluate_rule(rule, _ctx(_sample_docs(gstin="INVALID"))).result == "fail"
    assert (
        evaluate_rule(rule, _ctx(_sample_docs(gstin="INVALID", confidence=0.6))).result
        == "needs_review"
    )
    assert evaluate_rule(rule, _ctx({})).result == "needs_review"


def test_cross_field_evaluator() -> None:
    rule = {
        "id": "R-GST-XFIELD",
        "type": "cross_field",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"match_field": "pan_embedded", "slice": [2, 12]},
        "severity": "mandatory",
        "clause_ref": "ITB 4.2(b)",
    }
    assert evaluate_rule(rule, _ctx(_sample_docs())).result == "pass"
    bad = _sample_docs()
    bad["gst_certificate"].fields["pan_embedded"] = ExtractedField("ZZZZZ9999Z", 0.95, page=1)
    assert evaluate_rule(rule, _ctx(bad)).result == "fail"
    low = _sample_docs(confidence=0.6)
    low["gst_certificate"].fields["pan_embedded"] = ExtractedField("ZZZZZ9999Z", 0.6, page=1)
    assert evaluate_rule(rule, _ctx(low)).result == "needs_review"


def test_cross_document_pan_and_normalized_name() -> None:
    pan_rule = {
        "id": "R-GST-PAN",
        "type": "cross_document",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"match_doc": "pan_card", "match_field": "pan", "slice": [2, 12]},
        "severity": "mandatory",
        "clause_ref": "ITB 4.2(a)",
    }
    assert evaluate_rule(pan_rule, _ctx(_sample_docs())).result == "pass"
    assert evaluate_rule(pan_rule, _ctx(_sample_docs(pan="ZZZZZ9999Z"))).result == "fail"
    assert (
        evaluate_rule(pan_rule, _ctx(_sample_docs(pan="ZZZZZ9999Z", confidence=0.7))).result
        == "needs_review"
    )

    name_rule = {
        "id": "R-NAME-MATCH",
        "type": "cross_document",
        "doc_type": "gst_certificate",
        "field": "legal_name",
        "params": {
            "match_doc": "pan_card",
            "match_field": "legal_name",
            "compare": "normalized_name",
        },
        "severity": "mandatory",
        "clause_ref": "ITB 4.3",
    }
    assert evaluate_rule(name_rule, _ctx(_sample_docs())).result == "pass"
    assert (
        evaluate_rule(name_rule, _ctx(_sample_docs(gst_name="COMPLETELY DIFFERENT CORP"))).result
        == "fail"
    )


def test_date_evaluator() -> None:
    rule = {
        "id": "R-REG-DATE",
        "type": "date",
        "doc_type": "gst_certificate",
        "field": "registration_date",
        "params": {"relation": "on_or_before_deadline"},
        "severity": "mandatory",
        "clause_ref": "ITB 4.4",
    }
    assert evaluate_rule(rule, _ctx(_sample_docs(reg_date="2020-04-01"))).result == "pass"
    assert evaluate_rule(rule, _ctx(_sample_docs(reg_date="2028-01-01"))).result == "fail"
    assert (
        evaluate_rule(rule, _ctx(_sample_docs(reg_date="2028-01-01", confidence=0.5))).result
        == "needs_review"
    )
    assert evaluate_rule(rule, _ctx(_sample_docs(reg_date="not-a-date"))).result == "needs_review"


@pytest.mark.parametrize(
    ("registry_result", "expected_result"),
    [
        (
            RegistryLookupResult(
                status="found", registry="gst", identifier="X", data={"status": "active"}
            ),
            "pass",
        ),
        (
            RegistryLookupResult(
                status="found", registry="gst", identifier="X", data={"status": "cancelled"}
            ),
            "fail",
        ),
        (RegistryLookupResult(status="not_found", registry="gst", identifier="X"), "needs_review"),
        (RegistryLookupResult(status="timeout", registry="gst", identifier="X"), "needs_review"),
        (RegistryLookupResult(status="error", registry="gst", identifier="X"), "needs_review"),
    ],
)
def test_lookup_evaluator_and_simulated_label(
    registry_result: RegistryLookupResult,
    expected_result: str,
) -> None:
    rule = {
        "id": "R-GST-LOOKUP",
        "type": "lookup",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"registry": "gst"},
        "severity": "mandatory",
        "clause_ref": "ITB 4.2(c)",
    }
    res = evaluate_rule(rule, _ctx(_sample_docs(), registry=_FakeRegistry(gst=registry_result)))
    assert res.result == expected_result
    assert "simulated" in res.reason.lower()
    assert any(item["source"] == "registry_simulated" for item in res.evidence)


@pytest.mark.parametrize("conf", [0.0, 0.25, 0.5, 0.79])
def test_never_fail_when_confidence_below_threshold(conf: float) -> None:
    rules = [
        {
            "id": "R1",
            "type": "presence",
            "doc_type": "pan_card",
            "field": "pan",
            "severity": "mandatory",
        },
        {
            "id": "R2",
            "type": "format",
            "doc_type": "gst_certificate",
            "field": "gstin",
            "severity": "mandatory",
        },
        {
            "id": "R3",
            "type": "cross_field",
            "doc_type": "gst_certificate",
            "field": "gstin",
            "params": {"match_field": "pan_embedded", "slice": [2, 12]},
            "severity": "mandatory",
        },
        {
            "id": "R4",
            "type": "cross_document",
            "doc_type": "gst_certificate",
            "field": "gstin",
            "params": {"match_doc": "pan_card", "match_field": "pan", "slice": [2, 12]},
            "severity": "mandatory",
        },
        {
            "id": "R5",
            "type": "date",
            "doc_type": "gst_certificate",
            "field": "registration_date",
            "params": {"relation": "on_or_before_deadline"},
            "severity": "mandatory",
        },
        {
            "id": "R6",
            "type": "lookup",
            "doc_type": "gst_certificate",
            "field": "gstin",
            "params": {"registry": "gst"},
            "severity": "mandatory",
        },
    ]
    bad_docs = _sample_docs(
        pan="INVALID",
        gstin="BADGSTIN",
        reg_date="2099-01-01",
        confidence=conf,
    )
    cancelled = _FakeRegistry(
        gst=RegistryLookupResult(
            status="found", registry="gst", identifier="BADGSTIN", data={"status": "cancelled"}
        )
    )
    evaluations, verdict = run_rule_engine(
        rules,
        bad_docs,
        bid_deadline=date(2027, 3, 31),
        conf_threshold=0.80,
        registry_client=cancelled,
    )
    assert all(e.result != "fail" for e in evaluations)
    assert verdict == "pending_review"


@pytest.mark.parametrize(
    ("checks", "expected"),
    [
        ([{"severity": "mandatory", "result": "pass"}], "compliant"),
        ([{"severity": "mandatory", "result": "skipped"}], "compliant"),
        (
            [
                {"severity": "mandatory", "result": "pass"},
                {"severity": "optional", "result": "fail"},
            ],
            "compliant",
        ),
        ([{"severity": "mandatory", "result": "needs_review"}], "pending_review"),
        (
            [
                {"severity": "mandatory", "result": "needs_review"},
                {"severity": "mandatory", "result": "fail"},
            ],
            "non_compliant",
        ),
        (
            [{"severity": "mandatory", "result": "needs_review", "resolved_result": "pass"}],
            "compliant",
        ),
        (
            [{"severity": "mandatory", "result": "needs_review", "resolved_result": "fail"}],
            "non_compliant",
        ),
    ],
)
def test_aggregate_verdict_table(checks: list[dict[str, str]], expected: str) -> None:
    assert aggregate_verdict(checks) == expected


def test_checks_and_explanation_api_endpoints() -> None:
    user = User(
        id=uuid.uuid4(),
        email="officer@example.com",
        password_hash=hash_password("pw"),
        role="officer",
        created_at=datetime.now(UTC),
    )
    token = create_access_token(user_id=user.id, role=user.role)
    headers = {"Authorization": f"Bearer {token}"}

    bid_id = uuid.uuid4()
    tender_id = uuid.uuid4()
    run_id = uuid.uuid4()
    check_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    bid = Bid(
        id=bid_id,
        tender_id=tender_id,
        bidder_name="Acme",
        status="pending_review",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    check = Check(
        id=check_id,
        run_id=run_id,
        bid_id=bid_id,
        rule_id="R-GST-LOOKUP",
        rule_version=1,
        severity="mandatory",
        result="pass",
        reason="GSTIN status is active. Simulated registry response.",
        evidence=[
            {
                "source": "document",
                "document_id": str(doc_id),
                "field": "gstin",
                "page": 1,
                "value": "36ABCDE1234F1Z5",
                "confidence": 0.96,
            },
            {"source": "registry_simulated", "field": "status", "value": "active"},
            {"source": "tender_clause", "clause_ref": "ITB 4.2(a)"},
        ],
        resolved_result=None,
        created_at=datetime.now(UTC),
    )
    clause = TenderClause(
        id=uuid.uuid4(),
        tender_id=tender_id,
        clause_ref="ITB 4.2(a)",
        text="Bidder must hold an active GST registration.",
    )
    run = VerificationRun(id=run_id, bid_id=bid_id, rule_version=1, status="done")

    class _Db:
        def get(self, model: type, ident: uuid.UUID) -> object | None:
            return {User: user, Bid: bid, Check: check, VerificationRun: run}.get(model)

        def scalar(self, stmt: object) -> object | None:
            if "FROM tender_clauses" in str(stmt):
                return clause
            return run

        def scalars(self, _stmt: object) -> list[object]:
            return [check]

    app = create_app()
    app.dependency_overrides[get_db] = lambda: _Db()
    client = TestClient(app)

    r_checks = client.get(f"/api/v1/bids/{bid_id}/checks?run_id={run_id}", headers=headers)
    assert r_checks.status_code == 200
    body = r_checks.json()
    assert len(body) == 1
    CheckResultResponse.model_validate(body[0])

    r_expl = client.get(f"/api/v1/checks/{check_id}/explanation", headers=headers)
    assert r_expl.status_code == 200
    expl = r_expl.json()
    assert expl["clause_ref"] == "ITB 4.2(a)"
    assert expl["clause_text"] == clause.text
    assert expl["simulated_registry_used"] is True


def test_execute_bid_verification_runs_rules_and_is_idempotent() -> None:
    now = datetime.now(UTC)
    tender_id = uuid.uuid4()
    bid_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    run_id = uuid.uuid4()

    tender = Tender(
        id=tender_id,
        title="T",
        deadline=date(2027, 3, 31),
        required_documents=["gst_certificate"],
        current_rule_version=1,
        created_at=now,
    )
    rule_ver = TenderRuleVersion(
        id=uuid.uuid4(),
        tender_id=tender_id,
        version=1,
        rules=[
            {
                "id": "R-GST-FMT",
                "type": "format",
                "doc_type": "gst_certificate",
                "field": "gstin",
                "severity": "mandatory",
                "clause_ref": "ITB 4.2(a)",
            },
            {
                "id": "R-GST-LOOKUP",
                "type": "lookup",
                "doc_type": "gst_certificate",
                "field": "gstin",
                "params": {"registry": "gst"},
                "severity": "mandatory",
                "clause_ref": "ITB 4.2(b)",
            },
        ],
        created_at=now,
    )
    bid = Bid(
        id=bid_id,
        tender_id=tender_id,
        bidder_name="Sample",
        status="draft",
        created_at=now,
        updated_at=now,
    )
    doc = Document(
        id=doc_id,
        bid_id=bid_id,
        doc_type="gst_certificate",
        doc_type_confidence=0.98,
        storage_key="k.png",
        original_name="gst.png",
        sha256="a" * 64,
        status="extracted",
        created_at=now,
    )
    extraction = Extraction(
        id=uuid.uuid4(),
        document_id=doc_id,
        fields={
            "gstin": {
                "value": "36ABCDE1234F1Z5",
                "confidence": 0.96,
                "format_valid": True,
                "page": 1,
            }
        },
        method="paddleocr+template",
        model_version="v1",
        created_at=now,
    )
    run = VerificationRun(id=run_id, bid_id=bid_id, rule_version=1, status="queued")
    checks_store: list[Check] = []

    class _FakeDb:
        def get(self, model: type, ident: uuid.UUID) -> object | None:
            return {Tender: tender, Bid: bid, Document: doc, VerificationRun: run}.get(model)

        def scalar(self, stmt: object) -> object | None:
            sql = str(stmt)
            if "FROM extractions" in sql:
                return extraction
            if "FROM tender_rule_versions" in sql:
                return rule_ver
            return None

        def scalars(self, stmt: object) -> list[object]:
            if "FROM checks" in str(stmt):
                return list(checks_store)
            return [doc]

        def add(self, obj: object) -> None:
            if isinstance(obj, Check):
                checks_store.append(obj)

        def commit(self) -> None:
            pass

        def rollback(self) -> None:
            pass

    with patch("worker.tasks.get_settings") as mock_settings:
        mock_settings.return_value.conf_threshold = 0.80
        mock_settings.return_value.mock_gov_url = "http://localhost:8001"
        mock_settings.return_value.mock_gov_timeout_seconds = 3.0

        res = execute_bid_verification(
            _FakeDb(),  # type: ignore[arg-type]
            run_id,
            registry_client=_FakeRegistry(),
        )
        assert res["status"] == "done"
        assert res["verdict"] == "compliant"
        assert len(checks_store) == 2
        assert bid.status == "compliant"

        # Calling again on a completed run produces no duplicate check rows.
        res2 = execute_bid_verification(
            _FakeDb(),  # type: ignore[arg-type]
            run_id,
            registry_client=_FakeRegistry(),
        )
        assert res2["skipped"] is True
        assert len(checks_store) == 2
