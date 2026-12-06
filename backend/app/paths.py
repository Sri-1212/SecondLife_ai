"""Circular Path Advisor (CPA): deterministic scoring, price/scrap bands, CO2, and guidance."""

import csv
import json
from pathlib import Path
from typing import Literal

from app.schemas import ConditionReport
from app.tools import co2

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PATH_FACTORS_CSV = DATA_DIR / "path_factors.csv"
SCRAP_RATES_CSV = DATA_DIR / "scrap_rates.csv"
PATH_GUIDANCE_JSON = DATA_DIR / "path_guidance.json"

_PATH_FACTORS_CACHE: dict[str, dict] | None = None
_SCRAP_RATES_CACHE: dict[str, tuple[float, float]] | None = None
_PATH_GUIDANCE_CACHE: dict[str, dict] | None = None

VALID_GOALS = ("balanced", "money", "help", "eco", "creative")

GOAL_MULTIPLIERS: dict[str, dict[str, float]] = {
    "balanced": {"make": 1.00, "donate": 1.00, "sell": 1.00, "recycle": 1.00},
    "money": {"make": 0.95, "donate": 0.80, "sell": 1.35, "recycle": 1.10},
    "help": {"make": 0.85, "donate": 1.35, "sell": 0.80, "recycle": 0.95},
    "eco": {"make": 1.15, "donate": 1.15, "sell": 1.00, "recycle": 1.25},
    "creative": {"make": 1.35, "donate": 0.90, "sell": 0.85, "recycle": 0.85},
}

_CATEGORY_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("furniture", "chair", "table", "desk", "shelf", "cabinet", "sofa", "stool", "bench", "bed"), "furniture"),
    (("glassware", "glass", "jar", "tumbler", "bowl", "mug", "cup", "bottle"), "glassware"),
    (("textile", "fabric", "cloth", "clothing", "garment", "shirt", "jeans", "towel", "curtain", "linen"), "textile"),
    (("electronics", "electronic", "phone", "laptop", "tablet", "power bank", "charger", "monitor", "cable", "speaker", "lamp"), "electronics"),
    (("plastic", "bucket", "crate_plastic", "tub", "tupperware"), "plastic"),
    (("metal", "steel", "iron", "aluminium", "aluminum", "copper", "pan", "pot", "utensil", "tin"), "metal"),
    (("wood", "wooden", "timber", "crate", "plank", "plywood", "bamboo"), "wood"),
    (("paper", "cardboard", "book", "notebook", "carton", "magazine"), "paper"),
]

_SCRAP_MATERIAL_ALIASES: list[tuple[str, str]] = [
    ("copper", "copper"),
    ("aluminium", "aluminium"),
    ("aluminum", "aluminium"),
    ("steel", "steel"),
    ("iron", "iron"),
    ("tin", "steel"),
    ("plastic_pet", "plastic_pet"),
    ("pet", "plastic_pet"),
    ("plastic_hdpe", "plastic_hdpe"),
    ("hdpe", "plastic_hdpe"),
    ("plastic", "plastic_hdpe"),
    ("cotton_textile", "cotton_textile"),
    ("cotton", "cotton_textile"),
    ("denim", "cotton_textile"),
    ("textile", "cotton_textile"),
    ("fabric", "cotton_textile"),
    ("cloth", "cotton_textile"),
    ("paper_cardboard", "paper_cardboard"),
    ("cardboard", "paper_cardboard"),
    ("paper", "paper_cardboard"),
    ("wood", "wood"),
    ("pine", "wood"),
    ("timber", "wood"),
    ("plywood", "wood"),
    ("teak", "wood"),
    ("glass", "glass"),
    ("ceramic", "ceramic"),
    ("porcelain", "ceramic"),
    ("clay", "ceramic"),
    ("rubber", "rubber"),
    ("tyre", "rubber"),
    ("tire", "rubber"),
]

_MATERIAL_TO_CATEGORY: dict[str, str] = {
    "wood": "wood",
    "glass": "glassware",
    "cotton_textile": "textile",
    "paper_cardboard": "paper",
    "plastic_pet": "plastic",
    "plastic_hdpe": "plastic",
    "steel": "metal",
    "aluminium": "metal",
    "copper": "metal",
    "iron": "metal",
}

_PATH_CO2_FACTORS: dict[str, float] = {
    "make": 1.0,
    "donate": 1.0,
    "sell": 1.0,
    "recycle": 0.65,
}


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _round_to_10(value: float) -> int:
    return int(round(value / 10.0) * 10)


def load_path_factors() -> dict[str, dict]:
    """Load and cache category factors and resale price bands from path_factors.csv."""
    global _PATH_FACTORS_CACHE
    if _PATH_FACTORS_CACHE is not None:
        return _PATH_FACTORS_CACHE

    factors: dict[str, dict] = {}
    with PATH_FACTORS_CSV.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            cat = (row.get("category") or "").strip().lower()
            if cat:
                factors[cat] = {
                    "donate_factor": float(row["donate_factor"]),
                    "recycle_factor": float(row["recycle_factor"]),
                    "resale_low_inr": int(row["resale_low_inr"]),
                    "resale_high_inr": int(row["resale_high_inr"]),
                }
    _PATH_FACTORS_CACHE = factors
    return _PATH_FACTORS_CACHE


