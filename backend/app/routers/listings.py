"""Listings and partner offers router for Phase 2 (donate, sell, recycle)."""

from pathlib import Path
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from app import db, paths
from app.agents import hazard
from app.auth import get_current_user, get_optional_user, require_role, require_verified_partner
from app.routers import api as api_router
from app.schemas import ConditionReport, HazardResult

router = APIRouter(prefix="/api", tags=["listings"])

ORG_TYPE_TO_PATH: dict[str, str] = {
    "ngo": "donate",
    "recycler": "recycle",
    "buyer": "sell",
}


def _first_name_from_email(email: str | None) -> str:
    """Derive a safe first-name label without exposing email or surname."""
    if not email or "@" not in email:
        return "Citizen"
    local = email.split("@", 1)[0].strip()
    token = re.split(r"[._\-+\s]+", local)[0] if local else ""
    token = re.sub(r"\d+$", "", token).strip()
    return token.capitalize() if token else "Citizen"


def _strip_text(value: object) -> object:
    """Trim whitespace before length validation."""
    return value.strip() if isinstance(value, str) else value


class CreateListingRequest(BaseModel):
    """Request body for POST /api/listings."""

    item_id: str
    path: Literal["donate", "sell", "recycle"]
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    city: str = Field(min_length=1, max_length=100)
    price_expected_inr: float | None = Field(default=None, ge=0.0)

    _trim_title = field_validator("title", mode="before")(_strip_text)
    _trim_desc = field_validator("description", mode="before")(_strip_text)
    _trim_city = field_validator("city", mode="before")(_strip_text)


class CreateOfferRequest(BaseModel):
    """Request body for POST /api/listings/{listing_id}/offers."""

    message: str = Field(min_length=1, max_length=500)
    offer_price_inr: float | None = Field(default=None, ge=0.0)
    contact_note: str = Field(default="", max_length=200)

    _trim_msg = field_validator("message", mode="before")(_strip_text)
    _trim_contact = field_validator("contact_note", mode="before")(_strip_text)


class PartnerListingOut(BaseModel):
    """Privacy-stripped listing view returned to verified partners (no user_id/email/name)."""

    id: str
    item_id: str
    path: Literal["donate", "sell", "recycle"]
    title: str
    description: str
    category: str
    condition: str
    city: str
    price_expected_inr: float | None = None
    co2e_saved_kg: float = 0.0
    status: Literal["open", "claimed", "completed", "cancelled"]
    created_at: str | None = None


class OwnerListingOut(BaseModel):
    """Citizen owner's view of their own listing."""

    id: str
    user_id: str
    item_id: str
    path: Literal["donate", "sell", "recycle"]
    title: str
    description: str
    category: str
    condition: str
    city: str
    price_expected_inr: float | None = None
    co2e_saved_kg: float = 0.0
    status: Literal["open", "claimed", "completed", "cancelled"]
    offers_count: int = 0
    created_at: str | None = None


class OwnerOfferOut(BaseModel):
    """Offer view for the listing owner; contact_note stays null until accepted."""

    id: str
    listing_id: str
    partner_id: str | None = None
    buyer_first_name: str | None = None
    partner_org_name: str | None = None
    partner_org_type: str | None = None
    partner_city: str | None = None
    message: str
    offer_price_inr: float | None = None
    contact_note: str | None = None
    status: Literal["pending", "accepted", "rejected"]
    created_at: str | None = None


class PartnerOfferOut(BaseModel):
    """Offer view for the partner who submitted it."""

    id: str
    listing_id: str
    listing_title: str | None = None
    listing_path: str | None = None
    listing_city: str | None = None
    listing_status: str | None = None
    message: str
    offer_price_inr: float | None = None
    contact_note: str = ""
    status: Literal["pending", "accepted", "rejected"]
    created_at: str | None = None


