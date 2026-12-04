"""Unit tests for Prompt 5b: hybrid retrieval, RRF, and embedding cache."""

import json

from fastapi import HTTPException
import pytest

from app import db
from app.agents import retrieval
from app.config import settings
from app.routers import api
from app.schemas import ConditionReport, Defect, UserProfile


def _reset_retrieval_cache():
    retrieval._KB_CACHE = None
    retrieval._BM25_CACHE = None
    retrieval._MATRIX_CACHE = None


def test_rrf_disjoint_lists_interleaved_and_exact_scores():
    list_a = ["a1", "a2", "a3"]
    list_b = ["b1", "b2", "b3"]

    fused = retrieval.reciprocal_rank_fusion([list_a, list_b], k=60)
    ids = [doc_id for doc_id, _ in fused]
    scores = dict(fused)

    assert ids == ["a1", "b1", "a2", "b2", "a3", "b3"]
    assert scores["a1"] == pytest.approx(1.0 / 61)
    assert scores["b1"] == pytest.approx(1.0 / 61)
    assert scores["a2"] == pytest.approx(1.0 / 62)
    assert scores["b2"] == pytest.approx(1.0 / 62)
    assert scores["a3"] == pytest.approx(1.0 / 63)
    assert scores["b3"] == pytest.approx(1.0 / 63)


def test_rrf_overlap_boosts_shared_item():
    fused = retrieval.reciprocal_rank_fusion([["x", "y"], ["z", "x"]], k=60)
    scores = dict(fused)
    assert fused[0][0] == "x"
    assert scores["x"] == pytest.approx((1.0 / 61) + (1.0 / 62))


def test_search_wooden_crate_returns_wood_cards_and_caches_embeddings(tmp_path, monkeypatch):
    _reset_retrieval_cache()
    cache_file = tmp_path / "embeddings.json"
    monkeypatch.setattr(retrieval, "EMBEDDINGS_PATH", cache_file)
    monkeypatch.setattr(settings, "MOCK_LLM", True)

    embed_calls = {"n": 0}
    orig_embed = retrieval.llm.embed

    def counting_embed(texts, agent="retrieval"):
        embed_calls["n"] += 1
        return orig_embed(texts, agent=agent)

    monkeypatch.setattr(retrieval.llm, "embed", counting_embed)

    report = ConditionReport(
        object="wooden crate",
        category="wood",
        materials=["pine wood", "steel nails"],
        defects=[Defect(type="loose_joint", severity=0.6, location="corner")],
    )
    profile = UserProfile(preferences=["desk organizer"])

    results = retrieval.search(report, profile, k=5)
    assert len(results) == 5
    assert cache_file.exists()
    # First call builds 50 card embeddings (2 batches of 25) + 1 query embed = 3 calls
    assert embed_calls["n"] == 3
    top_titles = " ".join(r["title"].lower() + " " + r["source_object"].lower() for r in results[:3])
    assert "wooden" in top_titles or "crate" in top_titles

    # Reset in-memory cache only: should load embeddings.json from disk without re-embedding KB
    _reset_retrieval_cache()
    retrieval.search(report, profile, k=5)
    # Only 1 query embed call; 0 KB embed calls
    assert embed_calls["n"] == 4

    # Corrupt/alter count in embeddings.json -> simulates KB size change -> triggers re-embed
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    data["vectors"] = data["vectors"][:-1]
    cache_file.write_text(json.dumps(data), encoding="utf-8")
    _reset_retrieval_cache()
    retrieval.search(report, profile, k=5)
    assert embed_calls["n"] == 7


def test_debug_retrieve_endpoint(tmp_path, monkeypatch):
    _reset_retrieval_cache()
    monkeypatch.setattr(retrieval, "EMBEDDINGS_PATH", tmp_path / "embeddings.json")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()

    with pytest.raises(HTTPException) as missing_exc:
        api.debug_retrieve(api.DebugRetrieveRequest(item_id="missing-id"))
    assert missing_exc.value.status_code == 404

    report = ConditionReport(object="wooden crate", category="wood", materials=["pine wood"])
    db.insert_item("item-1", "sess-1", "uploads/x.jpg", report.model_dump_json())

    out = api.debug_retrieve(api.DebugRetrieveRequest(item_id="item-1", k=4))
    assert out["item_id"] == "item-1"
    assert len(out["results"]) == 4
    assert all("title" in r and "rrf_score" in r for r in out["results"])
