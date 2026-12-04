"""Pydantic v2 data contracts for SecondLife AI."""

from typing import Literal
from pydantic import BaseModel, Field


class Defect(BaseModel):
    """Single detected defect on the uploaded object."""

    type: str
    severity: float = Field(default=0.5, ge=0.0, le=1.0)
    location: str = ""


class ConditionReport(BaseModel):
    """Structured inspection output from the perception agent."""

    object: str
    category: str = ""
    materials: list[str] = Field(default_factory=list)
    defects: list[Defect] = Field(default_factory=list)
    damage_score: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    image_quality: Literal["good", "blurry", "dark", "no_object"] = "good"
    hazard_hints: list[str] = Field(default_factory=list)


class HazardResult(BaseModel):
    """Rule-based safety gate result for an inspected object."""

    level: Literal["none", "warn", "block"] = "none"
    matches: list[str] = Field(default_factory=list)
    messages: list[str] = Field(default_factory=list)
    guidance: list[str] = Field(default_factory=list)


class UserProfile(BaseModel):
    """User constraints and preferences used by PFAR and the planner."""

    budget_inr: float = Field(default=500.0, ge=0.0)
    tools: list[str] = Field(default_factory=list)
    skill: int = Field(default=0, ge=0, le=2)
    time_hours: float = Field(default=2.0, ge=0.0)
    preferences: list[str] = Field(default_factory=list)
    owned_materials: list[str] = Field(default_factory=list)
    forbidden_tools: list[str] = Field(default_factory=list)


class MaterialQty(BaseModel):
    """Material identifier and required quantity."""

    material_id: str
    qty: float = Field(default=1.0, ge=0.0)


class Idea(BaseModel):
    """Candidate reuse, repair, repurpose, or upcycle idea."""

    id: str = ""
    title: str
    summary: str
    ladder_level: Literal["repair", "reuse", "repurpose", "upcycle"]
    tools_needed: list[str] = Field(default_factory=list)
    skill_level: int = Field(default=0, ge=0, le=2)
    materials: list[MaterialQty] = Field(default_factory=list)
    est_hours: float = Field(default=1.0, ge=0.0)
    tags: list[str] = Field(default_factory=list)
    source_card_ids: list[str] = Field(default_factory=list)
    quality: float = Field(default=0.7, ge=0.0, le=1.0)


class RankedIdea(BaseModel):
    """Idea scored and explained by PFAR."""

    idea: Idea
    score: float = Field(default=0.0, ge=0.0)
    feature_scores: dict[str, float] = Field(default_factory=dict)
    why: list[str] = Field(default_factory=list)


class PlanStep(BaseModel):
    """Single actionable step in a DIY plan."""

    n: int = Field(ge=1)
    text: str
    tools: list[str] = Field(default_factory=list)
    minutes: int = Field(default=10, ge=0)
    safety: str = ""


class BomLine(BaseModel):
    """Bill of materials line item with deterministic INR unit costs."""

    material_id: str
    name: str
    qty: float = Field(default=1.0, ge=0.0)
    unit_cost_lo: float = Field(default=0.0, ge=0.0)
    unit_cost_hi: float = Field(default=0.0, ge=0.0)
    owned: bool = False


class Plan(BaseModel):
    """Complete execution plan with grounded cost and CO2 savings."""

    idea_id: str
    steps: list[PlanStep] = Field(default_factory=list)
    bom: list[BomLine] = Field(default_factory=list)
    cost_lo: float = Field(default=0.0, ge=0.0)
    cost_hi: float = Field(default=0.0, ge=0.0)
    co2e_saved_kg: float = Field(default=0.0, ge=0.0)
    difficulty: str = "beginner"
    total_hours: float = Field(default=1.0, ge=0.0)
    safety_notes: list[str] = Field(default_factory=list)
    disclaimer: str = "Verify structural strength and wear protective gear before starting."
