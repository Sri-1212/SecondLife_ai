"""Partner discovery router: GET /api/partners/nearby."""

import logging
import math
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app import db
from app.auth import require_role

logger = logging.getLogger("secondlife.partners")
router = APIRouter(prefix="/api/partners", tags=["partners"])

PATH_TO_ORG_TYPE: dict[str, str] = {
    "donate": "ngo",
    "recycle": "recycler",
    "sell": "buyer",
}


class NearbyPartnerOut(BaseModel):
    """Public nearby verified partner payload returned to citizens."""

    org_name: str
    org_type: Literal["ngo", "recycler", "buyer"]
    distance_km: float
    lat: float
    lng: float
    address_text: str | None = None
    opening_hours: str | None = None
    public_phone: str | None = None
    source_url: str | None = None
    verified_on: str | None = None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Return great-circle distance in kilometres between two (lat, lng) coordinates."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return earth_radius_km * c


def _partner_accepts_category(raw_categories: str | list | None, category: str) -> bool:
    """Return True if no category filter is given, partner list is empty, or it includes category."""
    if not category:
        return True
    accepted = db.parse_categories_or_none(raw_categories)
    if not accepted:
        return True
    return category in accepted


@router.get("/nearby", response_model=list[NearbyPartnerOut])
def nearby_partners(
    lat: float = Query(..., description="Citizen latitude (-90..90)"),
    lng: float = Query(..., description="Citizen longitude (-180..180)"),
    path: str = Query(..., min_length=1, max_length=20, description="Circular path: donate, sell, or recycle"),
    category: str = Query(default="", max_length=64, description="Optional item category filter"),
    limit: int = Query(default=5, ge=1, le=50, description="Maximum number of partners to return"),
    _citizen: dict = Depends(require_role("citizen")),
) -> list[NearbyPartnerOut]:
    """Return nearest verified partners matching path and category using rounded citizen coordinates."""
    if not math.isfinite(lat) or lat < -90.0 or lat > 90.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="lat must be between -90 and 90.",
        )
    if not math.isfinite(lng) or lng < -180.0 or lng > 180.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="lng must be between -180 and 180.",
        )

    normalized_path = path.strip().lower()
    org_type = PATH_TO_ORG_TYPE.get(normalized_path)
    if org_type is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="path must be one of: donate, sell, recycle.",
        )

    # Round citizen coordinates to 2 decimals (~1 km) before any computation or logging.
    rounded_lat = round(float(lat), 2)
    rounded_lng = round(float(lng), 2)
    normalized_category = category.strip().lower()
    logger.info(
        "Nearby partners lookup lat=%.2f lng=%.2f path=%s category=%s limit=%d",
        rounded_lat,
        rounded_lng,
        normalized_path,
        normalized_category or "*",
        limit,
    )

    candidates = db.get_verified_partners_by_org_type(org_type)
    scored: list[tuple[float, dict]] = []
    for partner in candidates:
        if not _partner_accepts_category(partner.get("accepts_categories"), normalized_category):
            continue
        p_lat = partner.get("lat")
        p_lng = partner.get("lng")
        if p_lat is None or p_lng is None:
            continue
        dist_km = haversine_km(rounded_lat, rounded_lng, float(p_lat), float(p_lng))
        scored.append((dist_km, partner))

    scored.sort(key=lambda item: (item[0], str(item[1].get("org_name") or "").lower()))

    results: list[NearbyPartnerOut] = []
    for dist_km, partner in scored[:limit]:
        results.append(
            NearbyPartnerOut(
                org_name=str(partner.get("org_name") or ""),
                org_type=partner["org_type"],
                distance_km=round(dist_km, 1),
                lat=float(partner["lat"]),
                lng=float(partner["lng"]),
                address_text=partner.get("address_text"),
                opening_hours=partner.get("opening_hours"),
                public_phone=partner.get("public_phone"),
                source_url=partner.get("source_url"),
                verified_on=partner.get("verified_on"),
            )
        )
    return results
