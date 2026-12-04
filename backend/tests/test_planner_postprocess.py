"""Unit tests for Prompt 9: planner post-processing, /api/plan, and /api/history."""

import sqlite3

from fastapi import HTTPException
import pytest

from app import db, pipeline
from app.agents import planner, retrieval
from app.config import settings
from app.routers import api
from app.schemas import BomLine, ConditionReport, Idea, MaterialQty, Plan, PlanStep, UserProfile


def test_postprocess_plan_drops_unknown_computes_csv_cost_and_sums_hours():
    report = ConditionReport(
        object="wooden crate",
        category="wood",
        materials=["pine wood", "steel nails"],
    )
    idea = Idea(
        id="idea_1",
        title="Reinforced Wooden Crate Storage Bin",
        summary="Re-nail and sand the crate.",
        ladder_level="repair",
        tools_needed=["hammer", "sandpaper"],
        skill_level=1,
        source_card_ids=["kb001"],
    )
    profile = UserProfile(
        budget_inr=300,
        tools=["hammer", "sandpaper"],
        skill=1,
        time_hours=2.0,
        owned_materials=["sandpaper_sheet"],
    )

    # Fake LLM Plan containing two known materials and one unknown material (plus bogus prices/CO2).
    fake_llm_plan = Plan(
        idea_id="wrong_id",
        steps=[
            PlanStep(n=1, text="Hammer loose corner nails.", tools=["hammer"], minutes=15),
            PlanStep(n=2, text="Glue the joint and let dry.", tools=[], minutes=30),
            PlanStep(n=3, text="Sand rough edges smooth.", tools=["sandpaper"], minutes=45),
        ],
        bom=[
            BomLine(material_id="wood_glue_small", name="Wood Glue", qty=1, unit_cost_lo=999, unit_cost_hi=999),
            BomLine(material_id="sandpaper_sheet", name="Sandpaper", qty=2, unit_cost_lo=999, unit_cost_hi=999),
            BomLine(material_id="unobtainium_varnish", name="Fake Varnish", qty=1),
        ],
        cost_lo=999.0,
        cost_hi=999.0,
        co2e_saved_kg=99.0,
        difficulty="beginner",
        total_hours=99.0,
        safety_notes=["Wear a dust mask while sanding."],
    )

    result = planner.postprocess_plan(fake_llm_plan, report, idea, profile)

    assert result.idea_id == "idea_1"
    # Unknown material dropped and flagged
    bom_ids = [line.material_id for line in result.bom]
    assert bom_ids == ["wood_glue_small", "sandpaper_sheet"]
    assert any("model suggestion removed" in note.lower() for note in result.safety_notes)

    # Cost computed from prices.csv (sandpaper_sheet is owned => 0, wood_glue_small => 50..90)
    assert result.cost_lo == 50.0
    assert result.cost_hi == 90.0
    sandpaper_line = next(line for line in result.bom if line.material_id == "sandpaper_sheet")
    assert sandpaper_line.owned is True
    assert sandpaper_line.unit_cost_lo == 0.0

    # Hours summed from step minutes: (15 + 30 + 45) / 60 = 1.5
    assert result.total_hours == 1.5
    assert result.co2e_saved_kg == 1.12
    assert result.difficulty == "intermediate"
    assert result.disclaimer == planner.PLAN_DISCLAIMER


def test_plan_and_history_endpoints(tmp_path, monkeypatch):
    retrieval._KB_CACHE = None
    retrieval._BM25_CACHE = None
    retrieval._MATRIX_CACHE = None
    monkeypatch.setattr(retrieval, "EMBEDDINGS_PATH", tmp_path / "embeddings.json")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()

    report = ConditionReport(object="wooden crate", category="wood", materials=["pine wood"])
    db.insert_item("item-1", "sess-abc", "uploads/crate.jpg", report.model_dump_json())

    profile = UserProfile(
        budget_inr=300,
        tools=["hammer", "sandpaper"],
        skill=0,
        time_hours=2.0,
        owned_materials=["sandpaper_sheet"],
    )
    ideas_res = pipeline.run_ideas("item-1", profile)
    chosen = ideas_res["ranked"][0].idea

    plan = api.create_plan(
        api.PlanRequest(
            item_id="item-1",
            idea_id=chosen.id,
            profile=profile,
            language="en",
        )
    )
    assert plan.idea_id == chosen.id
    assert len(plan.steps) >= 1
    assert plan.cost_lo <= plan.cost_hi
    assert plan.co2e_saved_kg == 1.12
    assert plan.disclaimer == planner.PLAN_DISCLAIMER

    with sqlite3.connect(tmp_path / "test.db") as conn:
        plan_count = conn.execute("SELECT COUNT(*) FROM plans WHERE item_id = 'item-1'").fetchone()[0]
    assert plan_count == 1

    history = api.read_history(session_id="sess-abc")
    assert len(history["items"]) == 1
    assert history["items"][0]["id"] == "item-1"
    assert history["items"][0]["object"] == "wooden crate"
    assert history["items"][0]["chosen_idea_title"] == chosen.title
    assert history["totals"]["plans"] == 1
    assert history["totals"]["co2e_saved_kg"] == 1.12
    assert history["totals"]["cost_hi"] == plan.cost_hi

    # Missing idea_id must return 404
    with pytest.raises(HTTPException) as exc:
        api.create_plan(
            api.PlanRequest(item_id="item-1", idea_id="nonexistent_idea", profile=profile)
        )
    assert exc.value.status_code == 404
