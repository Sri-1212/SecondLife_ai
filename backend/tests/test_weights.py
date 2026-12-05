"""Unit and integration tests for Prompt 12: PFAR feedback weight learning."""

import sqlite3

import pytest

from app import db, pfar, pipeline
from app.agents import retrieval
from app.config import settings
from app.routers import api
from app.schemas import ConditionReport, UserProfile


def test_update_weights_sums_to_one_and_clamps_extremes():
    weights = dict(pfar.DEFAULT_WEIGHTS)
    feats = {"f_b": 1.0, "f_t": 0.0, "f_s": 0.0, "f_p": 0.0, "f_r": 0.0, "f_e": 0.0, "f_q": 0.0}

    updated = pfar.update_weights(weights, feats, rating=5, mean_rating=3, eta=0.1)
    assert sum(updated.values()) == pytest.approx(1.0)
    assert all(w > 0.0 for w in updated.values())

    # Extreme eta should still clamp [0.02, 0.5] before normalization and sum to 1.0
    extreme = pfar.update_weights(weights, feats, rating=5, mean_rating=1, eta=5.0)
    assert sum(extreme.values()) == pytest.approx(1.0)
    assert extreme["f_b"] < 0.6


def test_high_rating_on_cheap_idea_increases_wb_and_low_rating_decreases_it():
    weights = dict(pfar.DEFAULT_WEIGHTS)
    cheap_features = {
        "f_b": 1.0,
        "f_t": 0.2,
        "f_s": 0.2,
        "f_p": 0.2,
        "f_r": 0.2,
        "f_e": 0.1,
        "f_q": 0.2,
    }

    after_high = pfar.update_weights(weights, cheap_features, rating=5, mean_rating=3, eta=0.1)
    assert sum(after_high.values()) == pytest.approx(1.0)
    assert after_high["f_b"] > weights["f_b"]

    after_low = pfar.update_weights(weights, cheap_features, rating=1, mean_rating=3, eta=0.1)
    assert sum(after_low.values()) == pytest.approx(1.0)
    assert after_low["f_b"] < weights["f_b"]


def test_feedback_endpoint_and_pipeline_uses_session_weights(tmp_path, monkeypatch):
    retrieval._KB_CACHE = None
    retrieval._BM25_CACHE = None
    retrieval._MATRIX_CACHE = None
    monkeypatch.setattr(retrieval, "EMBEDDINGS_PATH", tmp_path / "embeddings.json")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()

    session_id = "sess-learn-1"
    report = ConditionReport(object="wooden crate", category="wood", materials=["pine wood"])
    db.insert_item("item-learn-1", session_id, "uploads/crate.jpg", report.model_dump_json())

    profile = UserProfile(
        budget_inr=300,
        tools=["hammer", "sandpaper"],
        skill=0,
        time_hours=2.0,
        preferences=["desk organizer"],
    )
    ideas_res = pipeline.run_ideas("item-learn-1", profile)

    # Pick the ranked idea with highest budget fit (f_b)
    best_budget_ranked = max(ideas_res["ranked"], key=lambda r: r.feature_scores["f_b"])
    assert best_budget_ranked.feature_scores["f_b"] > 0.5

    # First 5-star rating uses default weights and mean_rating=3.0
    res1 = api.submit_feedback(
        api.FeedbackRequest(
            session_id=session_id,
            item_id="item-learn-1",
            idea_id=best_budget_ranked.idea.id,
            rating=5,
            built=True,
        )
    )
    assert res1["status"] == "ok"
    assert res1["mean_rating"] == 3.0
    assert sum(res1["updated_weights"].values()) == pytest.approx(1.0)
    assert res1["updated_weights"]["f_b"] > pfar.DEFAULT_WEIGHTS["f_b"]

    # Second 5-star rating computes running mean from session feedback and persists weights
    res2 = api.submit_feedback(
        api.FeedbackRequest(
            session_id=session_id,
            item_id="item-learn-1",
            idea_id=best_budget_ranked.idea.id,
            rating=5,
            built=True,
        )
    )
    assert res2["mean_rating"] == 5.0
    assert sum(res2["updated_weights"].values()) == pytest.approx(1.0)
    assert res2["updated_weights"]["f_b"] > pfar.DEFAULT_WEIGHTS["f_b"]

    with sqlite3.connect(tmp_path / "test.db") as conn:
        fb_count = conn.execute(
            "SELECT COUNT(*) FROM feedback WHERE session_id = ? AND built = 1",
            (session_id,),
        ).fetchone()[0]
    assert fb_count == 2

    # pipeline.run_ideas must load session weights from user_weights and pass them to rank()
    seen_weights: list[dict[str, float] | None] = []
    orig_rank = pfar.rank

    def spy_rank(ideas, prof, rep, weights=None, k=3):
        seen_weights.append(weights)
        return orig_rank(ideas, prof, rep, weights=weights, k=k)

    monkeypatch.setattr(pfar, "rank", spy_rank)
    pipeline.run_ideas("item-learn-1", profile)
    assert len(seen_weights) == 1
    assert seen_weights[0] is not None
    assert seen_weights[0]["f_b"] == pytest.approx(res2["updated_weights"]["f_b"])
