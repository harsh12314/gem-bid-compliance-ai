"""Synthetic registry data store for the simulated GST / PAN / Udyam service.

All records are 100% synthetic. No real government data is stored or queried.
Optionally enriches the built-in fixtures from a generated dataset directory
(`MOCK_GOV_DATASET_DIR`, defaulting to `./data/dataset` when present).
"""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

GstStatus = Literal["active", "cancelled"]
UdyamCategory = Literal["Micro", "Small", "Medium"]


@dataclass(frozen=True)
class GstRecord:
    gstin: str
    legal_name: str
    status: GstStatus


@dataclass(frozen=True)
class PanRecord:
    pan: str
    name: str
    valid: bool


@dataclass(frozen=True)
class UdyamRecord:
    udyam: str
    enterprise_name: str
    category: UdyamCategory


@dataclass
class RegistryStore:
    gst: dict[str, GstRecord] = field(default_factory=dict)
    pan: dict[str, PanRecord] = field(default_factory=dict)
    udyam: dict[str, UdyamRecord] = field(default_factory=dict)


def mask_id(identifier: str) -> str:
    """Mask an identifier to its last four characters for safe logging."""
    cleaned = identifier.strip()
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * (len(cleaned) - 4)}{cleaned[-4:]}"


def build_default_store() -> RegistryStore:
    """Return built-in synthetic records aligned with docs/contracts/examples."""
    store = RegistryStore()

    # Matches docs/contracts/examples/extraction.sample.json
    store.gst["36ABCDE1234F1Z5"] = GstRecord(
        gstin="36ABCDE1234F1Z5",
        legal_name="SAMPLE TRADERS PRIVATE LIMITED",
        status="active",
    )
    store.pan["ABCDE1234F"] = PanRecord(
        pan="ABCDE1234F",
        name="SAMPLE TRADERS PRIVATE LIMITED",
        valid=True,
    )
    store.udyam["UDYAM-TS-01-0000101"] = UdyamRecord(
        udyam="UDYAM-TS-01-0000101",
        enterprise_name="SAMPLE TRADERS PRIVATE LIMITED",
        category="Micro",
    )

    # Cancelled GSTIN fixture for negative rule tests
    store.gst["27ZZZCA9999B1Z1"] = GstRecord(
        gstin="27ZZZCA9999B1Z1",
        legal_name="CANCELLED DEMO ENTERPRISES",
        status="cancelled",
    )
    store.pan["ZZZCA9999B"] = PanRecord(
        pan="ZZZCA9999B",
        name="CANCELLED DEMO ENTERPRISES",
        valid=True,
    )

    # Invalid PAN fixture for negative rule tests
    store.pan["INVAL0000X"] = PanRecord(
        pan="INVAL0000X",
        name="INVALID DEMO SUPPLIERS",
        valid=False,
    )

    # Additional active synthetic bidder (Small category)
    store.gst["29DEMOQ1111C1Z2"] = GstRecord(
        gstin="29DEMOQ1111C1Z2",
        legal_name="ALPHA DEMO SYSTEMS LLP",
        status="active",
    )
    store.pan["DEMOQ1111C"] = PanRecord(
        pan="DEMOQ1111C",
        name="ALPHA DEMO SYSTEMS LLP",
        valid=True,
    )
    store.udyam["UDYAM-KA-02-0000202"] = UdyamRecord(
        udyam="UDYAM-KA-02-0000202",
        enterprise_name="ALPHA DEMO SYSTEMS LLP",
        category="Small",
    )
    return store


def load_dataset_into_store(store: RegistryStore, dataset_dir: Path) -> None:
    """Load synthetic records from generated labels.csv and bids.json if present."""
    labels_path = dataset_dir / "labels.csv"
    bids_path = dataset_dir / "bids.json"
    if not labels_path.is_file():
        return

    discrepancies: dict[str, str] = {}
    if bids_path.is_file():
        payload = json.loads(bids_path.read_text(encoding="utf-8"))
        for bid in payload.get("bids", []):
            bid_id = str(bid.get("bid_id", "")).strip()
            if bid_id:
                discrepancies[bid_id] = str(bid.get("discrepancy", "none"))

    with labels_path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            bid_id = (row.get("bid_id") or "").strip()
            discrepancy = discrepancies.get(bid_id, "none")
            doc_type = (row.get("doc_type") or "").strip()
            legal_name = (row.get("legal_name") or "").strip()

            if doc_type == "pan_card":
                pan = (row.get("pan") or "").strip().upper()
                if pan:
                    store.pan[pan] = PanRecord(pan=pan, name=legal_name, valid=True)
            elif doc_type == "gst_certificate":
                gstin = (row.get("gstin") or "").strip().upper()
                if gstin and discrepancy != "bad_gstin_format":
                    gst_status: GstStatus = (
                        "cancelled" if discrepancy == "cancelled_gstin" else "active"
                    )
                    store.gst[gstin] = GstRecord(
                        gstin=gstin,
                        legal_name=legal_name,
                        status=gst_status,
                    )
            elif doc_type == "msme_udyam":
                udyam = (row.get("udyam") or "").strip().upper()
                if udyam and discrepancy not in {"unknown_udyam", "missing_udyam"}:
                    store.udyam[udyam] = UdyamRecord(
                        udyam=udyam,
                        enterprise_name=legal_name,
                        category="Micro",
                    )


def create_registry_store(dataset_dir: str | Path | None = None) -> RegistryStore:
    """Create a populated synthetic registry store."""
    store = build_default_store()
    resolved_dir: Path | None
    if dataset_dir is not None:
        resolved_dir = Path(dataset_dir)
    else:
        env_dir = os.getenv("MOCK_GOV_DATASET_DIR", "./data/dataset")
        resolved_dir = Path(env_dir) if env_dir else None

    if resolved_dir is not None and resolved_dir.is_dir():
        load_dataset_into_store(store, resolved_dir)
    return store
