"""Hybrid retrieval agent: BM25 + Gemini dense embeddings + Reciprocal Rank Fusion."""

import json
from pathlib import Path
import re

import numpy as np
from rank_bm25 import BM25Okapi

from app import llm
from app.schemas import ConditionReport, UserProfile

KB_PATH = Path(__file__).resolve().parents[2] / "data" / "kb" / "projects.json"
EMBEDDINGS_PATH = Path(__file__).resolve().parents[2] / "data" / "kb" / "embeddings.json"
EMBED_BATCH_SIZE = 25

# Module-level caches so the KB and indexes are loaded once per process.
_KB_CACHE: list[dict] | None = None
_BM25_CACHE: BM25Okapi | None = None
_MATRIX_CACHE: np.ndarray | None = None


def _tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer for BM25."""
    return re.findall(r"[a-z0-9]+", text.lower())


def _card_text(card: dict) -> str:
    """Build searchable text for a KB card: title + summary + source_object + materials_in + tags."""
    parts = [
        card.get("title", ""),
        card.get("summary", ""),
        card.get("source_object", ""),
        *card.get("materials_in", []),
        *card.get("tags", []),
    ]
    return " ".join(str(p).strip() for p in parts if p)


def _normalize_matrix(matrix: np.ndarray) -> np.ndarray:
    """L2-normalize each row vector for fast cosine similarity via dot product."""
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return matrix / norms


def _build_dense_matrix(cards: list[dict], force_rebuild: bool = False) -> np.ndarray:
    """Load cached card embeddings from disk or re-embed in batches if missing/stale."""
    if not force_rebuild and EMBEDDINGS_PATH.exists():
        try:
            cached = json.loads(EMBEDDINGS_PATH.read_text(encoding="utf-8"))
            vectors = cached.get("vectors", []) if isinstance(cached, dict) else cached
            if isinstance(vectors, list) and len(vectors) == len(cards) and len(vectors) > 0:
                return _normalize_matrix(np.array(vectors, dtype=np.float32))
        except (json.JSONDecodeError, ValueError, TypeError):
            pass

    texts = [_card_text(card) for card in cards]
    all_vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start : start + EMBED_BATCH_SIZE]
        all_vectors.extend(llm.embed(batch, agent="retrieval"))

    EMBEDDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "count": len(cards),
        "ids": [c["id"] for c in cards],
        "vectors": all_vectors,
    }
    EMBEDDINGS_PATH.write_text(json.dumps(payload), encoding="utf-8")
    return _normalize_matrix(np.array(all_vectors, dtype=np.float32))


def load_kb() -> list[dict]:
    """Load projects.json once and initialize BM25 + dense matrix caches."""
    global _KB_CACHE, _BM25_CACHE, _MATRIX_CACHE

    if _KB_CACHE is None:
        _KB_CACHE = json.loads(KB_PATH.read_text(encoding="utf-8"))
        corpus = [_tokenize(_card_text(card)) for card in _KB_CACHE]
        _BM25_CACHE = BM25Okapi(corpus)
        _MATRIX_CACHE = _build_dense_matrix(_KB_CACHE)

    return _KB_CACHE


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Merge ranked ID lists using RRF: score = sum(1 / (k + rank)) with 1-based rank."""
    scores: dict[str, float] = {}
    first_seen: dict[str, int] = {}
    order_counter = 0

    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            if doc_id not in first_seen:
                first_seen[doc_id] = order_counter
                order_counter += 1
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)

    return sorted(scores.items(), key=lambda item: (-item[1], first_seen[item[0]]))


def search(
    report: ConditionReport,
    profile: UserProfile | None = None,
    k: int = 8,
) -> list[dict]:
    """Run hybrid BM25 + dense retrieval and merge with Reciprocal Rank Fusion (k=60)."""
    global _MATRIX_CACHE

    cards = load_kb()
    if not cards or k <= 0:
        return []

    assert _BM25_CACHE is not None
    assert _MATRIX_CACHE is not None

    # Build query text: object + materials + defect types + profile preferences.
    query_parts = [
        report.object,
        *report.materials,
        *(d.type for d in report.defects),
        *(profile.preferences if profile else []),
    ]
    query_text = " ".join(p.strip() for p in query_parts if p and p.strip())

    # 1. BM25 ranking
    bm25_scores = _BM25_CACHE.get_scores(_tokenize(query_text))
    bm25_order = sorted(range(len(cards)), key=lambda idx: -float(bm25_scores[idx]))
    bm25_ids = [cards[idx]["id"] for idx in bm25_order]

    # 2. Dense cosine similarity ranking
    q_vecs = llm.embed([query_text], agent="retrieval")
    q_vec = np.array(q_vecs[0], dtype=np.float32)
    q_norm = np.linalg.norm(q_vec) or 1.0
    q_unit = q_vec / q_norm

    # Rebuild dense cache automatically if embedding dimension changed (e.g. mock <-> live switch).
    if _MATRIX_CACHE.shape[1] != q_unit.shape[0]:
        _MATRIX_CACHE = _build_dense_matrix(cards, force_rebuild=True)

    dense_scores = _MATRIX_CACHE @ q_unit
    dense_order = sorted(range(len(cards)), key=lambda idx: -float(dense_scores[idx]))
    dense_ids = [cards[idx]["id"] for idx in dense_order]

    # 3. Reciprocal Rank Fusion merge
    fused = reciprocal_rank_fusion([bm25_ids, dense_ids], k=60)
    card_by_id = {c["id"]: c for c in cards}

    results: list[dict] = []
    for card_id, rrf_score in fused[:k]:
        card_copy = dict(card_by_id[card_id])
        card_copy["rrf_score"] = round(rrf_score, 6)
        results.append(card_copy)
    return results
