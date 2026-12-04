"""Perception agent: inspects an uploaded object photo into a ConditionReport."""

from app import llm
from app.schemas import ConditionReport, Defect

# Structural defects carry full weight (1.0); cosmetic defects carry 0.3.
CRITICAL_DEFECTS = {"crack", "rot", "rust", "missing_part", "loose_joint", "mould"}
COSMETIC_DEFECTS = {"stain", "scratch", "tear", "dent", "other"}

PERCEPTION_PROMPT = """Inspect this image of an object and return a JSON ConditionReport.

Checklist:
1. object: short name of the main object (e.g. "wooden crate", "glass jar").
2. category: pick ONE from: furniture, glassware, textile, electronics, plastic, metal, wood, paper, other, not_an_object.
   - If this is a selfie, person photo, screenshot, or has no reusable object, set category to "not_an_object" and image_quality to "no_object".
3. materials: list of clearly visible materials (e.g. ["pine wood", "steel nails"]).
4. defects: list ONLY defects clearly visible in the photo. Never guess hidden internal damage.
   - type MUST be one of: crack, rust, rot, stain, tear, missing_part, scratch, loose_joint, dent, mould, other.
   - severity: float from 0.0 (barely visible) to 1.0 (severe).
   - location: short phrase describing where the defect is visible.
5. image_quality: pick ONE from: good, blurry, dark, no_object.
6. hazard_hints: list any visible safety clues (e.g. "battery", "glass edge", "mains wiring", "mould", "rusty sharp edge"); empty list if none.
7. confidence: float from 0.0 to 1.0 indicating confidence in your identification.
8. damage_score: set 0.0 (it will be recomputed deterministically in code).
"""


def compute_damage_score(defects: list[Defect]) -> float:
    """Compute Noisy-OR damage score: D = 1 - prod(1 - w_d * s_d)."""
    if not defects:
        return 0.0

    survival = 1.0
    for defect in defects:
        defect_type = defect.type.strip().lower()
        weight = 1.0 if defect_type in CRITICAL_DEFECTS else 0.3
        risk = min(1.0, max(0.0, weight * defect.severity))
        survival *= 1.0 - risk

    return round(1.0 - survival, 4)


def analyze_image(image_bytes: bytes, mime: str) -> ConditionReport:
    """Call Gemini vision and overwrite damage_score using Noisy-OR."""
    report = llm.generate_json(
        prompt=PERCEPTION_PROMPT,
        schema=ConditionReport,
        image_bytes=image_bytes,
        mime=mime,
        agent="perception",
    )
    # Always compute damage_score in Python rather than trusting the LLM number.
    report.damage_score = compute_damage_score(report.defects)
    return report
