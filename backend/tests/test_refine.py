"""Unit and integration tests for Prompt 13: refinement chat agent, apply_delta, and /api/refine."""

import pytest

from app import db, pfar, pipeline
from app.agents import refine, retrieval
from app.config import settings
from app.routers import api
from app.schemas import ConditionReport, Idea, MaterialQty, UserProfile


def test_rule_shortcuts_skip_llm_call(monkeypatch):
    def fail_llm(*args, **kwargs):
        raise AssertionError("llm.generate_json should not be called for obvious shortcuts")

    monkeypatch.setattr(refine.llm, "generate_json", fail_llm)
    profile = UserProfile(budget_inr=500, tools=["drill", "hammer"], skill=2, time_hours=3.0)

    d_cheap = refine.parse_refinement("Cheaper", profile)
    assert d_cheap.budget_multiplier == pytest.approx(0.6)
    assert d_cheap.reply

    d_nodrill = refine.parse_refinement("no drilling please", profile)
    assert "drill" in d_nodrill.forbid_tools
    assert d_nodrill.reply

    d_easy = refine.parse_refinement("make it easier", profile)
    assert d_easy.skill_override == 0
    assert d_easy.reply

    d_kids = refine.parse_refinement("For kids room", profile)
    assert d_kids.safety_context == "kids"
    assert d_kids.reply


def test_apply_delta_updates_profile_and_pfar_forbids_tools():
    profile = UserProfile(
        budget_inr=500,
        tools=["drill", "hammer"],
        skill=2,
        time_hours=3.0,
        preferences=["storage"],
        forbidden_tools=[],
    )
    delta = refine.ProfileDelta(
        budget_multiplier=0.6,
        forbid_tools=["drill"],
        add_tools=["sandpaper"],
        add_preferences=["natural wood"],
        skill_override=0,
        time_hours=1.5,
        reply="Updated!",
    )

    updated = refine.apply_delta(profile, delta)
    assert updated.budget_inr == pytest.approx(300.0)
    assert "drill" in updated.forbidden_tools
    assert "drill" not in updated.tools
    assert "hammer" in updated.tools
    assert "sandpaper" in updated.tools
    assert updated.skill == 0
    assert updated.time_hours == pytest.approx(1.5)
    assert "natural wood" in updated.preferences

    # set_budget overrides budget_multiplier when explicitly provided
    delta_exact = refine.ProfileDelta(set_budget=150, budget_multiplier=0.6)
    assert refine.apply_delta(profile, delta_exact).budget_inr == pytest.approx(150.0)

    # Ideas needing forbidden tools must fail pfar.hard_ok
    drill_idea = Idea(
        id="i_drill",
        title="Wall Shelf",
        summary="Drill bracket holes.",
        ladder_level="upcycle",
        tools_needed=["drill"],
    )
    ok, reason = pfar.hard_ok(drill_idea, updated, cost_lo=0.0, hazard_ok=True)
    assert ok is False
    assert "forbidden tool" in reason.lower()


def test_refine_endpoint_uses_cached_pool_and_handles_kids_and_no_glue(tmp_path, monkeypatch):
    retrieval._KB_CACHE = None
    retrieval._BM25_CACHE = None
    retrieval._MATRIX_CACHE = None
    monkeypatch.setattr(retrieval, "EMBEDDINGS_PATH", tmp_path / "embeddings.json")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()

    session_id = "sess-refine-1"
    report = ConditionReport(object="wooden crate", category="wood", materials=["pine wood"])
    db.insert_item("item-ref-1", session_id, "uploads/crate.jpg", report.model_dump_json())

    profile = UserProfile(
        budget_inr=500,
        tools=["hammer", "sandpaper", "drill", "glue_gun"],
        skill=2,
        time_hours=4.0,
        preferences=[],
    )
    pipeline.run_ideas("item-ref-1", profile)

    # Ensure ideation is NOT called during /api/refine
    monkeypatch.setattr(
        "app.agents.ideation.generate_candidates",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("ideation must not run on refine")),
    )

    # 1. 'Cheaper' shortcut halves+reduces budget by 0.6x and re-ranks cached pool
    res_cheap = api.refine_ideas(
        api.RefineRequest(
            item_id="item-ref-1",
            message="Cheaper",
            profile=profile,
            session_id=session_id,
        )
    )
    assert res_cheap["profile"].budget_inr == pytest.approx(300.0)
    assert len(res_cheap["ranked"]) == 3
    assert res_cheap["reply"]

    # 2. "I don't have glue" forbids glue_gun and removes glue_gun ideas sensibly
    res_noglue = api.refine_ideas(
        api.RefineRequest(
            item_id="item-ref-1",
            message="I don't have glue",
            profile=res_cheap["profile"],
            session_id=session_id,
        )
    )
    assert "glue_gun" in res_noglue["profile"].forbidden_tools
    assert all("glue_gun" not in r.idea.tools_needed for r in res_noglue["ranked"])

    # 3. 'For kids room' removes heavy sharp tools (e.g. saw) and reduces f_q for small parts
    res_kids = api.refine_ideas(
        api.RefineRequest(
            item_id="item-ref-1",
            message="For kids room",
            profile=res_noglue["profile"],
            session_id=session_id,
        )
    )
    assert all("saw" not in r.idea.tools_needed and "cutter" not in r.idea.tools_needed for r in res_kids["ranked"])
    assert len(res_kids["ranked"]) >= 1
