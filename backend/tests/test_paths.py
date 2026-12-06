"""Tests for Prompt 20: Circular Path Advisor (CPA), path_writer fallback, and /api/paths/advise."""

from fastapi.testclient import TestClient
import pytest

from app import db, llm, main, paths
from app.agents import hazard, path_writer
from app.config import settings
from app.schemas import ConditionReport, Defect, Idea


@pytest.fixture(autouse=True)
def isolated_paths_env(tmp_path, monkeypatch):
    """Run path tests in MOCK_LLM mode with an isolated SQLite database."""
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "paths_test.db")
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def test_condition_label_thresholds():
    assert paths.condition_label(0.0) == "good"
    assert paths.condition_label(0.29) == "good"
    assert paths.condition_label(0.30) == "fair"
    assert paths.condition_label(0.59) == "fair"
    assert paths.condition_label(0.60) == "poor"
    assert paths.condition_label(0.95) == "poor"


def test_hazard_block_returns_only_recycle():
    power_bank = ConditionReport(
        object="swollen lithium power bank",
        category="electronics",
        materials=["lithium battery", "plastic"],
        damage_score=0.7,
        hazard_hints=["swollen battery"],
    )
    scores = paths.score_paths(power_bank, hazard_level="block", goal="money", s_make=0.9)
    assert list(scores.keys()) == ["recycle"]
    assert 0.0 <= scores["recycle"] <= 1.0


def test_good_textile_goal_help_ranks_donate_first():
    shirt = ConditionReport(
        object="cotton jacket",
        category="textile",
        materials=["cotton"],
        damage_score=0.1,
    )
    scores = paths.score_paths(shirt, hazard_level="none", goal="help", s_make=0.5)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    assert ranked[0][0] == "donate"


def test_high_damage_metal_scores_recycle_high():
    rusted_pan = ConditionReport(
        object="dented steel container",
        category="metal",
        materials=["steel"],
        defects=[Defect(type="rust", severity=0.85, location="base")],
        damage_score=0.85,
    )
    scores = paths.score_paths(rusted_pan, hazard_level="none", goal="balanced", s_make=0.5)
    assert scores["recycle"] >= 0.8
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    assert ranked[0][0] == "recycle"


def test_goal_money_boosts_sell():
    chair = ConditionReport(
        object="wooden chair",
        category="furniture",
        materials=["wood"],
        damage_score=0.25,
    )
    balanced = paths.score_paths(chair, hazard_level="none", goal="balanced", s_make=0.5)
    money = paths.score_paths(chair, hazard_level="none", goal="money", s_make=0.5)
    assert money["sell"] > balanced["sell"]


def test_all_scores_within_0_to_1():
    for cat in ("furniture", "glassware", "textile", "electronics", "plastic", "metal", "wood", "paper", "other"):
        for dmg in (0.0, 0.45, 1.0):
            for goal in paths.VALID_GOALS:
                report = ConditionReport(object=cat, category=cat, materials=[cat], damage_score=dmg)
                scores = paths.score_paths(report, hazard_level="none", goal=goal, s_make=0.75)
                assert set(scores.keys()) == {"make", "donate", "sell", "recycle"}
                for val in scores.values():
                    assert 0.0 <= val <= 1.0


def test_sell_price_band_rounded_to_10_and_scrap_band_valid():
    for cat in ("furniture", "glassware", "textile", "electronics", "plastic", "metal", "wood", "paper", "other"):
        for dmg in (0.1, 0.45, 0.8):
            report = ConditionReport(object=cat, category=cat, materials=[cat], damage_score=dmg)
            lo, hi = paths.sell_price_band(report)
            assert lo % 10 == 0
            assert hi % 10 == 0
            assert 0 <= lo <= hi

            scrap_lo, scrap_hi = paths.recycle_value_band(report)
            assert 0 <= scrap_lo <= scrap_hi


