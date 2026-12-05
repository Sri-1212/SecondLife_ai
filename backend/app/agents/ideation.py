"""Ideation agent: proposes grounded candidate ideas from retrieved KB cards."""

import csv
import json
import logging
from pathlib import Path

from pydantic import BaseModel

from app import llm
from app.agents import hazard
from app.schemas import ConditionReport, Idea, UserProfile

logger = logging.getLogger("secondlife.ideation")

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PRICES_PATH = DATA_DIR / "prices.csv"
PROJECTS_PATH = DATA_DIR / "kb" / "projects.json"


class IdeaList(BaseModel):
    """Wrapper schema for structured LLM candidate pool output."""

    ideas: list[Idea]


def load_allowed_material_ids() -> list[str]:
    """Return all valid material_id strings from prices.csv."""
    with PRICES_PATH.open("r", encoding="utf-8", newline="") as f:
        return [row["material_id"].strip() for row in csv.DictReader(f) if row.get("material_id")]


def load_allowed_tools() -> list[str]:
    """Return exact tool names used across projects.json."""
    cards = json.loads(PROJECTS_PATH.read_text(encoding="utf-8"))
    return sorted({tool for card in cards for tool in card.get("tools_needed", [])})


def validate_ideas(
    raw_ideas: list[Idea],
    allowed_card_ids: set[str],
    valid_material_ids: set[str],
) -> tuple[list[Idea], list[str]]:
    """Filter invalid card refs, unknown materials, and unsafe ideas; assign idea_1..N IDs."""
    valid_ideas: list[Idea] = []
    dropped: list[str] = []

    for idx, idea in enumerate(raw_ideas, start=1):
        # 1. Keep only source_card_ids present in retrieved cards.
        kept_cards: list[str] = []
        for cid in idea.source_card_ids:
            if cid in allowed_card_ids:
                kept_cards.append(cid)
            else:
                dropped.append(f"idea[{idx}] unknown source_card_id '{cid}'")

        # 2. Keep only material_ids present in prices.csv.
        kept_materials = []
        for mat in idea.materials:
            if mat.material_id in valid_material_ids:
                kept_materials.append(mat)
            else:
                dropped.append(f"idea[{idx}] unknown material_id '{mat.material_id}'")

        cleaned = idea.model_copy(
            update={
                "source_card_ids": kept_cards,
                "materials": kept_materials,
            }
        )

        # 3. Drop unsafe ideas flagged by the rule-based hazard check.
        is_safe, reasons = hazard.check_idea(cleaned)
        if not is_safe:
            dropped.append(f"idea[{idx}] unsafe '{cleaned.title}': {'; '.join(reasons)}")
            continue

        valid_ideas.append(cleaned)

    # Assign clean sequential IDs to surviving candidates.
    numbered = [
        idea.model_copy(update={"id": f"idea_{i}"})
        for i, idea in enumerate(valid_ideas, start=1)
    ]

    if dropped:
        logger.info("ideation_validator dropped=%s", dropped)

    return numbered, dropped


def _build_prompt(
    report: ConditionReport,
    cards: list[dict],
    profile: UserProfile,
    allowed_materials: list[str],
    allowed_tools: list[str],
) -> str:
    """Construct the ideation prompt grounded in retrieved cards and allowed IDs."""
    compact_cards = [
        {
            "id": c["id"],
            "title": c["title"],
            "summary": c["summary"],
            "ladder_level": c.get("ladder_level"),
            "tools": c.get("tools_needed", []),
            "materials": c.get("materials_needed", []),
        }
        for c in cards
    ]

    return (
        "You are a practical DIY reuse and upcycling planner for Indian households.\n"
        "Propose candidate ideas for the inspected object grounded in the retrieved project cards.\n\n"
        f"ConditionReport:\n{report.model_dump_json(indent=2)}\n\n"
        f"UserProfile:\n{profile.model_dump_json(indent=2)}\n\n"
        f"RetrievedProjectCards:\n{json.dumps(compact_cards, indent=2)}\n\n"
        "Allowed material_ids (use ONLY these exact IDs in materials[]):\n"
        f"{', '.join(allowed_materials)}\n\n"
        "Allowed tool names (use ONLY these exact names in tools_needed[]):\n"
        f"{', '.join(allowed_tools)}\n\n"
        "R-ladder priority: repair > reuse > repurpose > upcycle.\n\n"
        "Strict rules:\n"
        "1. Return exactly 8 ideas spanning at least 3 different ladder_level values.\n"
        "2. No two ideas may share the same end-use.\n"
        "3. The pool of 8 must span budgets and effort:\n"
        "   - At least 3 ideas that cost under Rs.100 and need no power tools (hands, scissors, or hammer only).\n"
        "   - At least 2 mid-range ideas (moderate cost and effort).\n"
        "   - At least 2 ambitious ideas that need power tools.\n"
        "4. If UserProfile.preferences is not empty, include at least 2 ideas whose tags[] match a preference.\n"
        "5. Every idea must list source_card_ids chosen ONLY from the RetrievedProjectCards ids above.\n"
        "6. Every material in materials[] must use an exact material_id from the Allowed material_ids list.\n"
        "7. Every tool in tools_needed[] must use an exact name from the Allowed tool names list.\n"
        "8. Never propose unsafe steps or anything involving blocked hazards (e.g. opening batteries, mains wiring).\n"
        "9. Respect visible defects (e.g. do not suggest heavy load-bearing use if joints are loose unless repair is included).\n"
        "10. Set quality (0.0 to 1.0) as an honest feasibility self-score.\n"
    )


def generate_candidates(
    report: ConditionReport,
    cards: list[dict],
    profile: UserProfile,
) -> list[Idea]:
    """Generate ~8 grounded Idea candidates and validate them against KB, CSV, and hazard rules."""
    allowed_materials = load_allowed_material_ids()
    allowed_tools = load_allowed_tools()
    allowed_card_ids = {c["id"] for c in cards}
    valid_material_set = set(allowed_materials)

    prompt = _build_prompt(report, cards, profile, allowed_materials, allowed_tools)
    response = llm.generate_json(
        prompt=prompt,
        schema=IdeaList,
        agent="ideation",
        temperature=0.7,
    )
    valid_ideas, dropped = validate_ideas(response.ideas, allowed_card_ids, valid_material_set)

    # If fewer than 4 valid ideas survive, ask the model once more with feedback on what failed.
    if len(valid_ideas) < 4:
        problem = (
            f"Only {len(valid_ideas)} valid ideas remained after validation (minimum 4 needed). "
            f"Issues dropped: {dropped or 'too few ideas returned'}. "
            "Please return 8 safe, valid ideas using ONLY the provided source_card_ids and allowed material_ids."
        )
        retry_response = llm.generate_json(
            prompt=f"{prompt}\n\nRETRY FEEDBACK:\n{problem}",
            schema=IdeaList,
            agent="ideation_retry",
            temperature=0.7,
        )
        retry_valid, _ = validate_ideas(retry_response.ideas, allowed_card_ids, valid_material_set)
        if len(retry_valid) > len(valid_ideas):
            valid_ideas = retry_valid

    return valid_ideas
