"""Validate Phase 2 path data files (path_factors.csv, scrap_rates.csv, path_guidance.json)."""

import csv
import json
from pathlib import Path
import re
import sys

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PATH_FACTORS_CSV = DATA_DIR / "path_factors.csv"
SCRAP_RATES_CSV = DATA_DIR / "scrap_rates.csv"
PATH_GUIDANCE_JSON = DATA_DIR / "path_guidance.json"

EXPECTED_CATEGORIES = {
    "furniture",
    "glassware",
    "textile",
    "electronics",
    "plastic",
    "metal",
    "wood",
    "paper",
    "other",
}

EXPECTED_SCRAP_MATERIALS = {
    "wood",
    "glass",
    "plastic_pet",
    "plastic_hdpe",
    "steel",
    "aluminium",
    "copper",
    "cotton_textile",
    "paper_cardboard",
    "ceramic",
    "rubber",
    "iron",
}

VALID_RECYCLE_STREAMS = {
    "dry waste",
    "e-waste",
    "metal scrap",
    "glass",
    "textile",
    "paper",
}

REQUIRED_GUIDANCE_KEYS = {
    "accepting_org_types",
    "donate_prep",
    "donate_not_if",
    "recycle_stream",
    "recycle_prep",
    "sell_tips",
}

URL_OR_PHONE_RE = re.compile(r"(https?://|www\.|\+91[\s-]?\d{5,}|\b\d{10}\b)", re.IGNORECASE)


def _check_path_factors(errors: list[str]) -> None:
    if not PATH_FACTORS_CSV.exists():
        errors.append(f"Missing {PATH_FACTORS_CSV}")
        return

    with PATH_FACTORS_CSV.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        expected_cols = ["category", "donate_factor", "recycle_factor", "resale_low_inr", "resale_high_inr"]
        if reader.fieldnames != expected_cols:
            errors.append(f"path_factors.csv columns mismatch: got {reader.fieldnames}, expected {expected_cols}")
            return

        seen: set[str] = set()
        for row in reader:
            cat = (row.get("category") or "").strip()
            seen.add(cat)
            try:
                donate_f = float(row["donate_factor"])
                recycle_f = float(row["recycle_factor"])
                low_inr = int(row["resale_low_inr"])
                high_inr = int(row["resale_high_inr"])
            except (TypeError, ValueError) as exc:
                errors.append(f"path_factors.csv invalid number for category '{cat}': {exc}")
                continue

            if not (0.0 <= donate_f <= 1.0):
                errors.append(f"path_factors.csv '{cat}' donate_factor={donate_f} out of [0, 1]")
            if not (0.0 <= recycle_f <= 1.0):
                errors.append(f"path_factors.csv '{cat}' recycle_factor={recycle_f} out of [0, 1]")
            if low_inr < 0 or high_inr < 0 or low_inr > high_inr:
                errors.append(f"path_factors.csv '{cat}' invalid price band {low_inr}..{high_inr}")

        missing = EXPECTED_CATEGORIES - seen
        if missing:
            errors.append(f"path_factors.csv missing categories: {sorted(missing)}")


def _check_scrap_rates(errors: list[str]) -> None:
    if not SCRAP_RATES_CSV.exists():
        errors.append(f"Missing {SCRAP_RATES_CSV}")
        return

    with SCRAP_RATES_CSV.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        expected_cols = ["material", "inr_per_kg_lo", "inr_per_kg_hi"]
        if reader.fieldnames != expected_cols:
            errors.append(f"scrap_rates.csv columns mismatch: got {reader.fieldnames}, expected {expected_cols}")
            return

        seen: set[str] = set()
        for row in reader:
            mat = (row.get("material") or "").strip()
            seen.add(mat)
            try:
                lo = float(row["inr_per_kg_lo"])
                hi = float(row["inr_per_kg_hi"])
            except (TypeError, ValueError) as exc:
                errors.append(f"scrap_rates.csv invalid number for material '{mat}': {exc}")
                continue

            if lo < 0 or hi < 0 or lo > hi:
                errors.append(f"scrap_rates.csv '{mat}' invalid rate band {lo}..{hi}")

        missing = EXPECTED_SCRAP_MATERIALS - seen
        if missing:
            errors.append(f"scrap_rates.csv missing materials: {sorted(missing)}")


def _check_path_guidance(errors: list[str]) -> None:
    if not PATH_GUIDANCE_JSON.exists():
        errors.append(f"Missing {PATH_GUIDANCE_JSON}")
        return

    try:
        data = json.loads(PATH_GUIDANCE_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"path_guidance.json invalid JSON: {exc}")
        return

    if not isinstance(data, dict):
        errors.append("path_guidance.json root must be a JSON object")
        return

    missing_cats = EXPECTED_CATEGORIES - set(data.keys())
    if missing_cats:
        errors.append(f"path_guidance.json missing categories: {sorted(missing_cats)}")

    for cat, entry in data.items():
        if not isinstance(entry, dict):
            errors.append(f"path_guidance.json '{cat}' must be an object")
            continue

        missing_keys = REQUIRED_GUIDANCE_KEYS - set(entry.keys())
        if missing_keys:
            errors.append(f"path_guidance.json '{cat}' missing keys: {sorted(missing_keys)}")
            continue

        if not isinstance(entry["accepting_org_types"], list) or len(entry["accepting_org_types"]) < 1:
            errors.append(f"path_guidance.json '{cat}' accepting_org_types must be non-empty list")
        if not isinstance(entry["donate_prep"], list) or not (3 <= len(entry["donate_prep"]) <= 4):
            errors.append(f"path_guidance.json '{cat}' donate_prep must have 3-4 steps")
        if not isinstance(entry["donate_not_if"], list) or not (2 <= len(entry["donate_not_if"]) <= 3):
            errors.append(f"path_guidance.json '{cat}' donate_not_if must have 2-3 conditions")
        if entry["recycle_stream"] not in VALID_RECYCLE_STREAMS:
            errors.append(f"path_guidance.json '{cat}' invalid recycle_stream '{entry['recycle_stream']}'")
        if not isinstance(entry["recycle_prep"], list) or len(entry["recycle_prep"]) != 3:
            errors.append(f"path_guidance.json '{cat}' recycle_prep must have 3 steps")
        if not isinstance(entry["sell_tips"], list) or len(entry["sell_tips"]) != 3:
            errors.append(f"path_guidance.json '{cat}' sell_tips must have 3 tips")

        # Check for accidental URLs or phone numbers anywhere in the entry.
        serialized = json.dumps(entry)
        if URL_OR_PHONE_RE.search(serialized):
            errors.append(f"path_guidance.json '{cat}' contains a URL or phone number")


def main() -> int:
    errors: list[str] = []
    _check_path_factors(errors)
    _check_scrap_rates(errors)
    _check_path_guidance(errors)

    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        print("FAILED")
        return 1

    print("PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