def test_co2_for_path_and_why_sentences():
    chair = ConditionReport(
        object="wooden chair",
        category="furniture",
        materials=["wood"],
        damage_score=0.2,
    )
    co2_sell, basis_sell = paths.co2_for_path(chair, "sell")
    co2_rec, basis_rec = paths.co2_for_path(chair, "recycle")
    assert co2_sell > co2_rec > 0
    assert "wood" in basis_sell
    assert "recovery factor" in basis_rec

    why = paths.why_sentences(
        "sell",
        {"condition_label": "good", "goal": "money", "co2e_saved_kg": co2_sell, "sell_band": (400, 2500)},
    )
    assert len(why) >= 2
    assert any("Rs. 400 - Rs. 2500" in line for line in why)


def test_path_writer_falls_back_cleanly_on_llm_error(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("LLM unavailable")

    monkeypatch.setattr(llm, "generate_json", boom)
    chair = ConditionReport(
        object="wooden chair",
        category="furniture",
        materials=["wood"],
        damage_score=0.2,
    )
    guidance = paths.get_category_guidance("furniture")
    draft = path_writer.write_path_copy(chair, "good", guidance)
    assert "Wooden Chair" in draft.suggested_title
    assert "good condition" in draft.suggested_description
    assert len(draft.donate_checklist) >= 1
    assert len(draft.recycle_checklist) >= 1


def test_paths_advise_endpoint_wooden_chair_and_power_bank():
    chair = ConditionReport(
        object="wooden chair",
        category="furniture",
        materials=["wood"],
        damage_score=0.15,
    )
    chair_hazard = hazard.check_condition(chair)
    db.insert_item(
        item_id="chair-1",
        session_id="sess-1",
        image_path="uploads/chair.jpg",
        condition_json=chair.model_dump_json(),
        hazard_json=chair_hazard.model_dump_json(),
    )
    db.save_ideas(
        "chair-1",
        [Idea(id="i1", title="Refinish chair", summary="Sand and oil", ladder_level="repair")],
        scores=[0.82],
    )

    power_bank = ConditionReport(
        object="power bank",
        category="electronics",
        materials=["lithium battery", "plastic"],
        damage_score=0.65,
        hazard_hints=["swollen battery"],
    )
    pb_hazard = hazard.check_condition(power_bank)
    db.insert_item(
        item_id="pb-1",
        session_id="sess-1",
        image_path="uploads/pb.jpg",
        condition_json=power_bank.model_dump_json(),
        hazard_json=pb_hazard.model_dump_json(),
    )

    with TestClient(main.app) as client:
        # 404 for unknown item
        missing = client.post("/api/paths/advise", json={"item_id": "missing", "goal": "balanced"})
        assert missing.status_code == 404

        # Wooden chair: money vs help changes recommendation
        res_money = client.post(
            "/api/paths/advise",
            json={"item_id": "chair-1", "goal": "money", "city": "Bengaluru"},
        )
        assert res_money.status_code == 200
        body_money = res_money.json()
        assert body_money["safe_mode"] is False
        assert body_money["condition_label"] == "good"
        assert len(body_money["paths"]) == 4
        assert body_money["recommended_path"] == "sell"
        sell_opt = next(p for p in body_money["paths"] if p["path"] == "sell")
        assert sell_opt["value_band_inr"] == [400, 2500]
        assert body_money["suggested_title"]
        assert body_money["suggested_description"]

        res_help = client.post(
            "/api/paths/advise",
            json={"item_id": "chair-1", "goal": "help"},
        )
        assert res_help.status_code == 200
        assert res_help.json()["recommended_path"] == "donate"

        # Power bank: hazard block -> safe_mode true, only recycle
        res_pb = client.post(
            "/api/paths/advise",
            json={"item_id": "pb-1", "goal": "money"},
        )
        assert res_pb.status_code == 200
        body_pb = res_pb.json()
        assert body_pb["safe_mode"] is True
        assert body_pb["recommended_path"] == "recycle"
        assert [p["path"] for p in body_pb["paths"]] == ["recycle"]
        assert len(body_pb["hazard_guidance"]) >= 1
