import csv
import json
from collections import Counter
from pathlib import Path

from tests.dataset.generate import (
    GSTIN_RE,
    PAN_RE,
    QUALITIES,
    UDYAM_RE,
    generate_dataset,
)


def test_generate_dataset_counts_qualities_and_split(tmp_path: Path) -> None:
    labels_path, bids_path = generate_dataset(tmp_path, seed=42, bids=20)
    assert labels_path.exists()
    assert bids_path.exists()

    with labels_path.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    assert len(rows) == 60
    doc_counts = Counter(r["doc_type"] for r in rows)
    assert doc_counts == {"pan_card": 20, "gst_certificate": 20, "msme_udyam": 20}

    qualities = {r["quality"] for r in rows}
    assert qualities == set(QUALITIES)

    for row in rows:
        assert (tmp_path / row["file"]).exists()
        if row["doc_type"] == "pan_card":
            assert PAN_RE.match(row["pan"])
        elif row["doc_type"] == "msme_udyam":
            assert UDYAM_RE.match(row["udyam"])

    bids_data = json.loads(bids_path.read_text(encoding="utf-8"))
    assert bids_data["synthetic"] is True
    assert len(bids_data["bids"]) == 20

    # Verify non-injected GSTINs match the GSTIN format regex.
    bad_gst_bids = {
        b["bid_id"] for b in bids_data["bids"] if b["discrepancy"] == "bad_gstin_format"
    }
    for row in rows:
        if row["doc_type"] == "gst_certificate" and row["bid_id"] not in bad_gst_bids:
            assert GSTIN_RE.match(row["gstin"])

    split_counts = Counter(b["split"] for b in bids_data["bids"])
    assert split_counts["dev"] == 14
    assert split_counts["held_out"] == 6


def test_generate_dataset_is_deterministic(tmp_path: Path) -> None:
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    labels_a, bids_a = generate_dataset(dir_a, seed=7, bids=5)
    labels_b, bids_b = generate_dataset(dir_b, seed=7, bids=5)

    assert labels_a.read_text(encoding="utf-8") == labels_b.read_text(encoding="utf-8")
    assert bids_a.read_text(encoding="utf-8") == bids_b.read_text(encoding="utf-8")
