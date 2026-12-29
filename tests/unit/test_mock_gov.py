import csv
import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from mock_gov.data import build_default_store, create_registry_store, mask_id
from mock_gov.main import SLOW_DELAY_SECONDS, TIMEOUT_DELAY_SECONDS, create_app


def _client() -> TestClient:
    return TestClient(create_app(build_default_store()))


def test_health_reports_simulated_and_counts() -> None:
    resp = _client().get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["simulated"] is True
    assert body["counts"]["gst"] >= 2
    assert body["counts"]["pan"] >= 3
    assert body["counts"]["udyam"] >= 2


def test_gst_pan_udyam_known_and_negative_records() -> None:
    client = _client()

    # Active GSTIN (case-insensitive)
    r_gst = client.get("/gst/36abcde1234f1z5")
    assert r_gst.status_code == 200
    assert r_gst.json() == {
        "gstin": "36ABCDE1234F1Z5",
        "legal_name": "SAMPLE TRADERS PRIVATE LIMITED",
        "status": "active",
        "simulated": True,
    }

    # Cancelled GSTIN
    r_cancelled = client.get("/gst/27ZZZCA9999B1Z1")
    assert r_cancelled.status_code == 200
    assert r_cancelled.json()["status"] == "cancelled"
    assert r_cancelled.json()["simulated"] is True

    # Valid and invalid PAN
    r_pan = client.get("/pan/ABCDE1234F")
    assert r_pan.status_code == 200
    assert r_pan.json()["valid"] is True
    assert r_pan.json()["simulated"] is True

    r_pan_bad = client.get("/pan/INVAL0000X")
    assert r_pan_bad.status_code == 200
    assert r_pan_bad.json()["valid"] is False
    assert r_pan_bad.json()["simulated"] is True

    # Udyam
    r_udyam = client.get("/udyam/udyam-ts-01-0000101")
    assert r_udyam.status_code == 200
    assert r_udyam.json() == {
        "udyam": "UDYAM-TS-01-0000101",
        "enterprise_name": "SAMPLE TRADERS PRIVATE LIMITED",
        "category": "Micro",
        "simulated": True,
    }


def test_unknown_ids_return_404_with_simulated_true() -> None:
    client = _client()
    for path in (
        "/gst/99ZZZZZ9999Z1Z9",
        "/pan/ZZZZZ9999Z",
        "/udyam/UDYAM-XX-99-9999999",
    ):
        resp = client.get(path)
        assert resp.status_code == 404
        body = resp.json()
        assert body["simulated"] is True
        assert body["error"]["code"] == "not_found"


def test_failure_modes_error_slow_timeout_and_invalid() -> None:
    client = _client()

    # mode=error -> 500 with simulated: true
    r_err = client.get("/gst/36ABCDE1234F1Z5?mode=error")
    assert r_err.status_code == 500
    assert r_err.json()["simulated"] is True
    assert r_err.json()["error"]["code"] == "simulated_error"

    # mode=slow sleeps ~2s without stalling unit tests
    with patch("mock_gov.main.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        r_slow = client.get("/pan/ABCDE1234F?mode=slow")
    assert r_slow.status_code == 200
    assert r_slow.json()["simulated"] is True
    mock_sleep.assert_awaited_once_with(SLOW_DELAY_SECONDS)

    # mode=timeout sleeps past the 3s client timeout
    with patch("mock_gov.main.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        r_timeout = client.get("/udyam/UDYAM-TS-01-0000101?mode=timeout")
    assert r_timeout.status_code == 200
    mock_sleep.assert_awaited_once_with(TIMEOUT_DELAY_SECONDS)
    assert TIMEOUT_DELAY_SECONDS > 3.0

    # Unsupported mode -> 400 with simulated: true
    r_bad = client.get("/gst/36ABCDE1234F1Z5?mode=bogus")
    assert r_bad.status_code == 400
    assert r_bad.json()["simulated"] is True
    assert r_bad.json()["error"]["code"] == "validation_error"


def test_dataset_loader_handles_cancelled_and_unknown_discrepancies(tmp_path: Path) -> None:
    bids_payload = {
        "seed": 42,
        "synthetic": True,
        "bids": [
            {"bid_id": "BID-001", "discrepancy": "none"},
            {"bid_id": "BID-002", "discrepancy": "cancelled_gstin"},
            {"bid_id": "BID-003", "discrepancy": "unknown_udyam"},
            {"bid_id": "BID-004", "discrepancy": "bad_gstin_format"},
        ],
    }
    (tmp_path / "bids.json").write_text(json.dumps(bids_payload), encoding="utf-8")

    rows = [
        {
            "doc_type": "gst_certificate",
            "gstin": "36AAAAA1111A1Z1",
            "legal_name": "GOOD CO",
            "bid_id": "BID-001",
        },
        {
            "doc_type": "gst_certificate",
            "gstin": "27BBBBB2222B1Z2",
            "legal_name": "CANCELLED CO",
            "bid_id": "BID-002",
        },
        {
            "doc_type": "msme_udyam",
            "udyam": "UDYAM-MH-01-1234567",
            "legal_name": "UNKNOWN UDYAM CO",
            "bid_id": "BID-003",
        },
        {
            "doc_type": "gst_certificate",
            "gstin": "INVALID-GSTIN-00",
            "legal_name": "BAD FORMAT CO",
            "bid_id": "BID-004",
        },
    ]
    with (tmp_path / "labels.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["doc_type", "pan", "gstin", "udyam", "legal_name", "bid_id"]
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    store = create_registry_store(tmp_path)
    assert store.gst["36AAAAA1111A1Z1"].status == "active"
    assert store.gst["27BBBBB2222B1Z2"].status == "cancelled"
    assert "UDYAM-MH-01-1234567" not in store.udyam
    assert "INVALID-GSTIN-00" not in store.gst


def test_mask_id_and_logs_hide_full_identifiers(caplog: object) -> None:
    assert mask_id("36ABCDE1234F1Z5") == "***********F1Z5"
    assert mask_id("AB") == "****"

    client = _client()
    with caplog.at_level(logging.INFO, logger="mock_gov.main"):  # type: ignore[attr-defined]
        client.get("/gst/36ABCDE1234F1Z5")

    log_text = caplog.text  # type: ignore[attr-defined]
    assert "36ABCDE1234F1Z5" not in log_text
    assert "F1Z5" in log_text
