"""PFAR: Personalised Feasibility & Affinity Ranker with MMR diversity selection."""

import math

from app import llm
from app.agents import hazard
from app.schemas import ConditionReport, Idea, RankedIdea, UserProfile
from app.tools import co2, pricing

# Default feature weights across (budget, tools, skill, preference, reuse ladder, eco, quality).
DEFAULT_WEIGHTS: dict[str, float] = {
    "f_b": 0.25,
    "f_t": 0.20,
    "f_s": 0.15,
    "f_p": 0.15,
    "f_r": 0.10,
    "f_e": 0.05,
    "f_q": 0.10,
}

MU: float = 0.7
LAMBDA: float = 1.0

LADDER_SCORES: dict[str, float] = {
    "repair": 1.0,
    "reuse": 0.9,
    "repurpose": 0.8,
    "upcycle": 0.7,
}


def _cosine(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def idea_cost(idea: Idea, profile: UserProfile) -> tuple[float, float]:
    """Compute deterministic INR (cost_lo, cost_hi) for an idea via pricing.bom_cost."""
    res = pricing.bom_cost(idea.materials, profile.owned_materials)
    return float(res["cost_lo"]), float(res["cost_hi"])


def hard_ok(
    idea: Idea,
    profile: UserProfile,
    cost_lo: float,
    hazard_ok: bool,
) -> tuple[bool, str]:
    """Check hard feasibility gates H(i) in {0, 1}; return (ok, rejection_reason)."""
    if not hazard_ok:
        return False, "Flagged as unsafe by hazard check"

    forbidden = {t.strip().lower() for t in profile.forbidden_tools if t and t.strip()}
    blocked_tools = [
        t
        for t in idea.tools_needed
        if t.strip().lower() in forbidden
        or any(len(f) >= 4 and f in t.strip().lower() for f in forbidden)
    ]
    if blocked_tools:
        return False, f"Requires forbidden tool: {', '.join(blocked_tools)}"

    effective_budget = profile.budget_inr if profile.budget_inr > 0 else 50.0
    if cost_lo > 3.0 * effective_budget:
        return (
            False,
            f"Minimum cost Rs.{cost_lo:g} exceeds 3x budget (Rs.{3.0 * effective_budget:g})",
        )

    if idea.skill_level - profile.skill >= 2:
        return (
            False,
            f"Skill gap too high (idea skill {idea.skill_level} vs user skill {profile.skill})",
        )

    if idea.est_hours > 3.0 * profile.time_hours:
        return (
            False,
            f"Estimated time {idea.est_hours:g}h exceeds 3x available time ({3.0 * profile.time_hours:g}h)",
        )

    return True, ""


def features(
    idea: Idea,
    profile: UserProfile,
    idea_vec: list[float],
    pref_vec: list[float] | None,
    co2_max: float,
    *,
    cost_hi: float | None = None,
    co2_kg: float | None = None,
    report: ConditionReport | None = None,
) -> dict[str, float]:
    """Compute the 7 normalized PFAR soft features f_b..f_q in [0, 1].

    f_e scales the object's CO2e saving (from tools/co2.py) by the R-ladder factor
    (repair retains 100%, reuse 90%, repurpose 80%, upcycle 70%) and normalizes by co2_max.
    """
    if cost_hi is None:
        _, cost_hi = idea_cost(idea, profile)

    # f_b: budget fit
    budget = profile.budget_inr
    if cost_hi <= budget:
        f_b = 1.0
    else:
        scale_b = budget if budget > 0 else 50.0
        f_b = math.exp(-(cost_hi - budget) / scale_b)

    # f_t: tool coverage
    needed_tools = {t.strip().lower() for t in idea.tools_needed if t and t.strip()}
    owned_tools = {t.strip().lower() for t in profile.tools if t and t.strip()}
    f_t = 1.0 if not needed_tools else len(needed_tools & owned_tools) / len(needed_tools)

    # f_s: skill match
    skill_gap = max(0, idea.skill_level - profile.skill)
    f_s = max(0.0, 1.0 - (skill_gap / 2.0))

    # f_p: preference affinity (0.5 neutral when user gave no preferences)
    has_prefs = any(p and p.strip() for p in profile.preferences)
    if not has_prefs or pref_vec is None:
        f_p = 0.5
    else:
        f_p = max(0.0, min(1.0, _cosine(pref_vec, idea_vec)))

    # f_r: reuse ladder priority
    f_r = LADDER_SCORES[idea.ladder_level]

    # f_e: environmental impact (CO2e saved scaled by ladder level, normalized by co2_max)
    if co2_kg is None and report is not None:
        base_co2, _ = co2.co2e_saved(report)
        co2_kg = base_co2 * f_r
    effective_co2 = co2_kg if co2_kg is not None else 0.0
    f_e = min(1.0, effective_co2 / co2_max) if co2_max > 0 and effective_co2 > 0 else 0.0

    # f_q: model-assessed quality
    f_q = min(1.0, max(0.0, float(idea.quality)))

    return {
        "f_b": round(f_b, 6),
        "f_t": round(f_t, 6),
        "f_s": round(f_s, 6),
        "f_p": round(f_p, 6),
        "f_r": round(f_r, 6),
        "f_e": round(f_e, 6),
        "f_q": round(f_q, 6),
    }


def score(feature_scores: dict[str, float], weights: dict[str, float] | None = None) -> float:
    """Compute weighted linear PFAR score sum(w_j * f_j)."""
    w = weights if weights is not None else DEFAULT_WEIGHTS
    total = 0.0
    for key, val in feature_scores.items():
        weight = w.get(key, w.get(key.removeprefix("f_"), 0.0))
        total += float(weight) * float(val)
    return round(total, 6)


def update_weights(
    weights: dict[str, float],
    features_of_rated_idea: dict[str, float],
    rating: float,
    mean_rating: float,
    eta: float = 0.1,
) -> dict[str, float]:
    """Update PFAR weights via exponentiated gradient, clamp to [0.02, 0.5], and normalize."""
    base = weights if weights else DEFAULT_WEIGHTS
    clamped: dict[str, float] = {}
    for key, w_val in base.items():
        alt_key = key.removeprefix("f_") if key.startswith("f_") else f"f_{key}"
        f_val = float(features_of_rated_idea.get(key, features_of_rated_idea.get(alt_key, 0.0)))
        updated = float(w_val) * math.exp(eta * (float(rating) - float(mean_rating)) * f_val)
        clamped[key] = max(0.02, min(0.5, updated))

    total = sum(clamped.values())
    if total <= 0.0:
        return dict(DEFAULT_WEIGHTS)
    return {key: val / total for key, val in clamped.items()}


def mmr(
    scores: list[float],
    vecs: list[list[float]],
    k: int = 3,
    mu: float = MU,
) -> list[int]:
    """Select up to k diverse indices greedily using Maximal Marginal Relevance."""
    n = len(scores)
    if n == 0 or k <= 0:
        return []

    target = min(k, n)
    selected: list[int] = []
    remaining = list(range(n))

    # First pick has no selected set yet, so highest S(i) wins.
    first_idx = max(remaining, key=lambda idx: scores[idx])
    selected.append(first_idx)
    remaining.remove(first_idx)

    while remaining and len(selected) < target:
        best_idx = max(
            remaining,
            key=lambda idx: (
                mu * scores[idx]
                - (1.0 - mu) * max(_cosine(vecs[idx], vecs[s]) for s in selected)
            ),
        )
        selected.append(best_idx)
        remaining.remove(best_idx)

    return selected


def _explain_feature(
    key: str,
    idea: Idea,
    profile: UserProfile,
    cost_lo: float,
    cost_hi: float,
    co2_kg: float,
    feat_val: float,
) -> str:
    """Turn a top-contributing PFAR feature into a plain user-facing sentence."""
    if key == "f_b":
        if cost_hi == 0:
            return "Costs Rs.0 using materials you already own"
        if cost_hi <= profile.budget_inr:
            return f"Costs Rs.{cost_lo:g}-{cost_hi:g}, within your Rs.{profile.budget_inr:g} budget"
        return f"Costs Rs.{cost_lo:g}-{cost_hi:g} (above your Rs.{profile.budget_inr:g} budget)"

    if key == "f_t":
        if not idea.tools_needed:
            return "Needs no special tools"
        owned = {t.strip().lower() for t in profile.tools if t and t.strip()}
        matched = sum(1 for t in idea.tools_needed if t.strip().lower() in owned)
        if matched == len(idea.tools_needed):
            return "You already own all the tools needed"
        return f"Uses {matched} of {len(idea.tools_needed)} tools you own"

    if key == "f_s":
        if idea.skill_level == 0:
            return "Good match for a beginner"
        if idea.skill_level <= profile.skill:
            return "Matches your skill level"
        return "Slightly challenging but doable at your skill level"

    if key == "f_p":
        prefs = [p.strip() for p in profile.preferences if p and p.strip()]
        if prefs:
            return f"Matches your preferences ({', '.join(prefs[:2])})"
        return "Balanced general-purpose fit"

    if key == "f_r":
        ladder_labels = {
            "repair": "Top circular-economy choice (repair)",
            "reuse": "High-value reuse option",
            "repurpose": "Practical repurpose project",
            "upcycle": "Creative upcycle transformation",
        }
        return ladder_labels[idea.ladder_level]

    if key == "f_e":
        return f"Saves ~{co2_kg:.2f} kg CO2e by keeping materials in use"

    return f"High feasibility and quality rating ({feat_val:.2f})"


def rank(
    ideas: list[Idea],
    profile: UserProfile,
    report: ConditionReport,
    weights: dict[str, float] | None = None,
    k: int = 3,
) -> dict:
    """Filter infeasible ideas, score survivors across 7 PFAR features, and pick k via MMR."""
    if not ideas:
        return {
            "ranked": [],
            "rejected": [],
            "scores_by_id": {},
            "message": "No candidate ideas were available to rank.",
        }

    w = weights if weights is not None else DEFAULT_WEIGHTS
    clean_prefs = [p.strip() for p in profile.preferences if p and p.strip()]
    idea_texts = [f"{idea.title}. {idea.summary}" for idea in ideas]
    batch_texts = idea_texts + ([", ".join(clean_prefs)] if clean_prefs else [])
    all_vecs = llm.embed(batch_texts, agent="pfar")

    idea_vecs = all_vecs[: len(ideas)]
    pref_vec = all_vecs[-1] if clean_prefs else None

    base_co2_kg, _ = co2.co2e_saved(report)
    co2_per_idea = [base_co2_kg * LADDER_SCORES[idea.ladder_level] for idea in ideas]
    co2_max = max(co2_per_idea) if co2_per_idea else 0.0

    survivors: list[dict] = []
    rejected: list[dict] = []
    scores_by_id: dict[str, float] = {}
    features_by_id: dict[str, dict[str, float]] = {}

    for idx, idea in enumerate(ideas):
        cost_lo, cost_hi = idea_cost(idea, profile)
        is_safe, _ = hazard.check_idea(idea)
        ok, reason = hard_ok(idea, profile, cost_lo, is_safe)
        if not ok:
            rejected.append({"id": idea.id, "title": idea.title, "reason": reason})
            scores_by_id[idea.id] = 0.0
            continue

        feats = features(
            idea=idea,
            profile=profile,
            idea_vec=idea_vecs[idx],
            pref_vec=pref_vec,
            co2_max=co2_max,
            cost_hi=cost_hi,
            co2_kg=co2_per_idea[idx],
            report=report,
        )
        total_score = score(feats, w)
        scores_by_id[idea.id] = total_score
        features_by_id[idea.id] = feats

        # Pick top 3 features by weighted contribution w_j * f_j for plain-English explanations.
        top_keys = sorted(
            feats.keys(),
            key=lambda key: -w.get(key, w.get(key.removeprefix("f_"), 0.0)) * feats[key],
        )[:3]
        why = [
            _explain_feature(key, idea, profile, cost_lo, cost_hi, co2_per_idea[idx], feats[key])
            for key in top_keys
        ]
        survivors.append(
            {
                "ranked_idea": RankedIdea(
                    idea=idea,
                    score=total_score,
                    feature_scores=feats,
                    why=why,
                ),
                "score": total_score,
                "vec": idea_vecs[idx],
            }
        )

    selected_indices = mmr(
        scores=[s["score"] for s in survivors],
        vecs=[s["vec"] for s in survivors],
        k=k,
        mu=MU,
    )
    ranked_top = [survivors[i]["ranked_idea"] for i in selected_indices]

    message = None
    if len(ranked_top) < k:
        message = (
            f"Only {len(ranked_top)} feasible idea(s) matched your constraints "
            f"(requested {k})."
        )

    return {
        "ranked": ranked_top,
        "rejected": rejected,
        "scores_by_id": scores_by_id,
        "features_by_id": features_by_id,
        "message": message,
    }
