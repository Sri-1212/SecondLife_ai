"""End-to-end orchestration pipeline for SecondLife AI agents and tools."""

from app import db
from app.agents import hazard, ideation, retrieval
from app.schemas import ConditionReport, RankedIdea, UserProfile


def run_ideas(item_id: str, profile: UserProfile) -> dict:
    """Load item, run hazard gate, retrieve KB cards, generate ideas, and store pool."""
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
            "pool_size": 0,
        }

    cards = retrieval.search(report, profile, k=8)
    pool = ideation.generate_candidates(report, cards, profile)
    db.save_ideas(item_id, pool)

    # Ranking (PFAR) will be added in the next prompt; return the first 3 with score 0.
    ranked = [
        RankedIdea(idea=idea, score=0.0, feature_scores={}, why=[])
        for idea in pool[:3]
    ]
    return {
        "safe_mode": False,
        "guidance": hazard_result.guidance if hazard_result.level == "warn" else [],
        "ranked": ranked,
        "pool_size": len(pool),
    }
