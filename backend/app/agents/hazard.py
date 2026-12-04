"""Rule-based hazard and safety gate using backend/data/hazards.json."""

import json
from pathlib import Path
import re

from app.schemas import ConditionReport, HazardResult, Idea

HAZARDS_PATH = Path(__file__).resolve().parents[2] / "data" / "hazards.json"

# Extra DIY action phrases that are always unsafe inside a proposed idea.
DANGEROUS_IDEA_PHRASES = [
    "open the battery",
    "open battery",
    "puncture battery",
    "cut live wire",
    "live wire",
    "strip live wire",
    "cut power cord",
    "smash crt",
    "break cfl",
    "break fluorescent",
    "puncture aerosol",
    "sand asbestos",
    "cut gas cylinder",
]


def _load_rules() -> list[dict]:
    """Load safety rules from hazards.json."""
    return json.loads(HAZARDS_PATH.read_text(encoding="utf-8"))


def _matches_keyword(text: str, keyword: str) -> bool:
    """Case-insensitive whole-word/phrase match (e.g. 'battery' won't match 'batten')."""
    kw = keyword.strip().lower()
    if not kw:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


def check_condition(report: ConditionReport) -> HazardResult:
    """Evaluate a ConditionReport against safety rules and LLM hazard hints."""
    parts = [
        report.object,
        report.category,
        *report.materials,
        *(d.type for d in report.defects),
        *(d.location for d in report.defects),
        *report.hazard_hints,
    ]
    searchable = " | ".join(p.strip().lower() for p in parts if p and p.strip())

    # Synthesize cracked/chipped glass phrase if glass item has structural chip/crack defects.
    defect_types = {d.type.strip().lower() for d in report.defects}
    has_glass = any("glass" in s for s in [report.object.lower(), report.category.lower(), *(m.lower() for m in report.materials)])
    if has_glass and (defect_types & {"crack", "missing_part"} or "chipped" in searchable):
        searchable += " | chipped glass"

    rules = _load_rules()
    matches: list[str] = []
    messages: list[str] = []
    guidance: list[str] = []
    level = "none"

    for rule in rules:
        if any(_matches_keyword(searchable, kw) for kw in rule.get("keywords", [])):
            matches.append(rule["id"])
            messages.append(rule["message"])
            guidance.append(rule["guidance"])
            if rule["severity"] == "block":
                level = "block"
            elif rule["severity"] == "warn" and level == "none":
                level = "warn"

    return HazardResult(
        level=level,  # type: ignore[arg-type]
        matches=matches,
        messages=messages,
        guidance=guidance,
    )


def check_idea(idea: Idea) -> tuple[bool, list[str]]:
    """Return (is_safe, reasons); flags ideas with blocked hazards or unsafe DIY steps."""
    parts = [
        idea.title,
        idea.summary,
        *idea.tags,
        *idea.tools_needed,
        *(m.material_id.replace("_", " ") for m in idea.materials),
    ]
    searchable = " | ".join(p.strip().lower() for p in parts if p and p.strip())

    reasons: list[str] = []
    for phrase in DANGEROUS_IDEA_PHRASES:
        if _matches_keyword(searchable, phrase):
            reasons.append(f"Unsafe action mentioned: '{phrase}'")

    for rule in _load_rules():
        if rule.get("severity") != "block":
            continue
        if any(_matches_keyword(searchable, kw) for kw in rule.get("keywords", [])):
            reasons.append(f"Blocked hazard '{rule['id']}': {rule['message']}")

    return (len(reasons) == 0, reasons)
