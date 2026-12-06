"""Public Marketplace feed and item endpoints (Phase 3)."""

from datetime import datetime, timezone
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from rank_bm25 import BM25Okapi

from app import db, paths
from app.agents import hazard
from app.auth import get_current_user, get_optional_user, require_role
from app.routers.listings import (
    CreateOfferRequest,
    PartnerOfferOut,
    _strip_text,
    _to_partner_offer,
)
from app.schemas import ConditionReport, HazardResult

router = APIRouter(prefix="/api", tags=["market"])


class MarketItemOut(BaseModel):
    """Privacy-safe public marketplace listing item."""

    id: str
    title: str
    description: str
    category: str
    condition_label: Literal["good", "fair", "poor"]
    city: str
    price_expected_inr: float | None = None
    fair_price_label: Literal["good_deal", "fair", "high"] | None = None
    fair_band: list[int]
    seller_first_name: str
    created_at: str | None = None
    image_url: str


class MarketListResponse(BaseModel):
    """Paginated response for GET /api/market."""

    items: list[MarketItemOut]
    total: int


class MarketNewCountResponse(BaseModel):
    """Response for GET /api/market/new_count."""

    count: int


class ReportListingRequest(BaseModel):
    """Request body for POST /api/market/{id}/report."""

    reason: str = Field(min_length=1, max_length=300)

    _trim_reason = field_validator("reason", mode="before")(_strip_text)


class ReportListingResponse(BaseModel):
    """Response for POST /api/market/{id}/report."""

    status: Literal["reported"] = "reported"
    hidden: bool = False


def _tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer for BM25 search."""
    return re.findall(r"[a-z0-9]+", text.lower())


def _parse_report(condition_json: str | None) -> ConditionReport | None:
    """Parse stored ConditionReport JSON, returning None if missing or malformed."""
    if not condition_json:
        return None
    try:
        return ConditionReport.model_validate_json(condition_json)
    except Exception:
        return None


def _is_hazard_blocked(row: dict, report: ConditionReport | None) -> bool:
    """Return True if the listing's item is flagged with hazard level 'block'."""
    raw = (row.get("hazard_json") or "").strip()
    if raw and raw != "{}":
        try:
            hz = HazardResult.model_validate_json(raw)
            return hz.level == "block"
        except Exception:
            pass
    if report is not None:
        return hazard.check_condition(report).level == "block"
    return False


def _seller_first_name(email: str | None) -> str:
    """Derive a safe first-name label without exposing email or surname."""
    if not email or "@" not in email:
        return "Citizen"
    local = email.split("@", 1)[0].strip()
    token = re.split(r"[._\-+\s]+", local)[0] if local else ""
    token = re.sub(r"\d+$", "", token).strip()
    if not token:
        return "Citizen"
    return token.capitalize()


def _fair_price_info(
    price_expected_inr: float | None,
    report: ConditionReport | None,
) -> tuple[Literal["good_deal", "fair", "high"] | None, list[int]]:
    """Compute fair_price_label and [lo, hi] band from paths.sell_price_band."""
    if report is None:
        fallback_report = ConditionReport(object="item", category="other", damage_score=0.4)
        lo, hi = paths.sell_price_band(fallback_report)
    else:
        lo, hi = paths.sell_price_band(report)

    if price_expected_inr is None:
        return None, [lo, hi]

    price = float(price_expected_inr)
    if price <= lo:
        label: Literal["good_deal", "fair", "high"] = "good_deal"
    elif price <= hi:
        label = "fair"
    else:
        label = "high"
    return label, [lo, hi]


def _to_market_item(row: dict) -> MarketItemOut | None:
    """Convert a DB listing row into MarketItemOut, or None if hazard-blocked."""
    report = _parse_report(row.get("condition_json"))
    if _is_hazard_blocked(row, report):
        return None

    if report is not None:
        category = paths.resolve_category(report)
        cond_label = paths.condition_label(report.damage_score)
    else:
        category = "other"
        cond_label = "fair"

    fair_label, fair_band = _fair_price_info(row.get("price_expected_inr"), report)
    return MarketItemOut(
        id=row["id"],
        title=row["title"],
        description=row.get("description") or "",
        category=category,
        condition_label=cond_label,
        city=row["city"],
        price_expected_inr=row.get("price_expected_inr"),
        fair_price_label=fair_label,
        fair_band=fair_band,
        seller_first_name=_seller_first_name(row.get("seller_email")),
        created_at=row.get("created_at"),
        image_url=f"/api/listings/{row['id']}/image",
    )


