from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from mock_gov.data import build_default_store
from mock_gov.main import create_app
from worker.registry_client import HttpRegistryClient


def _make_client(tmp_path: Path | None = None) -> TestClient:
    store = build_default_store(tmp_path)
    app = create_app(store=store, slow_seconds=0.01, timeout_seconds=0.2)
    return TestClient(app)


def test_mock_gov_health_and_baseline_lookups_include_simulated_flag() -> None:
    client = _make_client(None)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["simulated"] is True

    gst = client.get("/gst/36ABCDE1234F1Z5")
    assert gst.status_code == 200
    assert gst.json() == {
        "gstin": "36ABCDE1234F1Z5",
        "legal_name": "SAMPLE TRADERS PRIVATE LIMITED",
        "status": "active",
        "simulated": True,
    }

    # Lowercase input normalized cleanly.
    pan = client.get("/pan/abcde1234f")
    assert pan.status_code == 200
    assert pan.json()["valid"] is True
    assert pan.json()["simulated"] is True

    udyam = client.get("/udyam/UDYAM-TS-09-1234567")
    assert udyam.status_code == 200
    assert udyam.json()["category"] == "Micro"
    assert udyam.json()["simulated"] is True


def test_mock_gov_unknown_ids_return_404_with_simulated_true() -> None:
    client = _make_client(None)

    for path in ("/gst/00ZZZZZ0000Z0Z0", "/pan/ZZZZZ0000Z", "/udyam/UDYAM-XX-00-0000000"):
        resp = client.get(path)
        assert resp.status_code == 404
        assert resp.json()["simulated"] is True
        assert resp.json()["error"]["code"] == "not_found"


def test_mock_gov_failure_modes_error_slow_and_timeout() -> None:
    client = _make_client(None)

    err_resp = client.get("/gst/36ABCDE1234F1Z5?mode=error")
    assert err_resp.status_code == 500
    assert err_resp.json()["simulated"] is True

    slow_resp = client.get("/pan/ABCDE1234F?mode=slow")
    assert slow_resp.status_code == 200
    assert slow_resp.json()["simulated"] is True

    timeout_resp = client.get("/udyam/UDYAM-TS-09-1234567?mode=timeout")
    assert timeout_resp.status_code == 200
    assert timeout_resp.json()["simulated"] is True


def test_mock_gov_loads_dataset_discrepancies(tmp_path: Path) -> None:
    (tmp_path / "bids.json").write_text(
        """
        {
          "bids": [
            {"bid_id": "BID-A", "discrepancy": "cancelled_gstin"},
            {"bid_id": "BID-B", "discrepancy": "unknown_udyam"}
          ]
        }
        """,
        encoding="utf-8",
    )
    (tmp_path / "labels.csv").write_text(
        "\n".join(
            [
                "file,doc_type,quality,pan,gstin,udyam,legal_name,registration_date,bid_id,split",
                "a.png,gst_certificate,clean,,27AAAAA0000A1Z5,,CO A,2020-01-01,BID-A,dev",
                "b.png,msme_udyam,clean,,,UDYAM-MH-01-9999999,CO B,2020-01-01,BID-B,dev",
            ]
        ),
        encoding="utf-8",
    )

    store = build_default_store(tmp_path)
    assert store.gst["27AAAAA0000A1Z5"]["status"] == "cancelled"
    assert "UDYAM-MH-01-9999999" not in store.udyam


def test_registry_client_normalizes_ok_not_found_error_and_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("mode") == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if request.url.params.get("mode") == "error":
            return httpx.Response(500, json={"error": {"code": "internal_error"}})
        if request.url.path == "/gst/36ABCDE1234F1Z5":
            return httpx.Response(
                200,
                json={"gstin": "36ABCDE1234F1Z5", "status": "active", "simulated": True},
            )
        return httpx.Response(404, json={"simulated": True})

    client = HttpRegistryClient(transport=httpx.MockTransport(handler))

    ok = client.lookup_gst("36ABCDE1234F1Z5")
    assert ok.status == "ok" and ok.simulated is True
    assert ok.data is not None and ok.data["status"] == "active"

    missing = client.lookup_udyam("UDYAM-XX-00-0000000")
    assert missing.status == "not_found" and missing.simulated is True

    err = client.lookup_pan("ABCDE1234F", mode="error")
    assert err.status == "unavailable" and err.simulated is True

    timeout = client.lookup_gst("36ABCDE1234F1Z5", mode="timeout")
    assert timeout.status == "unavailable" and timeout.simulated is True
