"""Validation script for SecondLife AI knowledge base and CSV lookup tables."""

import csv
import json
from pathlib import Path
import sys

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PROJECTS_PATH = DATA_DIR / "kb" / "projects.json"
PRICES_PATH = DATA_DIR / "prices.csv"
EMISSION_PATH = DATA_DIR / "emission_factors.csv"
MASS_PATH = DATA_DIR / "object_mass.csv"

REQUIRED_CARD_FIELDS = {
    "id",
    "title",
    "source_object",
    "materials_in",
    "ladder_level",
    "summary",
    "tools_needed",
    "skill_level",
    "est_hours",
    "materials_needed",
    "tags",
    "safety_notes",
    "source_url",
    "verified",
}
VALID_LADDER = {"repair", "reuse", "repurpose", "upcycle"}


def load_prices() -> tuple[dict[str, dict], list[str]]:
    errors: list[str] = []
    prices: dict[str, dict] = {}
    with PRICES_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        expected = ["material_id", "name", "unit", "price_lo", "price_hi"]
        if reader.fieldnames != expected:
            errors.append(f"prices.csv header mismatch: {reader.fieldnames} != {expected}")
            return prices, errors

        for idx, row in enumerate(reader, start=2):
            mid = (row["material_id"] or "").strip()
            if not mid:
                errors.append(f"prices.csv line {idx}: empty material_id")
                continue
            if mid in prices:
                errors.append(f"prices.csv line {idx}: duplicate material_id '{mid}'")
                continue
            try:
                lo = int(row["price_lo"])
                hi = int(row["price_hi"])
            except ValueError:
                errors.append(f"prices.csv line {idx} ('{mid}'): non-integer INR price")
                continue
            if lo < 0 or lo > hi:
                errors.append(f"prices.csv line {idx} ('{mid}'): invalid range {lo}..{hi}")
                continue
            prices[mid] = row
    return prices, errors


def check_projects(valid_material_ids: set[str]) -> tuple[int, list[str]]:
    errors: list[str] = []
    try:
        cards = json.loads(PROJECTS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return 0, [f"projects.json invalid JSON: {exc}"]

    if not isinstance(cards, list) or not cards:
        return 0, ["projects.json must be a non-empty JSON list"]

    seen_ids: set[str] = set()
    for idx, card in enumerate(cards, start=1):
        if not isinstance(card, dict):
            errors.append(f"Card #{idx} is not an object")
            continue

        missing = REQUIRED_CARD_FIELDS - set(card.keys())
        if missing:
            errors.append(f"Card #{idx} ({card.get('id', '?')}) missing fields: {sorted(missing)}")
            continue

        cid = str(card["id"]).strip()
        if not cid:
            errors.append(f"Card #{idx} has empty id")
        elif cid in seen_ids:
            errors.append(f"Duplicate card id: '{cid}'")
        seen_ids.add(cid)

        if card["ladder_level"] not in VALID_LADDER:
            errors.append(f"Card '{cid}' invalid ladder_level: {card['ladder_level']}")
        if card["skill_level"] not in (0, 1, 2):
            errors.append(f"Card '{cid}' invalid skill_level: {card['skill_level']}")
        if not isinstance(card["est_hours"], (int, float)) or card["est_hours"] <= 0:
            errors.append(f"Card '{cid}' invalid est_hours: {card['est_hours']}")

        for list_field in ("materials_in", "tools_needed", "materials_needed", "tags"):
            if not isinstance(card[list_field], list):
                errors.append(f"Card '{cid}' field '{list_field}' must be a list")

        for mat in card.get("materials_needed", []):
            mid = mat["material_id"] if isinstance(mat, dict) else mat
            if mid not in valid_material_ids:
                errors.append(f"Card '{cid}' references unknown material_id '{mid}'")

    return len(cards), errors


def check_csv_positive(path: Path, expected_cols: list[str]) -> tuple[int, list[str]]:
    errors: list[str] = []
    count = 0
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != expected_cols:
            return 0, [f"{path.name} header mismatch: {reader.fieldnames} != {expected_cols}"]
        val_col = expected_cols[1]
        for idx, row in enumerate(reader, start=2):
            count += 1
            try:
                val = float(row[val_col])
                if val <= 0:
                    errors.append(f"{path.name} line {idx}: {val_col} must be > 0")
            except ValueError:
                errors.append(f"{path.name} line {idx}: non-numeric {val_col}")
    return count, errors


def main() -> int:
    prices, price_errors = load_prices()
    card_count, card_errors = check_projects(set(prices.keys()))
    ef_count, ef_errors = check_csv_positive(EMISSION_PATH, ["material", "kg_co2e_per_kg"])
    mass_count, mass_errors = check_csv_positive(MASS_PATH, ["object_keyword", "typical_mass_kg"])

    all_errors = price_errors + card_errors + ef_errors + mass_errors
    if all_errors:
        print("Data validation FAILED:")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print(
        f"Data validation PASSED: {card_count} cards, {len(prices)} materials, "
        f"{ef_count} emission factors, {mass_count} object masses."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
