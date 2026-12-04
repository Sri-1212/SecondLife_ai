"""Planner agent: generates step-by-step DIY plans and applies deterministic post-processing."""

import json
import logging

from pydantic import BaseModel, Field

from app import llm
from app.agents import retrieval
from app.schemas import ConditionReport, Idea, MaterialQty, Plan, PlanStep, UserProfile
from app.tools import co2, pricing

logger = logging.getLogger("secondlife.planner")

PLAN_DISCLAIMER = (
    "Estimates are approximate. Follow safety instructions. Preview images are AI concepts."
)
DIFFICULTY_BY_SKILL = {
    0: "beginner",
    1: "intermediate",
    2: "advanced",
}


class RawPlanDraft(BaseModel):
    """LLM-only plan schema without prices or CO2 (those are computed deterministically)."""

    steps: list[PlanStep] = Field(default_factory=list)
    bom: list[MaterialQty] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)
    difficulty: str = "beginner"


def _load_cited_cards(source_card_ids: list[str]) -> list[dict]:
    """Fetch compact details for KB cards cited by the chosen idea."""
    if not source_card_ids:
        return []
    wanted = set(source_card_ids)
    cards = retrieval.load_kb()
    return [
        {
            "id": c["id"],
            "title": c["title"],
            "summary": c["summary"],
            "tools": c.get("tools_needed", []),
            "materials": c.get("materials_needed", []),
            "safety_notes": c.get("safety_notes", ""),
        }
        for c in cards
        if c.get("id") in wanted
    ]


def _build_prompt(
    report: ConditionReport,
    idea: Idea,
    profile: UserProfile,
    cited_cards: list[dict],
    allowed_materials: list[str],
    language: str,
) -> str:
    """Construct the planner prompt without asking the model for prices or CO2."""
    return (
        "You are a careful DIY repair and upcycling coach.\n"
        f"Write a practical, beginner-friendly step-by-step plan in language '{language}'.\n"
        "Use short, simple sentences and clear numbered steps.\n\n"
        f"ConditionReport:\n{report.model_dump_json(indent=2)}\n\n"
        f"ChosenIdea:\n{idea.model_dump_json(indent=2)}\n\n"
        "UserConstraints:\n"
        f"- tools: {profile.tools}\n"
        f"- skill_level: {profile.skill} (0=beginner, 1=intermediate, 2=advanced)\n"
        f"- available_time_hours: {profile.time_hours}\n"
        f"- forbidden_tools: {profile.forbidden_tools}\n\n"
        f"CitedKnowledgeBaseCards:\n{json.dumps(cited_cards, indent=2)}\n\n"
        "Allowed material_ids (use ONLY these exact IDs in bom[]):\n"
        f"{', '.join(allowed_materials)}\n\n"
        "Requirements:\n"
        "1. Return numbered steps (n=1, 2, ...) with short text, tools used, realistic minutes, and a step safety note when needed.\n"
        "2. Return bom[] using ONLY material_id values from Allowed material_ids above with numeric qty.\n"
        "3. Include general safety_notes covering PPE (gloves/mask/goggles), ventilation, and supervising children around sharp tools.\n"
        "4. Set difficulty to beginner, intermediate, or advanced.\n"
        "5. Do NOT include or guess INR prices, money amounts, or CO2 numbers.\n"
    )


def postprocess_plan(
    raw_plan: RawPlanDraft | Plan,
    report: ConditionReport,
    idea: Idea,
    profile: UserProfile,
) -> Plan:
    """Drop unknown BOM materials, compute CSV costs & CO2e, sum hours, and attach disclaimer."""
    prices = pricing.load_prices()

    # Renumber steps cleanly 1..N and sum minutes for deterministic total_hours.
    clean_steps = [
        step.model_copy(update={"n": idx, "minutes": max(0, int(step.minutes))})
        for idx, step in enumerate(raw_plan.steps, start=1)
    ]
    total_hours = round(sum(step.minutes for step in clean_steps) / 60.0, 2)

    known_items: list[MaterialQty] = []
    removed_notes: list[str] = []
    for entry in raw_plan.bom:
        mid = entry.material_id.strip()
        if mid not in prices:
            logger.info("planner dropped unknown material_id '%s' (model suggestion removed)", mid)
            removed_notes.append(f"Model suggestion removed: '{mid}' is not in the price catalog.")
            continue
        known_items.append(MaterialQty(material_id=mid, qty=max(0.0, float(entry.qty))))

    cost_res = pricing.bom_cost(known_items, profile.owned_materials)
    co2_kg, _ = co2.co2e_saved(report)

    safety_notes = [note.strip() for note in raw_plan.safety_notes if note and note.strip()]
    safety_notes.extend(removed_notes)

    return Plan(
        idea_id=idea.id,
        steps=clean_steps,
        bom=cost_res["lines"],
        cost_lo=cost_res["cost_lo"],
        cost_hi=cost_res["cost_hi"],
        co2e_saved_kg=co2_kg,
        difficulty=DIFFICULTY_BY_SKILL.get(idea.skill_level, "beginner"),
        total_hours=total_hours,
        safety_notes=safety_notes,
        disclaimer=PLAN_DISCLAIMER,
    )


def make_plan(
    report: ConditionReport,
    idea: Idea,
    profile: UserProfile,
    language: str = "en",
) -> Plan:
    """Generate a grounded step-by-step DIY plan for the chosen idea."""
    cited_cards = _load_cited_cards(idea.source_card_ids)
    allowed_materials = sorted(pricing.load_prices().keys())

    prompt = _build_prompt(report, idea, profile, cited_cards, allowed_materials, language)
    draft = llm.generate_json(
        prompt=prompt,
        schema=RawPlanDraft,
        agent="planner",
        temperature=0.3,
    )
    return postprocess_plan(draft, report, idea, profile)