def _item_category_and_condition(condition_json: str | None) -> tuple[str, str]:
    """Extract canonical category and condition label from stored condition_json."""
    if not condition_json:
        return "other", "fair"
    try:
        report = ConditionReport.model_validate_json(condition_json)
        return paths.resolve_category(report), paths.condition_label(report.damage_score)
    except Exception:
        return "other", "fair"


def _parse_hazard(item_row: dict, report: ConditionReport) -> HazardResult:
    """Parse stored HazardResult or recompute it from ConditionReport."""
    raw = (item_row.get("hazard_json") or "").strip()
    if raw and raw != "{}":
        try:
            return HazardResult.model_validate_json(raw)
        except Exception:
            pass
    return hazard.check_condition(report)


def _to_owner_listing(row: dict) -> OwnerListingOut:
    cat, cond = _item_category_and_condition(row.get("condition_json"))
    return OwnerListingOut(
        id=row["id"],
        user_id=row["user_id"],
        item_id=row["item_id"],
        path=row["path"],
        title=row["title"],
        description=row["description"],
        category=cat,
        condition=cond,
        city=row["city"],
        price_expected_inr=row.get("price_expected_inr"),
        co2e_saved_kg=float(row.get("co2e_saved_kg") or 0.0),
        status=row["status"],
        offers_count=int(row.get("offers_count") or 0),
        created_at=row.get("created_at"),
    )


def _to_partner_listing(row: dict) -> PartnerListingOut:
    cat, cond = _item_category_and_condition(row.get("condition_json"))
    return PartnerListingOut(
        id=row["id"],
        item_id=row["item_id"],
        path=row["path"],
        title=row["title"],
        description=row["description"],
        category=cat,
        condition=cond,
        city=row["city"],
        price_expected_inr=row.get("price_expected_inr"),
        co2e_saved_kg=float(row.get("co2e_saved_kg") or 0.0),
        status=row["status"],
        created_at=row.get("created_at"),
    )


def _to_owner_offer(row: dict) -> OwnerOfferOut:
    is_accepted = row["status"] == "accepted"
    return OwnerOfferOut(
        id=row["id"],
        listing_id=row["listing_id"],
        partner_id=row.get("partner_id"),
        buyer_first_name=(
            _first_name_from_email(row.get("buyer_email"))
            if row.get("buyer_user_id")
            else None
        ),
        partner_org_name=row.get("partner_org_name"),
        partner_org_type=row.get("partner_org_type"),
        partner_city=row.get("partner_city"),
        message=row["message"],
        offer_price_inr=row.get("offer_price_inr"),
        contact_note=row.get("contact_note") if is_accepted else None,
        status=row["status"],
        created_at=row.get("created_at"),
    )


def _to_partner_offer(row: dict) -> PartnerOfferOut:
    return PartnerOfferOut(
        id=row["id"],
        listing_id=row["listing_id"],
        listing_title=row.get("listing_title"),
        listing_path=row.get("listing_path"),
        listing_city=row.get("listing_city"),
        listing_status=row.get("listing_status"),
        message=row["message"],
        offer_price_inr=row.get("offer_price_inr"),
        contact_note=row.get("contact_note") or "",
        status=row["status"],
        created_at=row.get("created_at"),
    )


@router.post("/listings", response_model=OwnerListingOut, status_code=status.HTTP_201_CREATED)
def create_listing(
    req: CreateListingRequest,
    current_user: dict = Depends(require_role("citizen")),
) -> OwnerListingOut:
    """Create a donate, sell, or recycle listing for an item owned by the citizen."""
    item_row = db.get_item(req.item_id)
    if item_row is None:
        raise HTTPException(status_code=404, detail=f"Item '{req.item_id}' not found.")

    owner_id = item_row.get("user_id")
    if not owner_id:
        db.attach_item_user(req.item_id, current_user["id"])
    elif owner_id != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only create listings for your own items.",
        )

    report = ConditionReport.model_validate_json(item_row["condition_json"])
    hazard_res = _parse_hazard(item_row, report)
    if hazard_res.level == "block" and req.path in ("donate", "sell"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Items flagged with a critical hazard cannot be donated or sold; use recycle instead.",
        )

    co2_kg, _basis = paths.co2_for_path(report, req.path)
    created = db.create_listing(
        user_id=current_user["id"],
        item_id=req.item_id,
        path=req.path,
        title=req.title,
        description=req.description,
        city=req.city,
        price_expected_inr=req.price_expected_inr,
        co2e_saved_kg=co2_kg,
    )
    return _to_owner_listing(created)


