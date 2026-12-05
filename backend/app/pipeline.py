"""End-to-end orchestration pipeline for SecondLife AI agents and tools."""

from app import db, pfar
from app.agents import hazard, ideation, refine, retrieval
from app.schemas import ConditionReport, Idea, UserProfile


def run_ideas(item_id: str, profile: UserProfile) -> dict:
    """Load item, run hazard gate, retrieve KB cards, generate ideas, and rank via PFAR."""
    row = db.get_item(item_id)
    if row is None:
        raise KeyError(f"Item '{item_id}' not found.")

    report = ConditionReport.model_validate_json(row["condition_json"])
    hazard_result = hazard.check_condition(report)

    if hazard_result.level == "block":
        return {
            "safe_mode": True,
            "guidance": hazard_result.guidance,
            "messages": hazard_result.messages,
            "ranked": [],
            "rejected": [],
            "pool_size": 0,
            "message": None,
        }

    cards = retrieval.search(report, profile, k=8)
    pool = ideation.generate_candidates(report, cards, profile)
    session_id = row.get("session_id") or ""
    session_weights = db.get_user_weights(session_id) if session_id else None
    pfar_out = pfar.rank(pool, profile, report, weights=session_weights, k=3)
    scores = [pfar_out["scores_by_id"].get(idea.id, 0.0) for idea in pool]
    features_list = [pfar_out.get("features_by_id", {}).get(idea.id, {}) for idea in pool]
    db.save_ideas(item_id, pool, scores=scores, features_list=features_list)

    return {
        "safe_mode": False,
        "guidance": hazard_result.guidance if hazard_result.level == "warn" else [],
        "ranked": pfar_out["ranked"],
        "rejected": pfar_out["rejected"],
        "pool_size": len(pool),
        "message": pfar_out["message"],
    }


def run_refine(
    item_id: str,
    message: str,
    profile: UserProfile,
    session_id: str = "",
) -> dict:
    """Parse refinement message, apply profile delta, and re-rank cached ideas via PFAR."""
    row = db.get_item(item_id)
    if row is None:
        raise KeyError(f"Item '{item_id}' not found.")

    report = ConditionReport.model_validate_json(row["condition_json"])
    idea_rows = db.get_ideas(item_id)
    pool = [Idea.model_validate_json(r["idea_json"]) for r in idea_rows]

    delta = refine.parse_refinement(message, profile)
    new_profile = refine.apply_delta(profile, delta)
    pool_for_rank = refine.apply_safety_context(pool, delta.safety_context)

    resolved_session = session_id.strip() or (row.get("session_id") or "")
    session_weights = db.get_user_weights(resolved_session) if resolved_session else None
    pfar_out = pfar.rank(pool_for_rank, new_profile, report, weights=session_weights, k=3)

    return {
        "profile": new_profile,
        "reply": delta.reply or "Updated your preferences and re-ranked your ideas.",
        "ranked": pfar_out["ranked"],
        "rejected": pfar_out["rejected"],
        "message": pfar_out["message"],
    }
