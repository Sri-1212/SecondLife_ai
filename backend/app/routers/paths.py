"""Circular Path Advisor (CPA) router: POST /api/paths/advise."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import db, paths
from app.agents import hazard, path_writer
from app.auth import get_optional_user
from app.schemas import ConditionReport, HazardResult

router = APIRouter(prefix="/api/paths", tags=["paths"])


class PathsAdviseRequest(BaseModel):
    """Request body for POST /api/paths/advise."""

    item_id: str
    goal: Literal["balanced", "money", "help", "eco", "creative"] = "balanced"
    city: str | None = None


class PathOption(BaseModel):
    """Scored circular path option with value band, CO2 savings, and explanation."""

    path: Literal["make", "donate", "sell", "recycle"]
    score: float = Field(ge=0.0, le=1.0)
    recommended: bool = False
    why: list[str] = Field(default_factory=list)
    value_band_inr: list[int] | None = None
    co2e_saved_kg: float = Field(default=0.0, ge=0.0)
    co2_basis: str = ""


class PathGuidanceOut(BaseModel):
    """Category-specific preparation, org types, and stream guidance."""

    accepting_org_types: list[str] = Field(default_factory=list)
    donate_prep: list[str] = Field(default_factory=list)
    donate_not_if: list[str] = Field(default_factory=list)
    recycle_stream: str = "dry waste"
    recycle_prep: list[str] = Field(default_factory=list)
    sell_tips: list[str] = Field(default_factory=list)


class PathsAdviseResponse(BaseModel):
    """Response body for POST /api/paths/advise."""

    item_id: str
    goal: Literal["balanced", "money", "help", "eco", "creative"]
    city: str | None = None
    category: str
    condition_label: Literal["good", "fair", "poor"]
    damage_score: float = Field(ge=0.0, le=1.0)
    safe_mode: bool = False
    hazard: HazardResult
    hazard_guidance: list[str] = Field(default_factory=list)
    recommended_path: Literal["make", "donate", "sell", "recycle"]
    paths: list[PathOption]
    suggested_title: str = ""
    suggested_description: str = ""
    guidance: PathGuidanceOut


def _parse_hazard(item_row: dict, report: ConditionReport) -> HazardResult:
    """Load stored HazardResult for an item, or compute it if missing."""
    raw = (item_row.get("hazard_json") or "").strip()
    if raw and raw != "{}":
        try:
            return HazardResult.model_validate_json(raw)
        except Exception:
            pass
    return hazard.check_condition(report)


@router.post("/advise", response_model=PathsAdviseResponse)
def advise_paths(
    req: PathsAdviseRequest,
    current_user: dict | None = Depends(get_optional_user),
) -> PathsAdviseResponse:
    """Score circular paths for an inspected item and return guidance + copy."""
    item_row = db.get_item(req.item_id)
    if item_row is None:
        raise HTTPException(status_code=404, detail=f"Item '{req.item_id}' not found.")

    item_owner = item_row.get("user_id")
    if item_owner:
        caller_id = current_user["id"] if isinstance(current_user, dict) else None
        if caller_id != item_owner:
            raise HTTPException(status_code=403, detail="You do not have access to this item.")

    report = ConditionReport.model_validate_json(item_row["condition_json"])
    hazard_res = _parse_hazard(item_row, report)

    idea_rows = db.get_ideas(req.item_id)
    s_make = max(0.0, min(1.0, float(idea_rows[0]["score"]))) if idea_rows else 0.5

    cond = paths.condition_label(report.damage_score)
    category = paths.resolve_category(report)
    base_guidance = paths.get_category_guidance(category)
    scores = paths.score_paths(report, hazard_res.level, req.goal, s_make)

    sell_band = paths.sell_price_band(report)
    recycle_band = paths.recycle_value_band(report)
    safe_mode = hazard_res.level == "block"

    if safe_mode:
        suggested_title = ""
        suggested_description = ""
        donate_prep = list(base_guidance.get("donate_prep", []))
        recycle_prep = list(base_guidance.get("recycle_prep", []))
    else:
        copy_draft = path_writer.write_path_copy(report, cond, base_guidance)
        suggested_title = copy_draft.suggested_title
        suggested_description = copy_draft.suggested_description
        donate_prep = copy_draft.donate_checklist or list(base_guidance.get("donate_prep", []))
        recycle_prep = copy_draft.recycle_checklist or list(base_guidance.get("recycle_prep", []))

    ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    recommended_path = ordered[0][0]

    options: list[PathOption] = []
    for path_name, score in ordered:
        co2_kg, co2_basis = paths.co2_for_path(report, path_name)
        value_band: list[int] | None = None
        if path_name == "sell":
            value_band = [sell_band[0], sell_band[1]]
        elif path_name == "recycle":
            value_band = [recycle_band[0], recycle_band[1]]

        why = paths.why_sentences(
            path_name,
            {
                "condition_label": cond,
                "damage_score": report.damage_score,
                "goal": req.goal,
                "s_make": s_make,
                "co2e_saved_kg": co2_kg,
                "hazard_level": hazard_res.level,
                "sell_band": sell_band,
                "recycle_band": recycle_band,
                "recycle_stream": base_guidance.get("recycle_stream", "dry waste"),
                "accepting_org_types": base_guidance.get("accepting_org_types", []),
            },
        )
        options.append(
            PathOption(
                path=path_name,  # type: ignore[arg-type]
                score=score,
                recommended=(path_name == recommended_path),
                why=why,
                value_band_inr=value_band,
                co2e_saved_kg=co2_kg,
                co2_basis=co2_basis,
            )
        )

    guidance_out = PathGuidanceOut(
        accepting_org_types=[] if safe_mode else list(base_guidance.get("accepting_org_types", [])),
        donate_prep=[] if safe_mode else donate_prep,
        donate_not_if=list(base_guidance.get("donate_not_if", [])),
        recycle_stream=str(base_guidance.get("recycle_stream", "dry waste")),
        recycle_prep=recycle_prep,
        sell_tips=[] if safe_mode else list(base_guidance.get("sell_tips", [])),
    )

    return PathsAdviseResponse(
        item_id=req.item_id,
        goal=req.goal,
        city=req.city.strip() if isinstance(req.city, str) and req.city.strip() else None,
        category=category,
        condition_label=cond,
        damage_score=report.damage_score,
        safe_mode=safe_mode,
        hazard=hazard_res,
        hazard_guidance=list(hazard_res.guidance),
        recommended_path=recommended_path,  # type: ignore[arg-type]
        paths=options,
        suggested_title=suggested_title,
        suggested_description=suggested_description,
        guidance=guidance_out,
    )
