"""Unit tests for Prompt 8: PFAR hard filters, 7 soft features, MMR, and ranking (no API calls)."""

import pytest

from app import pfar
from app.schemas import ConditionReport, Idea, MaterialQty, UserProfile


def _crate_report() -> ConditionReport:
    return ConditionReport(
        object="wooden crate",
        category="wood",
        materials=["pine wood", "steel nails"],
    )


def test_weights_sum_to_one():
    assert sum(pfar.DEFAULT_WEIGHTS.values()) == pytest.approx(1.0)


def test_expensive_idea_over_3x_budget_removed(monkeypatch):
    # led_strip_m (120-220) x 3 => cost_lo = 360 > 3 * 100 = 300
    expensive = Idea(
        id="idea_exp",
        title="LED Wall Feature",
        summary="Attach 3 LED strips.",
        ladder_level="upcycle",
        tools_needed=[],
        materials=[MaterialQty(material_id="led_strip_m", qty=3)],
        est_hours=1.0,
    )
    cheap = Idea(
        id="idea_cheap",
        title="Sanded Bin",
        summary="Sand crate lightly.",
        ladder_level="reuse",
        tools_needed=[],
        materials=[MaterialQty(material_id="sandpaper_sheet", qty=1)],
        est_hours=0.5,
    )

    monkeypatch.setattr(
        pfar.llm,
        "embed",
        lambda texts, agent="pfar": [[1.0, 0.0, 0.0] for _ in texts],
    )

    profile = UserProfile(budget_inr=100, tools=[], skill=0, time_hours=2.0)
    out = pfar.rank([expensive, cheap], profile, _crate_report(), k=3)

    ranked_ids = [r.idea.id for r in out["ranked"]]
    assert ranked_ids == ["idea_cheap"]
    assert len(out["rejected"]) == 1
    assert out["rejected"][0]["id"] == "idea_exp"
    assert "3x budget" in out["rejected"][0]["reason"]
    assert out["message"] is not None  # fewer than k=3 survived


def test_zero_budget_uses_50_inr_floor_for_hard_filter():
    affordable = Idea(
        id="idea_ok",
        title="Basic Glue Repair",
        summary="Use wood glue and nails.",
        ladder_level="repair",
        materials=[MaterialQty(material_id="wood_glue_small", qty=1)],  # cost_lo=50 <= 150
    )
    too_costly = Idea(
        id="idea_costly",
        title="Two LED Strips",
        summary="Needs two LED strips.",
        ladder_level="upcycle",
        materials=[MaterialQty(material_id="led_strip_m", qty=2)],  # cost_lo=240 > 150
    )
    profile = UserProfile(budget_inr=0, time_hours=2.0)
    assert pfar.hard_ok(affordable, profile, 50.0, True)[0] is True
    assert pfar.hard_ok(too_costly, profile, 240.0, True)[0] is False


def test_missing_tool_lowers_ft_without_removing_idea(monkeypatch):
    needs_drill = Idea(
        id="idea_drill",
        title="Drilled Shelf",
        summary="Drill holes and mount.",
        ladder_level="repurpose",
        tools_needed=["hammer", "drill"],
        materials=[MaterialQty(material_id="sandpaper_sheet", qty=1)],
        est_hours=1.0,
    )
    has_all_tools = Idea(
        id="idea_hammer",
        title="Hammered Bin",
        summary="Re-nail loose corner.",
        ladder_level="repair",
        tools_needed=["hammer"],
        materials=[MaterialQty(material_id="sandpaper_sheet", qty=1)],
        est_hours=1.0,
    )

    monkeypatch.setattr(
        pfar.llm,
        "embed",
        lambda texts, agent="pfar": [[1.0, 0.0] for _ in texts],
    )

    profile = UserProfile(budget_inr=500, tools=["hammer"], skill=0, time_hours=2.0)
    out = pfar.rank([needs_drill, has_all_tools], profile, _crate_report(), k=3)

    by_id = {r.idea.id: r for r in out["ranked"]}
    assert "idea_drill" in by_id
    assert "idea_hammer" in by_id
    assert by_id["idea_drill"].feature_scores["f_t"] == pytest.approx(0.5)
    assert by_id["idea_hammer"].feature_scores["f_t"] == pytest.approx(1.0)
    assert by_id["idea_drill"].score < by_id["idea_hammer"].score