@router.get("/listings/mine", response_model=list[OwnerListingOut])
def my_listings(
    current_user: dict = Depends(require_role("citizen")),
) -> list[OwnerListingOut]:
    """Return all listings created by the logged-in citizen."""
    rows = db.get_listings_by_user(current_user["id"])
    return [_to_owner_listing(row) for row in rows]


@router.get("/listings", response_model=list[PartnerListingOut])
def partner_listings(
    city: str | None = Query(default=None),
    current_user: dict = Depends(require_verified_partner),
) -> list[PartnerListingOut]:
    """Return open listings matching the verified partner's org_type and city (privacy-stripped)."""
    expected_path = ORG_TYPE_TO_PATH.get(current_user.get("org_type") or "")
    if not expected_path:
        raise HTTPException(status_code=403, detail="Partner organisation type is not configured.")

    target_city = city.strip() if city and city.strip() else (current_user.get("city") or "")
    if not target_city:
        return []

    rows = db.get_open_listings_for_partner(expected_path, target_city)
    return [_to_partner_listing(row) for row in rows]


@router.get("/listings/{listing_id}")
def get_listing_detail(
    listing_id: str,
    current_user: dict = Depends(get_current_user),
) -> OwnerListingOut | PartnerListingOut:
    """Fetch listing details (owner view for owning citizen, privacy-stripped for verified partner)."""
    row = db.get_listing(listing_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Listing not found.")

    if current_user["role"] == "citizen":
        if row["user_id"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="You do not own this listing.")
        return _to_owner_listing(row)

    # Partner view
    verified_partner = require_verified_partner(current_user)
    expected_path = ORG_TYPE_TO_PATH.get(verified_partner.get("org_type") or "")
    partner_has_offer = db.has_any_offer(listing_id, verified_partner["id"])
    if not partner_has_offer and (row["status"] != "open" or row["path"] != expected_path):
        raise HTTPException(status_code=403, detail="You cannot access this listing.")
    return _to_partner_listing(row)


@router.get("/listings/{listing_id}/image")
def get_listing_image(
    listing_id: str,
    current_user: dict | None = Depends(get_optional_user),
) -> FileResponse:
    """Serve the item's image only for open, visible, safe sell listings or the listing owner."""
    listing = db.get_listing(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Image not found.")

    is_owner = current_user is not None and listing["user_id"] == current_user["id"]
    item_row = db.get_item(listing["item_id"])
    if item_row is None:
        raise HTTPException(status_code=404, detail="Image not found.")

    if not is_owner:
        is_open_visible_sell = (
            listing.get("path") == "sell"
            and listing.get("status") == "open"
            and int(listing.get("hidden") or 0) == 0
        )
        if not is_open_visible_sell:
            raise HTTPException(status_code=404, detail="Image not found.")

        try:
            report = ConditionReport.model_validate_json(item_row["condition_json"])
            if _parse_hazard(item_row, report).level == "block":
                raise HTTPException(status_code=404, detail="Image not found.")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=404, detail="Image not found.") from exc

    raw_path = (item_row.get("image_path") or "").strip()
    if not raw_path:
        raise HTTPException(status_code=404, detail="Image not found.")

    uploads_root = Path(api_router.UPLOADS_DIR).resolve()
    file_path = (uploads_root / Path(raw_path).name).resolve()
    if not file_path.is_relative_to(uploads_root) or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Image not found.")

    return FileResponse(file_path)


@router.post(
    "/listings/{listing_id}/offers",
    response_model=PartnerOfferOut,
    status_code=status.HTTP_201_CREATED,
)
def create_offer(
    listing_id: str,
    req: CreateOfferRequest,
    current_user: dict = Depends(require_verified_partner),
) -> PartnerOfferOut:
    """Verified partner submits a single pending offer on a matching open listing."""
    listing = db.get_listing(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")

    expected_path = ORG_TYPE_TO_PATH.get(current_user.get("org_type") or "")
    if listing["path"] != expected_path:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your organisation type cannot send offers on this listing path.",
        )

    if listing["status"] != "open":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Offers can only be sent on open listings.",
        )

    if db.has_pending_offer(listing_id, current_user["id"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a pending offer on this listing.",
        )

    created = db.create_offer(
        listing_id=listing_id,
        partner_id=current_user["id"],
        message=req.message,
        offer_price_inr=req.offer_price_inr,
        contact_note=req.contact_note,
    )
    return _to_partner_offer(created)


@router.get("/listings/{listing_id}/offers", response_model=list[OwnerOfferOut])
def listing_offers(
    listing_id: str,
    current_user: dict = Depends(require_role("citizen")),
) -> list[OwnerOfferOut]:
    """Listing owner views offers (contact_note stays hidden until accepted)."""
    listing = db.get_listing(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    if listing["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Only the listing owner can view offers.")

    rows = db.get_offers_for_listing(listing_id)
    return [_to_owner_offer(row) for row in rows]


@router.post("/listings/{listing_id}/complete", response_model=OwnerListingOut)
def complete_listing(
    listing_id: str,
    current_user: dict = Depends(require_role("citizen")),
) -> OwnerListingOut:
    """Listing owner marks a claimed listing as completed."""
    listing = db.get_listing(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    if listing["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Only the listing owner can complete this listing.")
    if listing["status"] != "claimed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only claimed listings can be marked completed.",
        )

    updated = db.complete_listing(listing_id)
    assert updated is not None
    return _to_owner_listing(updated)


@router.get("/offers/mine", response_model=list[PartnerOfferOut])
def my_offers(
    current_user: dict = Depends(get_current_user),
) -> list[PartnerOfferOut]:
    """Verified partners and citizens view offers / buy requests they have submitted."""
    if current_user["role"] == "partner":
        verified_partner = require_verified_partner(current_user)
        rows = db.get_offers_by_partner(verified_partner["id"])
    else:
        rows = db.get_offers_by_buyer(current_user["id"])
    return [_to_partner_offer(row) for row in rows]


@router.post("/offers/{offer_id}/accept", response_model=OwnerOfferOut)
def accept_offer(
    offer_id: str,
    current_user: dict = Depends(require_role("citizen")),
) -> OwnerOfferOut:
    """Owner accepts one pending offer, auto-rejects others, and sets listing to claimed."""
    offer = db.get_offer(offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found.")

    listing = db.get_listing(offer["listing_id"])
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    if listing["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Only the listing owner can accept offers.")

    if offer["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending offers can be accepted.",
        )
    if listing["status"] != "open":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This listing is no longer open.",
        )

    updated = db.accept_offer(offer_id, listing["id"])
    assert updated is not None
    return _to_owner_offer(updated)


@router.post("/offers/{offer_id}/reject", response_model=OwnerOfferOut)
def reject_offer(
    offer_id: str,
    current_user: dict = Depends(require_role("citizen")),
) -> OwnerOfferOut:
    """Owner rejects a pending offer."""
    offer = db.get_offer(offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found.")

    listing = db.get_listing(offer["listing_id"])
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    if listing["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Only the listing owner can reject offers.")

    if offer["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending offers can be rejected.",
        )

    updated = db.reject_offer(offer_id)
    assert updated is not None
    return _to_owner_offer(updated)