def _parse_iso_utc(raw: str) -> datetime:
    """Parse an ISO-8601 or SQLite UTC timestamp into a timezone-aware UTC datetime."""
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.get("/market", response_model=MarketListResponse)
def list_market_items(
    query: str = Query(default=""),
    category: str = Query(default=""),
    city: str = Query(default=""),
    max_price: float | None = Query(default=None, ge=0.0),
    condition: str = Query(default=""),
    sort: Literal["new", "price_asc", "price_desc"] = Query(default="new"),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: dict | None = Depends(get_optional_user),
) -> MarketListResponse:
    """Public marketplace feed of open sell listings (excluding own and hazard-blocked items)."""
    exclude_user_id = current_user["id"] if current_user else None
    rows = db.get_open_market_listings(exclude_user_id=exclude_user_id)

    items: list[MarketItemOut] = []
    cat_filter = category.strip().lower()
    city_filter = city.strip().lower()
    cond_filter = condition.strip().lower()

    for row in rows:
        item = _to_market_item(row)
        if item is None:
            continue
        if cat_filter and item.category.lower() != cat_filter:
            continue
        if city_filter and item.city.strip().lower() != city_filter:
            continue
        if cond_filter and item.condition_label.lower() != cond_filter:
            continue
        if max_price is not None:
            if item.price_expected_inr is None or float(item.price_expected_inr) > max_price:
                continue
        items.append(item)

    # BM25 keyword search over title + description + category
    query_tokens = _tokenize(query)
    if query_tokens and items:
        corpus = [
            _tokenize(f"{item.title} {item.description} {item.category}")
            for item in items
        ]
        bm25 = BM25Okapi(corpus)
        scores = bm25.get_scores(query_tokens)

        matched: list[tuple[float, int, MarketItemOut]] = []
        for idx, (item, doc_tokens, score) in enumerate(zip(items, corpus, scores)):
            doc_set = set(doc_tokens)
            overlap = sum(1 for tok in query_tokens if tok in doc_set)
            if overlap > 0:
                matched.append((float(score), overlap, item))

        if sort == "new":
            matched.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
        items = [entry[2] for entry in matched]
    elif query_tokens:
        items = []

    if sort == "price_asc":
        items.sort(key=lambda item: (item.price_expected_inr is None, item.price_expected_inr or 0.0))
    elif sort == "price_desc":
        items.sort(key=lambda item: (item.price_expected_inr is None, -(item.price_expected_inr or 0.0)))

    total = len(items)
    page = items[offset : offset + limit]
    return MarketListResponse(items=page, total=total)


@router.get("/market/new_count", response_model=MarketNewCountResponse)
def market_new_count(
    since: str = Query(..., min_length=1),
    current_user: dict | None = Depends(get_optional_user),
) -> MarketNewCountResponse:
    """Count open sell listings created after the given ISO timestamp."""
    try:
        since_dt = _parse_iso_utc(since)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid ISO timestamp for 'since'.") from exc

    exclude_user_id = current_user["id"] if current_user else None
    rows = db.get_open_market_listings(exclude_user_id=exclude_user_id)

    count = 0
    for row in rows:
        item = _to_market_item(row)
        if item is None or not item.created_at:
            continue
        try:
            created_dt = _parse_iso_utc(item.created_at)
        except ValueError:
            continue
        if created_dt > since_dt:
            count += 1

    return MarketNewCountResponse(count=count)


@router.get("/market/{listing_id}", response_model=MarketItemOut)
def get_market_item(listing_id: str) -> MarketItemOut:
    """Fetch a single public open sell listing by ID (never hazard-blocked or hidden)."""
    row = db.get_open_market_listing(listing_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Listing not found.")

    item = _to_market_item(row)
    if item is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    return item


@router.post(
    "/market/{listing_id}/buy-request",
    response_model=PartnerOfferOut,
    status_code=status.HTTP_201_CREATED,
)
def create_buy_request(
    listing_id: str,
    req: CreateOfferRequest,
    current_user: dict = Depends(require_role("citizen")),
) -> PartnerOfferOut:
    """Logged-in citizen sends a single buy request on another user's open sell listing."""
    listing = db.get_listing(listing_id)
    if listing is None or listing.get("path") != "sell" or int(listing.get("hidden") or 0) != 0:
        raise HTTPException(status_code=404, detail="Listing not found.")

    item_row = db.get_item(listing["item_id"])
    report = _parse_report(listing.get("condition_json"))
    if item_row is not None and _is_hazard_blocked(item_row, report):
        raise HTTPException(status_code=404, detail="Listing not found.")

    if listing["user_id"] == current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot send a buy request on your own listing.",
        )

    if listing["status"] != "open":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Buy requests can only be sent on open listings.",
        )

    if db.has_any_buy_request(listing_id, current_user["id"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already sent a buy request for this listing.",
        )

    created = db.create_buy_request(
        listing_id=listing_id,
        buyer_user_id=current_user["id"],
        message=req.message,
        offer_price_inr=req.offer_price_inr,
        contact_note=req.contact_note,
    )
    return _to_partner_offer(created)


@router.post("/market/{listing_id}/report", response_model=ReportListingResponse)
def report_market_listing(
    listing_id: str,
    req: ReportListingRequest,
    current_user: dict = Depends(get_current_user),
) -> ReportListingResponse:
    """Report an open sell listing; 3 reports automatically hide it from the feed."""
    listing = db.get_listing(listing_id)
    if listing is None or listing.get("path") != "sell":
        raise HTTPException(status_code=404, detail="Listing not found.")

    if db.has_user_reported_listing(listing_id, current_user["id"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already reported this listing.",
        )

    total_reports = db.create_report(listing_id, current_user["id"], req.reason)
    return ReportListingResponse(status="reported", hidden=total_reports >= 3)