def test_skill_gap_formula_beginner_vs_advanced():
    beginner = UserProfile(budget_inr=500, skill=0, time_hours=3.0)
    advanced = UserProfile(budget_inr=500, skill=2, time_hours=3.0)

    idea_lvl_0 = Idea(id="i0", title="L0", summary="Easy", ladder_level="reuse", skill_level=0)
    idea_lvl_1 = Idea(id="i1", title="L1", summary="Mid", ladder_level="repurpose", skill_level=1)
    idea_lvl_2 = Idea(id="i2", title="L2", summary="Hard", ladder_level="upcycle", skill_level=2)

    assert pfar.features(idea_lvl_0, beginner, [1.0], None, 1.0)["f_s"] == pytest.approx(1.0)
    assert pfar.features(idea_lvl_1, beginner, [1.0], None, 1.0)["f_s"] == pytest.approx(0.5)
    assert pfar.features(idea_lvl_2, beginner, [1.0], None, 1.0)["f_s"] == pytest.approx(0.0)
    assert pfar.hard_ok(idea_lvl_2, beginner, 0.0, True)[0] is False

    assert pfar.features(idea_lvl_2, advanced, [1.0], None, 1.0)["f_s"] == pytest.approx(1.0)
    assert pfar.hard_ok(idea_lvl_2, advanced, 0.0, True)[0] is True


def test_mmr_skips_duplicate_vector_in_top_3():
    scores = [0.90, 0.89, 0.80, 0.75]
    vecs = [
        [1.0, 0.0, 0.0],  # idx 0
        [1.0, 0.0, 0.0],  # idx 1: identical to idx 0
        [0.0, 1.0, 0.0],  # idx 2: diverse
        [0.0, 0.0, 1.0],  # idx 3: diverse
    ]
    picked = pfar.mmr(scores, vecs, k=3, mu=0.7)
    assert picked == [0, 2, 3]
    assert 1 not in picked


def test_same_ideas_budget_100_vs_1000_give_different_top_1(monkeypatch):
    cheap_reuse = Idea(
        id="cheap_reuse",
        title="Simple Sanded Basket",
        summary="Sand crate and reuse as pantry basket.",
        ladder_level="reuse",
        tools_needed=["sandpaper"],
        materials=[MaterialQty(material_id="sandpaper_sheet", qty=1)],  # Rs. 15-30
        quality=0.75,
    )
    fancy_repair = Idea(
        id="fancy_repair",
        title="Illuminated Painted Repair Box",
        summary="Repair crate, paint acrylic finish, and add LED strip.",
        ladder_level="repair",
        tools_needed=["sandpaper"],
        materials=[
            MaterialQty(material_id="led_strip_m", qty=1),          # Rs. 120-220
            MaterialQty(material_id="paint_acrylic_small", qty=1),  # Rs. 90-150 -> total 210-370
        ],
        quality=1.0,
    )

    monkeypatch.setattr(
        pfar.llm,
        "embed",
        lambda texts, agent="pfar": [[1.0, 0.0, 0.0] for _ in texts],
    )

    low_budget = UserProfile(budget_inr=100, tools=["sandpaper"], skill=0, time_hours=3.0)
    high_budget = UserProfile(budget_inr=1000, tools=["sandpaper"], skill=0, time_hours=3.0)

    out_100 = pfar.rank([cheap_reuse, fancy_repair], low_budget, _crate_report(), k=3)
    out_1000 = pfar.rank([cheap_reuse, fancy_repair], high_budget, _crate_report(), k=3)

    assert out_100["ranked"][0].idea.id == "cheap_reuse"
    assert out_1000["ranked"][0].idea.id == "fancy_repair"
