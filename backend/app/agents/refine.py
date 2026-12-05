"""Refinement agent: parses natural-language chat tweaks into UserProfile deltas."""

import json
from pathlib import Path
import re

from pydantic import BaseModel, Field

from app import llm
from app.schemas import Idea, UserProfile

PROJECTS_PATH = Path(__file__).resolve().parents[2] / "data" / "kb" / "projects.json"

KIDS_SHARP_TOOLS = {"cutter", "saw", "scissors", "needle", "knife", "blade", "chisel"}
KIDS_SMALL_PART_MATERIALS = {
    "nails_pack",
    "screws_pack",
    "washers_nuts_pack",
    "button_pack",
    "magnet_strip_pack",
    "needle_set",
    "bamboo_skewer_pack",
    "tea_light_led_pack",
}
KIDS_HAZARD_TERMS = ("sharp", "blade", "cutter", "needle", "small parts", "choking", "nails", "screws")


class ProfileDelta(BaseModel):
    """Structured profile change extracted from a refinement chat message."""

    budget_multiplier: float | None = None
    set_budget: int | None = None
    forbid_tools: list[str] = Field(default_factory=list)
    add_tools: list[str] = Field(default_factory=list)
    add_preferences: list[str] = Field(default_factory=list)
    skill_override: int | None = Field(default=None, ge=0, le=2)
    time_hours: float | None = Field(default=None, ge=0.0)
    safety_context: str | None = None
    reply: str = ""


def _load_allowed_tools() -> list[str]:
    """Return sorted exact tool names from the project knowledge base."""
    if not PROJECTS_PATH.exists():
        return ["cutter", "drill", "glue_gun", "hammer", "paintbrush", "sandpaper", "saw", "scissors", "screwdriver"]
    cards = json.loads(PROJECTS_PATH.read_text(encoding="utf-8"))
    return sorted({tool for card in cards for tool in card.get("tools_needed", [])})


def _merge_unique(existing: list[str], additions: list[str]) -> list[str]:
    """Append stripped non-empty items without case-insensitive duplicates."""
    seen = {item.strip().lower() for item in existing if item and item.strip()}
    merged = [item.strip() for item in existing if item and item.strip()]
    for item in additions:
        cleaned = item.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            merged.append(cleaned)
    return merged


def _match_shortcuts(message: str) -> ProfileDelta | None:
    """Return a deterministic ProfileDelta for obvious refinement phrases before calling LLM."""
    text = message.strip().lower()
    if not text:
        return ProfileDelta(reply="Tell me what you'd like to adjust, such as budget, tools, or difficulty.")

    delta_kwargs: dict = {}
    forbid: list[str] = []
    prefs: list[str] = []
    notes: list[str] = []

    if re.search(r"\bcheaper\b", text):
        delta_kwargs["budget_multiplier"] = 0.6
        notes.append("lowered your budget by 40%")

    if re.search(r"\bno\s+drilling\b|\bno\s+drill\b|\bwithout\s+drill(?:ing)?\b", text):
        forbid.append("drill")
        notes.append("excluded ideas that need a drill")

    if re.search(r"\beasier\b", text):
        delta_kwargs["skill_override"] = 0
        notes.append("switched to beginner-friendly ideas")

    if re.search(r"\bkids?\b|\bchildren\b|\btoddler\b", text):
        delta_kwargs["safety_context"] = "kids"
        prefs.append("kids safe")
        notes.append("prioritized kid-safe ideas without sharp tools or small parts")

    if not notes:
        return None

    return ProfileDelta(
        **delta_kwargs,
        forbid_tools=forbid,
        add_preferences=prefs,
        reply=f"Done — I {', '.join(notes)} and re-ranked your ideas.",
    )


