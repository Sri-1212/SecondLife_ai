"""Unit tests for Prompt 2: config, schemas, llm wrapper, and /api/llm-test."""

from types import SimpleNamespace

import pytest
from google.genai import errors
from pydantic import BaseModel, ValidationError

from app import llm
from app.config import Settings, settings
from app.routers.api import llm_test
from app.schemas import (
    BomLine,
    ConditionReport,
    Defect,
    Idea,
    MaterialQty,
    Plan,
    PlanStep,
    RankedIdea,
    UserProfile,
)


def test_settings_defaults():
    cfg = Settings(_env_file=None)
    assert cfg.GEMINI_MODEL == "gemini-2.5-flash"
    assert cfg.EMBED_MODEL == "gemini-embedding-001"
    assert isinstance(cfg.MOCK_LLM, bool)


def test_schema_constraints_and_defaults():
    defect = Defect(type="crack", severity=0.8, location="corner")
    report = ConditionReport(object="wooden crate", defects=[defect], image_quality="good")
    assert report.damage_score == 0.0

    with pytest.raises(ValidationError):
        Defect(type="crack", severity=1.5)

    with pytest.raises(ValidationError):
        ConditionReport(object="box", image_quality="invalid")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        UserProfile(budget_inr=-10)

    with pytest.raises(ValidationError):
        UserProfile(skill=3)

    idea = Idea(
        title="Desk Caddy",
        summary="Simple organizer",
        ladder_level="repurpose",
        materials=[MaterialQty(material_id="wood_glue", qty=1)],
    )
    ranked = RankedIdea(idea=idea, score=0.9, feature_scores={"f_b": 1.0}, why=["Under budget"])
    plan = Plan(
        idea_id="idea-1",
        steps=[PlanStep(n=1, text="Sand edges")],
        bom=[BomLine(material_id="wood_glue", name="Wood Glue", qty=1)],
    )
    assert ranked.score == 0.9
    assert plan.steps[0].n == 1


def test_mock_llm_outputs(monkeypatch):
    monkeypatch.setattr(settings, "MOCK_LLM", True)

    report = llm.generate_json("Inspect image", ConditionReport, agent="test")
    assert isinstance(report, ConditionReport)
    assert report.object == "wooden crate"

    idea = llm.generate_json("Propose idea", Idea, agent="test")
    assert isinstance(idea, Idea)

    plan = llm.generate_json("Make plan", Plan, agent="test")
    assert isinstance(plan, Plan)

    class Wrapper(BaseModel):
        items: list[Idea]

    wrapped = llm.generate_json("List ideas", Wrapper, agent="test")
    assert isinstance(wrapped, Wrapper)
    assert len(wrapped.items) == 1

    text = llm.generate_text("Say hello", agent="test")
    assert "SecondLife AI" in text

    vecs_a = llm.embed(["wooden crate", "desk organizer"])
    vecs_b = llm.embed(["wooden crate", "desk organizer"])
    assert len(vecs_a) == 2
    assert len(vecs_a[0]) == 64
    assert vecs_a == vecs_b
    assert llm.embed([]) == []


def test_generate_json_retries_once_on_validation_error(monkeypatch):
    monkeypatch.setattr(settings, "MOCK_LLM", False)
    calls = {"n": 0}

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return SimpleNamespace(text='{"object": "crate", "image_quality": "bad_value"}')
            return SimpleNamespace(text='{"object": "wooden crate", "image_quality": "good"}')

    monkeypatch.setattr(llm, "_get_client", lambda: SimpleNamespace(models=FakeModels()))

    result = llm.generate_json("Analyze", ConditionReport, agent="perception")
    assert calls["n"] == 2
    assert result.object == "wooden crate"


def test_generate_json_raises_after_second_validation_failure(monkeypatch):
    monkeypatch.setattr(settings, "MOCK_LLM", False)

    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text="not-json")

    monkeypatch.setattr(llm, "_get_client", lambda: SimpleNamespace(models=FakeModels()))

    with pytest.raises(ValueError, match="failed validation"):
        llm.generate_json("Analyze", ConditionReport, agent="perception")


def test_retry_on_429_and_503(monkeypatch):
    monkeypatch.setattr(settings, "MOCK_LLM", False)
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    attempts = {"n": 0}

    class FakeModels:
        def generate_content(self, **kwargs):
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise errors.APIError(429, {"error": {"message": "rate limit"}}, None)
            return SimpleNamespace(text="Hello!")

    monkeypatch.setattr(llm, "_get_client", lambda: SimpleNamespace(models=FakeModels()))

    out = llm.generate_text("Say hello", agent="test")
    assert out == "Hello!"
    assert attempts["n"] == 3


def test_llm_test_route_in_mock_mode(monkeypatch):
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    res = llm_test()
    assert res["mock"] is True
    assert isinstance(res["reply"], str) and len(res["reply"]) > 0
