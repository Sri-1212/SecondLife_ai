"""LLM copywriter agent for sell/donate listing text and prep checklists."""

import json
import logging

from pydantic import BaseModel, Field

from app import llm
from app.schemas import ConditionReport

logger = logging.getLogger("secondlife.path_writer")


class PathCopyDraft(BaseModel):
    """Text-only copy generated for path guidance and listing prefill."""

    suggested_title: str
    suggested_description: str
    donate_checklist: list[str] = Field(default_factory=list)
    recycle_checklist: list[str] = Field(default_factory=list)


def _fallback_copy(report: ConditionReport, cond_label: str, guidance: dict) -> PathCopyDraft:
    """Deterministic template text used if the LLM call fails or returns empty fields."""
    obj_raw = (report.object or "household item").strip()
    obj_title = obj_raw.title()
    materials = ", ".join(m.strip() for m in report.materials[:3] if m.strip())
    material_note = f" Made of {materials}." if materials else ""
    defect_note = (
        f" Minor notes: {', '.join(d.type.replace('_', ' ') for d in report.defects[:2])}."
        if report.defects
        else ""
    )

    title = f"{cond_label.capitalize()} {obj_title} for Reuse"[:100]
    description = (
        f"Pre-owned {obj_raw} in {cond_label} condition.{material_note}{defect_note} "
        "Available for local pickup or reuse."
    )[:1000]

    donate_items = [str(x).strip() for x in guidance.get("donate_prep", []) if str(x).strip()]
    recycle_items = [str(x).strip() for x in guidance.get("recycle_prep", []) if str(x).strip()]
    return PathCopyDraft(
        suggested_title=title,
        suggested_description=description,
        donate_checklist=donate_items[:4],
        recycle_checklist=recycle_items[:3],
    )


def write_path_copy(
    report: ConditionReport,
    cond_label: str,
    guidance: dict,
) -> PathCopyDraft:
    """Generate listing title/description and friendly checklists, falling back cleanly on error."""
    fallback = _fallback_copy(report, cond_label, guidance)
    donate_source = guidance.get("donate_prep", [])
    recycle_source = guidance.get("recycle_prep", [])

    prompt = (
        "You write concise, helpful circular-economy listing text in Indian English.\n"
        f"Object: {report.object}\n"
        f"Category: {report.category or 'household'}\n"
        f"Condition: {cond_label}\n"
        f"Materials: {', '.join(report.materials) if report.materials else 'unknown'}\n"
        f"Defects: {', '.join(d.type for d in report.defects) if report.defects else 'none'}\n\n"
        f"Allowed donate prep items (choose/rephrase ONLY from these): {json.dumps(donate_source)}\n"
        f"Allowed recycle prep items (choose/rephrase ONLY from these): {json.dumps(recycle_source)}\n\n"
        "Rules:\n"
        "- Write ONLY text: suggested_title (<= 80 chars), suggested_description (2 short sentences), "
        "donate_checklist (2-4 short items), recycle_checklist (2-3 short items).\n"
        "- Do NOT invent any organisation names, phone numbers, URLs, prices, or CO2 numbers.\n"
        "- Base donate_checklist and recycle_checklist strictly on the allowed prep items above."
    )

    try:
        draft = llm.generate_json(prompt, PathCopyDraft, agent="path_writer")
    except Exception as exc:
        logger.warning("path_writer LLM failed; using deterministic template fallback: %s", exc)
        return fallback

    title = (draft.suggested_title or "").strip()
    description = (draft.suggested_description or "").strip()
    donate_list = [s.strip() for s in draft.donate_checklist if isinstance(s, str) and s.strip()]
    recycle_list = [s.strip() for s in draft.recycle_checklist if isinstance(s, str) and s.strip()]

    # Replace generic mock-schema placeholders or empty fields with clean template text.
    if not title or title.lower().endswith("suggested_title"):
        title = fallback.suggested_title
    if not description or description.lower().endswith("suggested_description"):
        description = fallback.suggested_description
    if not donate_list or any(item.lower().endswith("donate_checklist") for item in donate_list):
        donate_list = fallback.donate_checklist
    if not recycle_list or any(item.lower().endswith("recycle_checklist") for item in recycle_list):
        recycle_list = fallback.recycle_checklist

    return PathCopyDraft(
        suggested_title=title[:100],
        suggested_description=description[:1000],
        donate_checklist=donate_list[:4],
        recycle_checklist=recycle_list[:3],
    )
