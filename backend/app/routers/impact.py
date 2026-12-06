"""Circular impact summary router: GET /api/impact."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app import db
from app.auth import get_optional_user

router = APIRouter(prefix="/api", tags=["impact"])


class ImpactSummary(BaseModel):
    """Cumulative circular impact counts, CO2e saved, and resale INR value."""

    plans_made: int = 0
    donated: int = 0
    sold: int = 0
    recycled: int = 0
    co2e_saved_kg_total: float = 0.0
    inr_value_total: float = 0.0


@router.get("/impact", response_model=ImpactSummary)
def get_impact(
    session_id: str | None = Query(default=None),
    current_user: dict | None = Depends(get_optional_user),
) -> ImpactSummary:
    """Return impact totals for a logged-in user (user_id) or anonymous session (session_id)."""
    user_id = current_user["id"] if isinstance(current_user, dict) else None
    summary = db.get_impact_summary(user_id=user_id, session_id=session_id)
    return ImpactSummary(**summary)
