"""Deterministic INR BOM pricing tool backed by backend/data/prices.csv."""

import csv
from pathlib import Path

from app.schemas import BomLine, MaterialQty

PRICES_PATH = Path(__file__).resolve().parents[2] / "data" / "prices.csv"

_PRICES_CACHE: dict[str, dict] | None = None


def load_prices() -> dict[str, dict]:
    """Load and cache material price ranges from prices.csv keyed by material_id."""
    global _PRICES_CACHE
    if _PRICES_CACHE is not None:
        return _PRICES_CACHE

    prices: dict[str, dict] = {}
    with PRICES_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            mid = (row.get("material_id") or "").strip()
            if not mid:
                continue
            prices[mid] = {
                "name": (row.get("name") or mid).strip(),
                "unit": (row.get("unit") or "").strip(),
                "price_lo": float(row["price_lo"]),
                "price_hi": float(row["price_hi"]),
            }

    _PRICES_CACHE = prices
    return _PRICES_CACHE


def _round_to_nearest_5(amount: float) -> float:
    """Round an INR amount to the nearest Rs. 5."""
    return float(round(amount / 5.0) * 5)


def bom_cost(
    bom: list[MaterialQty],
    owned_materials: list[str] | None = None,
) -> dict:
    """Compute itemized BOM lines and total INR cost range rounded to the nearest Rs. 5."""
    prices = load_prices()
    owned_set = {m.strip().lower() for m in (owned_materials or []) if m and m.strip()}

    lines: list[BomLine] = []
    unknown: list[str] = []
    total_lo = 0.0
    total_hi = 0.0

    for item in bom:
        mid = item.material_id.strip()
        if mid not in prices:
            unknown.append(mid)
            continue

        entry = prices[mid]
        is_owned = mid.lower() in owned_set
        unit_lo = 0.0 if is_owned else float(entry["price_lo"])
        unit_hi = 0.0 if is_owned else float(entry["price_hi"])
        qty = max(0.0, float(item.qty))

        lines.append(
            BomLine(
                material_id=mid,
                name=entry["name"],
                qty=qty,
                unit_cost_lo=unit_lo,
                unit_cost_hi=unit_hi,
                owned=is_owned,
            )
        )
        total_lo += unit_lo * qty
        total_hi += unit_hi * qty

    return {
        "lines": lines,
        "cost_lo": _round_to_nearest_5(total_lo),
        "cost_hi": _round_to_nearest_5(total_hi),
        "unknown": unknown,
    }
