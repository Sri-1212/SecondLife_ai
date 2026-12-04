"""Deterministic CO2e savings estimator backed by object_mass.csv and emission_factors.csv."""

import csv
from pathlib import Path
import re

from app.schemas import ConditionReport

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
OBJECT_MASS_PATH = DATA_DIR / "object_mass.csv"
EMISSION_FACTORS_PATH = DATA_DIR / "emission_factors.csv"
DEFAULT_MASS_KG = 0.5

_MASS_CACHE: dict[str, float] | None = None
_FACTORS_CACHE: dict[str, float] | None = None

# Maps common material phrases from perception output to emission_factors.csv keys.
_MATERIAL_ALIASES: list[tuple[str, str]] = [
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
    ("corrugated", "paper_cardboard"),
    ("wood", "wood"),
    ("timber", "wood"),
    ("pine", "wood"),
    ("plywood", "wood"),
    ("oak", "wood"),
    ("teak", "wood"),
    ("mdf", "wood"),
    ("glass", "glass"),
    ("steel", "steel"),
    ("iron", "steel"),
    ("tin", "steel"),
    ("aluminium", "aluminium"),
    ("aluminum", "aluminium"),
    ("ceramic", "ceramic"),
    ("porcelain", "ceramic"),
    ("terracotta", "ceramic"),
    ("clay", "ceramic"),
    ("rubber", "rubber"),
    ("tyre", "rubber"),
    ("tire", "rubber"),
]


def _load_object_masses() -> dict[str, float]:
    """Load and cache keyword -> typical mass (kg) from object_mass.csv."""
    global _MASS_CACHE
    if _MASS_CACHE is not None:
        return _MASS_CACHE

    masses: dict[str, float] = {}
    with OBJECT_MASS_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            kw = (row.get("object_keyword") or "").strip().lower()
            if kw:
                masses[kw] = float(row["typical_mass_kg"])

    _MASS_CACHE = masses
    return _MASS_CACHE


def _load_emission_factors() -> dict[str, float]:
    """Load and cache material -> kg CO2e/kg from emission_factors.csv."""
    global _FACTORS_CACHE
    if _FACTORS_CACHE is not None:
        return _FACTORS_CACHE

    factors: dict[str, float] = {}
    with EMISSION_FACTORS_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            mat = (row.get("material") or "").strip().lower()
            if mat:
                factors[mat] = float(row["kg_co2e_per_kg"])

    _FACTORS_CACHE = factors
    return _FACTORS_CACHE


def _matches_phrase(text: str, phrase: str) -> bool:
    """Case-insensitive whole-word/phrase check to avoid substring false matches."""
    pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _estimate_mass(object_name: str) -> tuple[float, str | None]:
    """Match the longest keyword in object_name against object_mass.csv, else default 0.5 kg."""
    masses = _load_object_masses()
    normalized = object_name.strip().lower()
    for kw in sorted(masses.keys(), key=len, reverse=True):
        if _matches_phrase(normalized, kw):
            return masses[kw], kw
    return DEFAULT_MASS_KG, None


def _match_emission_factor(material_name: str) -> tuple[str, float] | None:
    """Resolve a material name to (factor_key, kg_co2e_per_kg), or None if unknown."""
    factors = _load_emission_factors()
    normalized = material_name.strip().lower()
    if not normalized:
        return None

    if normalized in factors:
        return normalized, factors[normalized]

    for alias, factor_key in _MATERIAL_ALIASES:
        if factor_key in factors and _matches_phrase(normalized, alias):
            return factor_key, factors[factor_key]

    return None


def co2e_saved(report: ConditionReport) -> tuple[float, str]:
    """Estimate avoided CO2e (kg, rounded to 2 decimals) and return (kg, basis)."""
    if not report.materials:
        return 0.0, "not estimated"

    matched_factor = _match_emission_factor(report.materials[0])
    if matched_factor is None:
        return 0.0, "not estimated"

    factor_key, factor_val = matched_factor
    mass_kg, matched_kw = _estimate_mass(report.object)
    kg_saved = round(mass_kg * factor_val, 2)

    mass_note = f"matched '{matched_kw}'" if matched_kw else "default mass"
    basis = f"{mass_kg:g} kg ({mass_note}) x {factor_val:g} kg CO2e/kg ({factor_key})"
    return kg_saved, basis
