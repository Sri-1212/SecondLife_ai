"""Unit tests for Prompt 6: ideation validator, pipeline run_ideas, and /api/ideas error handling."""

import sqlite3

from fastapi import HTTPException
import pytest

from app import db, pipeline
from app.agents import ideation, retrieval
from app.config import settings
from app.routers import api
from app.schemas import ConditionReport, Idea, MaterialQty, UserProfile


def test_validate_ideas_drops_unknown_card_ids_and_materials_and_unsafe_ideas():
    raw = [
        Idea(
            id="raw_a",
            title="Desk Caddy",
            summary="Use wood glue and sandpaper to build a desk organizer.",
            ladder_level="repurpose",
            tools_needed=["sandpaper"],
            materials=[
                MaterialQty(material_id="wood_glue_small", qty=1),
                MaterialQty(material_id="magic_unicorns", qty=2),
            ],
            source_card_ids=["kb002", "nonexistent_card"],
        ),
        Idea(
            id="raw_b",
            title="Battery Disassembly Lamp",
            summary="Open the battery pack and cut live wire for LED power.",
            ladder_level="upcycle",
            tools_needed=["pliers"],
            materials=[MaterialQty(material_id="led_strip_m", qty=1)],
            source_card_ids=["kb050"],
        ),
        Idea(
            id="raw_c",
            title="Storage Bin Repair",
            summary="Hammer loose nails back in cleanly.",
            ladder_level="repair",
            tools_needed=["hammer"],
            materials=[MaterialQty(material_id="nails_pack", qty=1)],
            source_card_ids=["kb001"],
        ),
    ]

    valid, dropped = ideation.validate_ideas(
        raw_ideas=raw,
        allowed_card_ids={"kb001", "kb002", "kb050"},
        valid_material_ids={"wood_glue_small", "nails_pack", "led_strip_m"},
    )

    assert len(valid) == 2
    assert valid[0].id == "idea_1"
    assert valid[1].id == "idea_2"

    # Unknown card ID and unknown material ID dropped from first idea
    assert valid[0].source_card_ids == ["kb002"]
    assert [m.material_id for m in valid[0].materials] == ["wood_glue_small"]

    # Unsafe idea dropped completely
    assert all("Battery" not in i.title for i in valid)
    assert any("nonexistent_card" in d for d in dropped)
    assert any("magic_unicorns" in d for d in dropped)
    assert any("unsafe" in d.lower() for d in dropped)


def test_generate_candidates_retries_once_when_fewer_than_four_remain(monkeypatch):
    calls = {"n": 0}
    good_idea = Idea(
        title="Crate Storage",
        summary="Sand and reinforce joints.",
        ladder_level="repair",
        tools_needed=["hammer"],
        materials=[MaterialQty(material_id="nails_pack", qty=1)],
        source_card_ids=["kb001"],
    )
    bad_idea = Idea(
        title="Open Battery",
        summary="Open the battery inside.",
        ladder_level="upcycle",
        source_card_ids=["kb001"],
    )

    def fake_generate_json(prompt, schema, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return ideation.IdeaList(ideas=[good_idea, bad_idea])
        return ideation.IdeaList(ideas=[good_idea] * 5)

    monkeypatch.setattr("app.agents.ideation.llm.generate_json", fake_generate_json)

    report = ConditionReport(object="wooden crate", category="wood", materials=["wood"])
    cards = [
        {
            "id": "kb001",
            "title": "Crate Bin",
            "summary": "Repair crate",
            "ladder_level": "repair",
            "tools_needed": ["hammer"],
            "materials_needed": ["nails_pack"],
        }
    ]
    out = ideation.generate_candidates(report, cards, UserProfile())
    assert calls["n"] == 2
    assert len(out) == 5
    assert [i.id for i in out] == ["idea_1", "idea_2", "idea_3", "idea_4", "idea_5"]


def test_run_ideas_safe_mode_on_blocked_hazard(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()

    report = ConditionReport(
        object="swollen power bank",
        category="electronics",
        materials=["plastic", "lithium battery"],
    )
    db.insert_item("item-pb", "sess-1", "uploads/pb.jpg", report.model_dump_json())

    res = pipeline.run_ideas("item-pb", UserProfile())
    assert res["safe_mode"] is True
    assert res["ranked"] == []
    assert res["pool_size"] == 0
    assert len(res["guidance"]) >= 1


def test_ideas_endpoint_happy_path_and_502_on_invalid_json(tmp_path, monkeypatch):
    retrieval._KB_CACHE = None
    retrieval._BM25_CACHE = None
    retrieval._MATRIX_CACHE = None
    monkeypatch.setattr(retrieval, "EMBEDDINGS_PATH", tmp_path / "embeddings.json")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()

    report = ConditionReport(object="wooden crate", category="wood", materials=["pine wood"])
    db.insert_item("item-crate", "sess-1", "uploads/crate.jpg", report.model_dump_json())

    req = api.IdeasRequest(
        item_id="item-crate",
        profile=UserProfile(
            budget_inr=300,
            tools=["hammer", "sandpaper"],
            skill=0,
            time_hours=2,
            preferences=["plants"],
        ),
    )
    res = api.generate_ideas(req)
    assert res["safe_mode"] is False
    assert len(res["ranked"]) == 3
    assert all(0.0 < r.score <= 1.0 for r in res["ranked"])
    assert all(len(r.why) == 3 for r in res["ranked"])
    assert "rejected" in res
    assert res["pool_size"] >= 4

    with sqlite3.connect(tmp_path / "test.db") as conn:
        count = conn.execute("SELECT COUNT(*) FROM ideas WHERE item_id = 'item-crate'").fetchone()[0]
    assert count == res["pool_size"]

    # Invalid JSON ValueError from llm.generate_json must return HTTP 502 cleanly
    monkeypatch.setattr(
        "app.pipeline.ideation.generate_candidates",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("bad schema json")),
    )
    with pytest.raises(HTTPException) as exc:
        api.generate_ideas(req)
    assert exc.value.status_code == 502


def test_build_prompt_includes_pool_diversity_and_preference_rules():
    report = ConditionReport(object="wooden crate", category="wood", materials=["pine wood"])
    cards = [
        {
            "id": "kb001",
            "title": "Crate Bin",
            "summary": "Repair crate",
            "ladder_level": "repair",
            "tools_needed": ["hammer"],
            "materials_needed": ["nails_pack"],
        }
    ]
    profile = UserProfile(preferences=["desk organizer", "natural wood"])

    prompt = ideation._build_prompt(
        report=report,
        cards=cards,
        profile=profile,
        allowed_materials=["nails_pack"],
        allowed_tools=["hammer", "drill"],
    )
    lower = prompt.lower()

    assert "no two ideas may share the same end-use" in lower
    assert "under rs.100" in lower
    assert "no power tools" in lower
    assert "hands, scissors, or hammer only" in lower
    assert "at least 3 ideas" in lower
    assert "at least 2 mid-range ideas" in lower
    assert "at least 2 ambitious ideas that need power tools" in lower
    assert "preferences" in lower
    assert "at least 2 ideas whose tags[] match a preference" in lower

