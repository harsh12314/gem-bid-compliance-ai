"""Synthetic document dataset generator for GeM Bid Compliance evaluation.

Generates clearly labelled synthetic PAN cards, GST certificates, and MSME/Udyam
certificates as PNG images along with `labels.csv` and `bids.json`.

All data is 100% synthetic. Output is written to a git-ignored directory (default: data/dataset).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$")

QUALITIES = ("clean", "blur", "rotated", "low_res", "noisy")
DOC_TYPES = ("pan_card", "gst_certificate", "msme_udyam")
CSV_COLUMNS = [
    "file",
    "doc_type",
    "quality",
    "pan",
    "gstin",
    "udyam",
    "legal_name",
    "registration_date",
    "bid_id",
    "split",
]

_STATE_CODES = ("27", "29", "33", "36", "07", "24", "19", "09")
_STATE_ABBR = ("MH", "KA", "TN", "TS", "DL", "GJ", "WB", "UP")
_NAME_PREFIXES = (
    "SAMPLE",
    "DEMO",
    "ALPHA",
    "APEX",
    "BLUE",
    "NOVA",
    "PRIME",
    "SUMMIT",
    "UNITY",
    "VERTEX",
)
_NAME_SUFFIXES = (
    "TRADERS PVT LTD",
    "SYSTEMS LLP",
    "SUPPLIES PRIVATE LIMITED",
    "INFOTECH SOLUTIONS",
    "ENTERPRISES",
)


def _rand_letters(rng: random.Random, n: int) -> str:
    return "".join(rng.choices("ABCDEFGHJKLMNPQRSTUVWXYZ", k=n))


def _rand_digits(rng: random.Random, n: int) -> str:
    return "".join(rng.choices("0123456789", k=n))


def _make_pan(rng: random.Random) -> str:
    # Fourth character 'C' for company, format AAAAA9999A.
    prefix = f"{_rand_letters(rng, 3)}C{_rand_letters(rng, 1)}"
    return f"{prefix}{_rand_digits(rng, 4)}{_rand_letters(rng, 1)}"


def _make_gstin(rng: random.Random, pan: str, state_code: str) -> str:
    entity = rng.choice("123456789")
    check = rng.choice("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    return f"{state_code}{pan}{entity}Z{check}"


def _make_udyam(rng: random.Random, state_abbr: str) -> str:
    district = f"{rng.randint(1, 35):02d}"
    return f"UDYAM-{state_abbr}-{district}-{_rand_digits(rng, 7)}"


def _make_company(rng: random.Random, idx: int) -> dict[str, str]:
    state_idx = idx % len(_STATE_CODES)
    prefix = _NAME_PREFIXES[idx % len(_NAME_PREFIXES)]
    suffix = _NAME_SUFFIXES[(idx // len(_NAME_PREFIXES)) % len(_NAME_SUFFIXES)]
    legal_name = f"{prefix} {idx + 1:02d} {suffix}"
    pan = _make_pan(rng)
    gstin = _make_gstin(rng, pan, _STATE_CODES[state_idx])
    udyam = _make_udyam(rng, _STATE_ABBR[state_idx])
    reg_date = date(2019, 1, 1) + timedelta(days=rng.randint(0, 1800))
    return {
        "legal_name": legal_name,
        "pan": pan,
        "gstin": gstin,
        "udyam": udyam,
        "registration_date": reg_date.isoformat(),
    }


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in ("arial.ttf", "DejaVuSans.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _render_document(
    doc_type: str,
    fields: dict[str, str],
) -> Image.Image:
    width, height = 960, 600
    img = Image.new("RGB", (width, height), color=(252, 252, 252))
    draw = ImageDraw.Draw(img)

    title_font = _load_font(30)
    label_font = _load_font(20)
    value_font = _load_font(24)
    small_font = _load_font(16)

    palette = {
        "pan_card": (41, 102, 163),
        "gst_certificate": (27, 127, 75),
        "msme_udyam": (181, 83, 45),
    }
    titles = {
        "pan_card": "SYNTHETIC PAN CARD",
        "gst_certificate": "SYNTHETIC GST REGISTRATION CERTIFICATE",
        "msme_udyam": "SYNTHETIC MSME / UDYAM CERTIFICATE",
    }
    header_color = palette[doc_type]

    draw.rectangle([0, 0, width, 96], fill=header_color)
    draw.text((40, 28), titles[doc_type], fill=(255, 255, 255), font=title_font)
    draw.rectangle([20, 116, width - 20, height - 20], outline=(180, 180, 180), width=2)

    lines: list[tuple[str, str]]
    if doc_type == "pan_card":
        lines = [
            ("Entity Name", fields["legal_name"]),
            ("PAN", fields["pan"]),
            ("Date of Incorporation", fields["registration_date"]),
        ]
    elif doc_type == "gst_certificate":
        lines = [
            ("Legal Name", fields["legal_name"]),
            ("GSTIN", fields["gstin"]),
            ("Registration Date", fields["registration_date"]),
            ("Status", "Active (Synthetic)"),
        ]
    else:
        lines = [
            ("Enterprise Name", fields["legal_name"]),
            ("Udyam Registration Number", fields["udyam"]),
            ("Registration Date", fields["registration_date"]),
            ("Category", "Micro (Synthetic)"),
        ]

    y = 160
    for label, value in lines:
        draw.text((60, y), f"{label}:", fill=(90, 90, 90), font=label_font)
        draw.text((60, y + 28), value, fill=(25, 25, 25), font=value_font)
        y += 88

    draw.text(
        (60, height - 56),
        "SYNTHETIC SAMPLE - FOR ACADEMIC TESTING ONLY - NOT A REAL DOCUMENT",
        fill=(140, 40, 40),
        font=small_font,
    )
    return img


def _apply_quality(img: Image.Image, quality: str, rng: random.Random) -> Image.Image:
    if quality == "clean":
        return img
    if quality == "blur":
        return img.filter(ImageFilter.GaussianBlur(radius=1.8))
    if quality == "rotated":
        angle = rng.choice([-4.5, -3.0, 3.0, 4.5])
        return img.rotate(angle, expand=False, fillcolor=(245, 245, 245))
    if quality == "low_res":
        w, h = img.size
        down = img.resize((w // 2, h // 2), resample=Image.Resampling.BILINEAR)
        return down.resize((w, h), resample=Image.Resampling.BILINEAR)
    if quality == "noisy":
        out = img.copy()
        pixels = out.load()
        assert pixels is not None
        w, h = out.size
        for _ in range((w * h) // 25):
            x = rng.randrange(w)
            y = rng.randrange(h)
            r, g, b = pixels[x, y]
            delta = rng.randint(-55, 55)
            pixels[x, y] = (
                max(0, min(255, r + delta)),
                max(0, min(255, g + delta)),
                max(0, min(255, b + delta)),
            )
        return out
    raise ValueError(f"Unsupported quality variant: {quality}")


def generate_dataset(
    out_dir: Path,
    seed: int = 42,
    bids: int = 20,
) -> tuple[Path, Path]:
    """Generate synthetic documents, labels.csv, and bids.json into out_dir."""
    rng = random.Random(seed)
    docs_dir = out_dir / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)

    dev_cutoff = round(bids * 0.7)
    rows: list[dict[str, str]] = []
    bid_records: list[dict[str, object]] = []

    # Inject deterministic discrepancy scenarios across bids for downstream rule/eval tests.
    discrepancy_cycle = (
        "none",
        "none",
        "name_mismatch",
        "pan_in_gstin_mismatch",
        "bad_gstin_format",
        "missing_udyam",
        "cancelled_gstin",
        "unknown_udyam",
    )

    for bid_idx in range(bids):
        bid_id = f"BID-{bid_idx + 1:03d}"
        split = "dev" if bid_idx < dev_cutoff else "held_out"
        discrepancy = discrepancy_cycle[bid_idx % len(discrepancy_cycle)]
        company = _make_company(rng, bid_idx)

        bid_records.append(
            {
                "bid_id": bid_id,
                "split": split,
                "bidder_name": company["legal_name"],
                "discrepancy": discrepancy,
                "expected_verdict": (
                    "compliant"
                    if discrepancy == "none"
                    else "pending_review"
                    if discrepancy == "unknown_udyam"
                    else "non_compliant"
                ),
            }
        )

        for doc_idx, doc_type in enumerate(DOC_TYPES):
            quality = QUALITIES[(bid_idx + doc_idx) % len(QUALITIES)]
            fields = dict(company)

            if discrepancy == "name_mismatch" and doc_type == "gst_certificate":
                fields["legal_name"] = f"UNRELATED CORP {bid_idx + 1:02d} PVT LTD"
            elif discrepancy == "pan_in_gstin_mismatch" and doc_type == "gst_certificate":
                other_pan = _make_pan(rng)
                fields["gstin"] = _make_gstin(rng, other_pan, fields["gstin"][:2])
            elif discrepancy == "bad_gstin_format" and doc_type == "gst_certificate":
                fields["gstin"] = "INVALID-GSTIN-00"

            img = _render_document(doc_type, fields)
            img = _apply_quality(img, quality, rng)

            rel_path = f"documents/{bid_id}_{doc_type}_{quality}.png"
            img.save(out_dir / rel_path, format="PNG")

            rows.append(
                {
                    "file": rel_path,
                    "doc_type": doc_type,
                    "quality": quality,
                    "pan": fields["pan"] if doc_type == "pan_card" else "",
                    "gstin": fields["gstin"] if doc_type == "gst_certificate" else "",
                    "udyam": fields["udyam"] if doc_type == "msme_udyam" else "",
                    "legal_name": fields["legal_name"],
                    "registration_date": fields["registration_date"],
                    "bid_id": bid_id,
                    "split": split,
                }
            )

    labels_path = out_dir / "labels.csv"
    with labels_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    bids_path = out_dir / "bids.json"
    with bids_path.open("w", encoding="utf-8") as fh:
        json.dump(
            {"seed": seed, "synthetic": True, "bids": bid_records},
            fh,
            indent=2,
        )

    return labels_path, bids_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic bid compliance dataset.")
    parser.add_argument("--out", type=Path, default=Path("data/dataset"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--bids", type=int, default=20)
    args = parser.parse_args()

    labels_path, bids_path = generate_dataset(args.out, seed=args.seed, bids=args.bids)
    print(f"Generated dataset: {labels_path} and {bids_path}")


if __name__ == "__main__":
    main()
