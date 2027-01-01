"""Synthetic in-memory registry data loader for mock_gov.

Loads generated synthetic records from ``data/dataset/{labels.csv,bids.json}`` when
present (honoring ``cancelled_gstin`` and ``unknown_udyam`` discrepancies), and always
includes the contract example records so the service works out of the box.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_DATASET_DIR = Path(__file__).resolve().parent.parent / "data" / "dataset"


@dataclass
class RegistryStore:
    """In-memory synthetic lookup store keyed by normalized uppercase ID."""

    gst: dict[str, dict[str, Any]] = field(default_factory=dict)
    pan: dict[str, dict[str, Any]] = field(default_factory=dict)
    udyam: dict[str, dict[str, Any]] = field(default_factory=dict)


def build_default_store(dataset_dir: Path | None = DEFAULT_DATASET_DIR) -> RegistryStore:
    """Create a synthetic registry populated with baseline samples and dataset records."""
    store = RegistryStore(
        gst={
            "36ABCDE1234F1Z5": {
                "gstin": "36ABCDE1234F1Z5",
                "legal_name": "SAMPLE TRADERS PRIVATE LIMITED",
                "status": "active",
                "simulated": True,
            },
            "27ZZZZZ9999Z1Z0": {
                "gstin": "27ZZZZZ9999Z1Z0",
                "legal_name": "CANCELLED DEMO ENTERPRISES",
                "status": "cancelled",
                "simulated": True,
            },
        },
        pan={
            "ABCDE1234F": {
                "pan": "ABCDE1234F",
                "name": "SAMPLE TRADERS PRIVATE LIMITED",
                "valid": True,
                "simulated": True,
            },
        },
        udyam={
            "UDYAM-TS-09-1234567": {
                "udyam": "UDYAM-TS-09-1234567",
                "enterprise_name": "SAMPLE TRADERS PRIVATE LIMITED",
                "category": "Micro",
                "simulated": True,
            },
        },
    )

    if dataset_dir is None:
        return store

    labels_path = dataset_dir / "labels.csv"
    bids_path = dataset_dir / "bids.json"
    if not labels_path.is_file():
        return store

    discrepancies: dict[str, str] = {}
    if bids_path.is_file():
        bids_payload = json.loads(bids_path.read_text(encoding="utf-8"))
        for entry in bids_payload.get("bids", []):
            bid_id = str(entry.get("bid_id", ""))
            if bid_id:
                discrepancies[bid_id] = str(entry.get("discrepancy", "none"))

    with labels_path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            doc_type = row.get("doc_type", "")
            bid_id = row.get("bid_id", "")
            legal_name = row.get("legal_name", "").strip()
            discrepancy = discrepancies.get(bid_id, "none")

            if doc_type == "pan_card":
                pan_val = row.get("pan", "").strip().upper()
                if pan_val:
                    store.pan[pan_val] = {
                        "pan": pan_val,
                        "name": legal_name,
                        "valid": True,
                        "simulated": True,
                    }
            elif doc_type == "gst_certificate":
                gstin_val = row.get("gstin", "").strip().upper()
                if gstin_val and discrepancy != "bad_gstin_format":
                    store.gst[gstin_val] = {
                        "gstin": gstin_val,
                        "legal_name": legal_name,
                        "status": "cancelled" if discrepancy == "cancelled_gstin" else "active",
                        "simulated": True,
                    }
            elif doc_type == "msme_udyam":
                udyam_val = row.get("udyam", "").strip().upper()
                # Leave unknown_udyam records absent so lookups return 404 -> needs_review.
                if udyam_val and discrepancy not in {"unknown_udyam", "missing_udyam"}:
                    store.udyam[udyam_val] = {
                        "udyam": udyam_val,
                        "enterprise_name": legal_name,
                        "category": "Micro",
                        "simulated": True,
                    }

    return store