def parse_refinement(message: str, profile: UserProfile) -> ProfileDelta:
    """Parse a user chat message into a ProfileDelta using shortcuts first, then Gemini."""
    shortcut = _match_shortcuts(message)
    if shortcut is not None:
        return shortcut

    allowed_tools = _load_allowed_tools()
    prompt = (
        "You translate a user's DIY refinement chat message into a structured ProfileDelta.\n\n"
        f"Current UserProfile:\n{profile.model_dump_json(indent=2)}\n\n"
        f"Allowed tool names:\n{', '.join(allowed_tools)}\n\n"
        f"User message: {message.strip()}\n\n"
        "Rules:\n"
        "- Only populate fields that the user clearly asked to change; leave all other optional fields null or empty [].\n"
        "- If the user asks for cheaper / lower budget without an exact number, set budget_multiplier (e.g. 0.6).\n"
        "- If the user specifies an exact INR budget, set set_budget.\n"
        "- If the user says they don't have or don't want a tool (e.g. 'I don't have glue' or 'no saw'), add the closest exact tool name(s) from Allowed tool names (e.g. 'glue_gun', 'saw') to forbid_tools, and optionally add a short preference like 'no glue' to add_preferences.\n"
        "- If the user mentions kids/children/nursery safety, set safety_context to 'kids'.\n"
        "- Set reply to a short, friendly 1-sentence confirmation.\n"
    )
    return llm.generate_json(
        prompt=prompt,
        schema=ProfileDelta,
        agent="refine",
        temperature=0.2,
    )


def apply_delta(profile: UserProfile, delta: ProfileDelta) -> UserProfile:
    """Apply a ProfileDelta immutably and return an updated UserProfile."""
    if delta.set_budget is not None:
        new_budget = float(max(0, delta.set_budget))
    elif delta.budget_multiplier is not None:
        new_budget = round(max(0.0, profile.budget_inr * float(delta.budget_multiplier)), 2)
    else:
        new_budget = profile.budget_inr

    new_forbidden = _merge_unique(profile.forbidden_tools, delta.forbid_tools)
    forbidden_set = {t.lower() for t in new_forbidden}

    merged_tools = _merge_unique(profile.tools, delta.add_tools)
    new_tools = [t for t in merged_tools if t.lower() not in forbidden_set]

    new_preferences = _merge_unique(profile.preferences, delta.add_preferences)
    new_skill = max(0, min(2, delta.skill_override)) if delta.skill_override is not None else profile.skill
    new_time = max(0.0, float(delta.time_hours)) if delta.time_hours is not None else profile.time_hours

    return profile.model_copy(
        update={
            "budget_inr": new_budget,
            "tools": new_tools,
            "skill": new_skill,
            "time_hours": new_time,
            "preferences": new_preferences,
            "forbidden_tools": new_forbidden,
        }
    )


def apply_safety_context(ideas: list[Idea], safety_context: str | None) -> list[Idea]:
    """When safety_context is 'kids', penalize f_q (quality) or drop ideas with sharp tools/small parts."""
    if not safety_context or safety_context.strip().lower() != "kids":
        return ideas

    adjusted: list[Idea] = []
    for idea in ideas:
        tools_low = {t.strip().lower() for t in idea.tools_needed if t and t.strip()}
        mats_low = {m.material_id.strip().lower() for m in idea.materials}
        text_low = f"{idea.title} {idea.summary}".lower()

        has_heavy_sharp = bool(tools_low & {"cutter", "saw", "needle", "knife", "blade", "chisel"})
        if has_heavy_sharp:
            # Remove ideas requiring heavy sharp cutting tools for kids-room safety.
            continue

        has_minor_sharp_or_small_parts = (
            bool(tools_low & KIDS_SHARP_TOOLS)
            or bool(mats_low & KIDS_SMALL_PART_MATERIALS)
            or any(term in text_low for term in KIDS_HAZARD_TERMS)
        )
        if has_minor_sharp_or_small_parts:
            # Reduce model quality score f_q sharply so kid-safe options rank first.
            adjusted.append(idea.model_copy(update={"quality": round(idea.quality * 0.2, 3)}))
        else:
            adjusted.append(idea)

    return adjusted