def load_scrap_rates() -> dict[str, tuple[float, float]]:
    """Load and cache scrap INR/kg bands from scrap_rates.csv."""
    global _SCRAP_RATES_CACHE
    if _SCRAP_RATES_CACHE is not None:
        return _SCRAP_RATES_CACHE

    rates: dict[str, tuple[float, float]] = {}
    with SCRAP_RATES_CSV.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            mat = (row.get("material") or "").strip().lower()
            if mat:
                rates[mat] = (float(row["inr_per_kg_lo"]), float(row["inr_per_kg_hi"]))
    _SCRAP_RATES_CACHE = rates
    return _SCRAP_RATES_CACHE


def load_path_guidance() -> dict[str, dict]:
    """Load and cache per-category guidance from path_guidance.json."""
    global _PATH_GUIDANCE_CACHE
    if _PATH_GUIDANCE_CACHE is not None:
        return _PATH_GUIDANCE_CACHE

    _PATH_GUIDANCE_CACHE = json.loads(PATH_GUIDANCE_JSON.read_text(encoding="utf-8"))
    return _PATH_GUIDANCE_CACHE


def resolve_category(report: ConditionReport) -> str:
    """Map ConditionReport category/object/materials to one of the 9 path_factors categories."""
    factors = load_path_factors()
    raw_cat = (report.category or "").strip().lower()
    if raw_cat in factors:
        return raw_cat

    searchable = f"{raw_cat} {(report.object or '').strip().lower()}".strip()
    for keywords, target in _CATEGORY_KEYWORDS:
        if any(kw in searchable for kw in keywords):
            return target

    for mat in report.materials:
        mat_low = mat.strip().lower()
        for alias, scrap_key in _SCRAP_MATERIAL_ALIASES:
            if alias in mat_low and scrap_key in _MATERIAL_TO_CATEGORY:
                return _MATERIAL_TO_CATEGORY[scrap_key]

    return "other"


def get_category_guidance(category: str) -> dict:
    """Return path_guidance.json entry for a category, falling back to 'other'."""
    guidance = load_path_guidance()
    return guidance.get(category) or guidance.get("other", {})


def condition_label(damage_score: float) -> Literal["good", "fair", "poor"]:
    """Map damage_score in [0, 1] to 'good' (<0.3), 'fair' (<0.6), or 'poor'."""
    if damage_score < 0.3:
        return "good"
    if damage_score < 0.6:
        return "fair"
    return "poor"


def _resolve_scrap_material(report: ConditionReport) -> str | None:
    """Resolve the primary material in ConditionReport to a scrap_rates.csv key."""
    rates = load_scrap_rates()
    for mat in report.materials:
        norm = mat.strip().lower()
        if not norm:
            continue
        if norm in rates:
            return norm
        for alias, scrap_key in _SCRAP_MATERIAL_ALIASES:
            if scrap_key in rates and co2._matches_phrase(norm, alias):
                return scrap_key

    cat = resolve_category(report)
    fallback_by_cat = {
        "wood": "wood",
        "furniture": "wood",
        "glassware": "glass",
        "textile": "cotton_textile",
        "paper": "paper_cardboard",
        "plastic": "plastic_hdpe",
        "metal": "steel",
    }
    return fallback_by_cat.get(cat)


def sell_price_band(report: ConditionReport) -> tuple[int, int]:
    """Compute condition-adjusted resale price band (INR) rounded to nearest 10."""
    factors = load_path_factors()
    cat = resolve_category(report)
    row = factors.get(cat) or factors["other"]
    base_lo = float(row["resale_low_inr"])
    base_hi = float(row["resale_high_inr"])

    label = condition_label(report.damage_score)
    cond_mult = {"good": 1.0, "fair": 0.65, "poor": 0.35}[label]

    lo = _round_to_10(base_lo * cond_mult)
    hi = _round_to_10(base_hi * cond_mult)
    if base_lo > 0 and lo < 10:
        lo = 10
    if hi < lo:
        hi = lo
    return lo, hi


def recycle_value_band(report: ConditionReport) -> tuple[int, int]:
    """Estimate scrap value band (INR) from estimated object mass and scrap_rates.csv."""
    scrap_key = _resolve_scrap_material(report)
    if not scrap_key:
        return 0, 0
    rates = load_scrap_rates()
    lo_per_kg, hi_per_kg = rates.get(scrap_key, (0.0, 0.0))
    mass_kg, _kw = co2._estimate_mass(report.object or "")
    lo = max(0, int(round(mass_kg * lo_per_kg)))
    hi = max(lo, int(round(mass_kg * hi_per_kg)))
    return lo, hi


def co2_for_path(report: ConditionReport, path: str) -> tuple[float, str]:
    """Estimate kg CO2e saved for a given path using tools/co2.py factors."""
    base_kg, base_basis = co2.co2e_saved(report)
    if base_kg <= 0.0:
        return 0.0, "not estimated"
    factor = _PATH_CO2_FACTORS.get(path, 1.0)
    saved = round(base_kg * factor, 2)
    if factor == 1.0:
        return saved, f"{base_basis} ({path} reuse factor 1.0)"
    return saved, f"{base_basis} x {factor:g} ({path} recovery factor)"


def score_paths(
    report: ConditionReport,
    hazard_level: str = "none",
    goal: str = "balanced",
    s_make: float = 0.5,
) -> dict[str, float]:
    """Compute CPA suitability scores in [0, 1] for all safe circular paths."""
    factors = load_path_factors()
    cat = resolve_category(report)
    cat_row = factors.get(cat) or factors["other"]

    d = _clamp01(report.damage_score)
    goal_key = goal.strip().lower() if goal and goal.strip().lower() in GOAL_MULTIPLIERS else "balanced"
    mult = GOAL_MULTIPLIERS[goal_key]

    # Recycle is always scored from category recycle factor + damage level (damaged items favor recycling).
    base_recycle = float(cat_row["recycle_factor"]) * (0.4 + 0.6 * d)
    if hazard_level == "block":
        # Safe mode: block make, donate, and sell; return only recycle.
        recycle_score = round(_clamp01(base_recycle * mult["recycle"]), 3)
        return {"recycle": max(recycle_score, 0.5)}

    base_make = _clamp01(s_make)
    base_donate = float(cat_row["donate_factor"]) * (1.0 - 0.85 * d)

    mid_resale = (float(cat_row["resale_low_inr"]) + float(cat_row["resale_high_inr"])) / 2.0
    resale_potential = min(1.0, 0.3 + 0.7 * (mid_resale / 1500.0))
    base_sell = resale_potential * (1.0 - 0.9 * d)

    warn_penalty = 0.85 if hazard_level == "warn" else 1.0

    raw_scores = {
        "make": base_make * mult["make"],
        "donate": base_donate * mult["donate"] * warn_penalty,
        "sell": base_sell * mult["sell"] * warn_penalty,
        "recycle": base_recycle * mult["recycle"],
    }
    return {path: round(_clamp01(val), 3) for path, val in raw_scores.items()}


def why_sentences(path: str, numbers: dict) -> list[str]:
    """Produce 2-3 plain-English explanation sentences from computed CPA numbers."""
    cond = numbers.get("condition_label", "fair")
    goal = numbers.get("goal", "balanced")
    co2_kg = float(numbers.get("co2e_saved_kg", 0.0))
    hazard_level = numbers.get("hazard_level", "none")

    reasons: list[str] = []

    if path == "make":
        s_make = float(numbers.get("s_make", 0.5))
        reasons.append(f"DIY suitability score is {s_make:.2f} for an item in {cond} condition.")
        if goal == "creative":
            reasons.append("Your 'creative' goal prioritises making something new.")
        elif co2_kg > 0:
            reasons.append(f"Upcycling keeps materials in use and avoids ~{co2_kg:g} kg CO2e.")
        else:
            reasons.append("Repairing or repurposing extends the object's useful life.")

    elif path == "donate":
        org_types = numbers.get("accepting_org_types") or ["community organisations"]
        reasons.append(f"In {cond} condition, this item can still be directly useful to a {org_types[0]}.")
        if goal == "help":
            reasons.append("Your 'help' goal gives donation the highest priority.")
        elif co2_kg > 0:
            reasons.append(f"Direct reuse avoids ~{co2_kg:g} kg CO2e from manufacturing a replacement.")

    elif path == "sell":
        lo, hi = numbers.get("sell_band", (0, 0))
        reasons.append(f"Estimated local resale value in {cond} condition is Rs. {lo} - Rs. {hi}.")
        if goal == "money":
            reasons.append("Your 'money' goal boosts resale options with strong market value.")
        elif co2_kg > 0:
            reasons.append(f"Reselling avoids ~{co2_kg:g} kg CO2e while recovering cash value.")

    elif path == "recycle":
        stream = numbers.get("recycle_stream", "dry waste")
        rec_lo, rec_hi = numbers.get("recycle_band", (0, 0))
        if hazard_level == "block":
            reasons.append("Safety check flagged a hazard, so DIY, donation, and resale are disabled.")
            reasons.append(f"Route safely to the {stream} stream using authorised drop-off.")
        else:
            reasons.append(f"Best handled via the {stream} recycling stream given its {cond} condition.")
            if rec_hi > 0:
                reasons.append(f"Estimated local scrap value is Rs. {rec_lo} - Rs. {rec_hi}.")
            if co2_kg > 0:
                reasons.append(f"Material recovery avoids ~{co2_kg:g} kg CO2e.")

    return reasons[:3]
