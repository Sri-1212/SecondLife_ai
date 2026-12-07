"""Seed demo citizen accounts and ~30 safe marketplace sell listings from eval/images + Pillow placeholders."""

import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets
import shutil
import string
import sys
import uuid

from PIL import Image, ImageDraw, ImageFont

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import auth, db, paths  # noqa: E402
from app.agents import hazard  # noqa: E402
from app.routers import api as api_router  # noqa: E402
from app.schemas import ConditionReport, Defect  # noqa: E402

DEFAULT_EVAL_IMAGES_DIR = REPO_ROOT / "eval" / "images"
DEFAULT_EVAL_LABELS_CSV = REPO_ROOT / "eval" / "labels.csv"
TARGET_LISTING_COUNT = 30
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

DEMO_CITIZENS = [
    {"name": "Demo Asha", "email": "demo_asha@example.com", "city": "Bengaluru"},
    {"name": "Demo Ravi", "email": "demo_ravi@example.com", "city": "Mysuru"},
    {"name": "Demo Meena", "email": "demo_meena@example.com", "city": "Hubballi"},
    {"name": "Demo Kiran", "email": "demo_kiran@example.com", "city": "Mangaluru"},
    {"name": "Demo Farah", "email": "demo_farah@example.com", "city": "Chennai"},
    {"name": "Demo Joseph", "email": "demo_joseph@example.com", "city": "Hyderabad"},
]

CITIES = ["Bengaluru", "Mysuru", "Hubballi", "Mangaluru", "Chennai", "Hyderabad"]

HAZARD_KEYWORDS = (
    "battery",
    "power bank",
    "power_bank",
    "phone",
    "smartphone",
    "laptop",
    "charger",
    "mains",
    "electronic",
    "cfl",
    "fluorescent",
    "tube",
    "paint",
    "chemical",
    "pesticide",
    "solvent",
    "acid",
    "asbestos",
    "aerosol",
    "gas",
)

# Realistic Indian household fallback items used if fewer than 30 safe photos exist in eval/images.
PLACEHOLDER_ITEMS = [
    {
        "slug": "study_table",
        "object": "study table",
        "category": "furniture",
        "materials": ["wood", "engineered wood"],
        "title": "Compact wooden study table with drawer",
        "description": "Clean rectangular study table suitable for a student desk or home office setup.",
        "shape": "table",
        "bg": (235, 224, 206),
        "fg": (118, 78, 44),
    },
    {
        "slug": "steel_almirah",
        "object": "steel almirah",
        "category": "furniture",
        "materials": ["steel"],
        "title": "Two-door steel almirah wardrobe",
        "description": "Sturdy powder-coated steel almirah with internal shelves and working latch.",
        "shape": "cabinet",
        "bg": (214, 225, 232),
        "fg": (65, 92, 112),
    },
    {
        "slug": "bicycle",
        "object": "bicycle",
        "category": "metal",
        "materials": ["steel", "rubber"],
        "title": "Single-speed commuter bicycle",
        "description": "Adult city bicycle with intact steel frame, mudguards, and rear carrier.",
        "shape": "bicycle",
        "bg": (220, 235, 224),
        "fg": (38, 108, 72),
    },
    {
        "slug": "pressure_cooker",
        "object": "pressure cooker",
        "category": "metal",
        "materials": ["aluminium", "steel"],
        "title": "5L aluminium pressure cooker",
        "description": "Gently used 5-litre kitchen pressure cooker with intact handle and lid.",
        "shape": "pot",
        "bg": (234, 230, 224),
        "fg": (94, 94, 102),
    },
    {
        "slug": "ceramic_dinner_set",
        "object": "ceramic dinner set",
        "category": "glassware",
        "materials": ["ceramic"],
        "title": "12-piece ceramic dinner set",
        "description": "Matching glazed ceramic plates and katori bowls with no edge chips.",
        "shape": "plates",
        "bg": (238, 226, 218),
        "fg": (146, 84, 62),
    },
    {
        "slug": "kids_books",
        "object": "kids books",
        "category": "paper",
        "materials": ["paper", "cardboard"],
        "title": "Bundle of 10 illustrated kids story books",
        "description": "Clean English and science picture books for ages 6-10, kept in dry storage.",
        "shape": "books",
        "bg": (244, 234, 204),
        "fg": (164, 104, 34),
    },
    {
        "slug": "saree_collection",
        "object": "saree collection",
        "category": "textile",
        "materials": ["cotton"],
        "title": "Set of 3 handloom cotton sarees",
        "description": "Freshly washed cotton sarees in good wearable condition, ideal for everyday use or craft.",
        "shape": "folded",
        "bg": (242, 220, 228),
        "fg": (150, 56, 86),
    },
    {
        "slug": "jeans_bundle",
        "object": "jeans bundle",
        "category": "textile",
        "materials": ["denim", "cotton"],
        "title": "Bundle of 3 denim jeans",
        "description": "Clean pre-owned cotton denim jeans, great for wearing or upcycling bags.",
        "shape": "folded",
        "bg": (216, 226, 240),
        "fg": (52, 82, 134),
    },
    {
        "slug": "iron_cot",
        "object": "iron cot",
        "category": "furniture",
        "materials": ["iron", "steel"],
        "title": "Single folding iron cot frame",
        "description": "Strong welded iron single cot frame, clean and ready for hostel or guest room.",
        "shape": "table",
        "bg": (224, 226, 228),
        "fg": (76, 82, 92),
    },
]

_MATERIAL_TO_CATEGORY = {
    "wood": "wood",
    "bamboo": "wood",
    "glass": "glassware",
    "ceramic": "glassware",
    "plastic": "plastic",
    "textile": "textile",
    "cotton": "textile",
    "denim": "textile",
    "metal": "metal",
    "steel": "metal",
    "aluminium": "metal",
    "iron": "metal",
    "paper": "paper",
    "cardboard": "paper",
    "rubber": "other",
    "electronics": "electronics",
}

_OBJECT_DESCRIPTIONS = {
    "wooden crate": "Sturdy pine wooden crate suitable for home storage, books, or balcony planters.",
    "glass jar": "Clean reusable glass jar with tight lid, great for kitchen pantry staples.",
    "chair": "Pre-owned wooden chair with solid frame, ready for everyday seating or refinishing.",
    "plastic bottle": "Clean rinsed plastic bottle bundle suitable for garden crafts or household storage.",
    "jeans": "Wearable denim jeans with strong fabric, suitable for reuse or denim upcycling.",
    "tin can": "Clean empty metal tin containers suitable for desk organisers or planter pots.",
    "cardboard box": "Dry corrugated cardboard boxes folded neatly for moving or storage.",
    "tyre": "Used rubber tyre clean and dry, great for garden planters or outdoor seating.",
    "mug": "Clean glazed ceramic mug with intact handle for tea, coffee, or desk pens.",
    "plate": "Everyday stainless steel plate, washed and ready for kitchen reuse.",
    "newspaper": "Clean dry stack of old newspapers bundled neatly for packing or crafts.",
    "saree": "Pre-loved traditional saree fabric, clean and ready to wear or repurpose.",
    "pallet": "Solid wooden pallet slats ideal for DIY outdoor benches or vertical gardens.",
    "bucket": "Reusable plastic utility bucket with handle intact and no bottom leaks.",
    "glass bottle": "Clear reusable glass bottle rinsed clean for water, oil, or decor.",
    "tiffin": "Stainless steel multi-tier tiffin carrier for lunches and dry kitchen storage.",
    "t-shirt": "Clean cotton t-shirts suitable for casual wear or textile craft projects.",
    "plastic container": "Clean food-grade plastic storage containers with matching lids.",
    "stool": "Compact wooden utility stool, sturdy and practical for kitchen or balcony.",
    "pot": "Terracotta/ceramic garden pot with minor surface wear, ideal for plants.",
    "tin": "Reusable metal tin box clean and dry for tools or stationery.",
    "bedsheet": "Freshly washed cotton bedsheet suitable for home use or quilting.",
    "pan": "Lightweight aluminium cooking pan, clean and ready for everyday kitchen use.",
    "basket": "Handwoven bamboo basket, lightweight and airy for fruit or laundry storage.",
}


def _load_labels(labels_csv: Path) -> dict[str, dict[str, str]]:
    """Load eval/labels.csv keyed by lowercase filename if present."""
    if not labels_csv.is_file():
        return {}
    mapping: dict[str, dict[str, str]] = {}
    with labels_csv.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            fname = (row.get("file") or "").strip().lower()
            if fname:
                mapping[fname] = {
                    "true_object": (row.get("true_object") or "").strip(),
                    "true_material": (row.get("true_material") or "").strip(),
                    "has_hazard": (row.get("has_hazard") or "").strip().lower(),
                }
    return mapping


def _is_hazardous_entry(filename: str, obj_name: str, material: str, has_hazard: str) -> bool:
    """Return True for any item marked hazardous or matching hazard keywords."""
    if has_hazard in {"1", "true", "yes", "y"}:
        return True
    combined = f"{filename} {obj_name} {material}".lower()
    return any(kw in combined for kw in HAZARD_KEYWORDS)


def _infer_from_filename(filename: str) -> tuple[str, str]:
    """Infer object name and material from an image filename when labels.csv lacks an entry."""
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip().lower()
    if not stem:
        return "household item", "other"
    for mat in _MATERIAL_TO_CATEGORY:
        if mat in stem:
            return stem, mat
    return stem, "other"


def _build_condition_report(
    obj_name: str,
    material: str,
    damage_score: float,
    category_override: str | None = None,
) -> ConditionReport:
    """Build a ConditionReport matching /api/analyze structure."""
    mat_low = material.strip().lower()
    cat = category_override or _MATERIAL_TO_CATEGORY.get(mat_low, "")
    probe = ConditionReport(
        object=obj_name,
        category=cat,
        materials=[mat_low] if mat_low else [],
        damage_score=damage_score,
    )
    resolved_cat = cat or paths.resolve_category(probe)

    defects: list[Defect] = []
    if damage_score >= 0.6:
        defects = [Defect(type="scratch", severity=0.6, location="surface"), Defect(type="dent", severity=0.5, location="side")]
    elif damage_score >= 0.3:
        defects = [Defect(type="scratch", severity=0.35, location="surface")]

    return ConditionReport(
        object=obj_name,
        category=resolved_cat,
        materials=[mat_low] if mat_low else ["mixed"],
        defects=defects,
        damage_score=round(damage_score, 2),
        confidence=0.9,
        image_quality="good",
        hazard_hints=[],
    )


def _pick_price_for_tier(lo: int, hi: int, tier: str) -> int:
    """Choose a realistic rounded INR price producing good_deal, fair, or high labels."""
    safe_lo = max(20, lo)
    safe_hi = max(safe_lo + 20, hi)
    if tier == "good_deal":
        raw = max(10, safe_lo * 0.85)
    elif tier == "high":
        raw = safe_hi * 1.25
    else:
        raw = (safe_lo + safe_hi) / 2.0
    rounded = int(round(raw / 10.0) * 10)
    if tier == "good_deal" and rounded > safe_lo:
        rounded = max(10, (safe_lo // 10) * 10)
    elif tier == "high" and rounded <= safe_hi:
        rounded = ((safe_hi // 10) + 2) * 10
    elif tier == "fair":
        rounded = max(safe_lo + 10 if safe_hi > safe_lo + 10 else safe_lo, min(safe_hi, rounded))
    return max(10, rounded)


def _render_placeholder_image(dest_path: Path, item_name: str, shape: str, bg: tuple[int, int, int], fg: tuple[int, int, int]) -> None:
    """Create a simple coloured Pillow placeholder image with item shape and label."""
    width, height = 640, 480
    img = Image.new("RGB", (width, height), color=bg)
    draw = ImageDraw.Draw(img)

    # Simple geometric illustration per item type
    if shape == "table":
        draw.rectangle([150, 175, 490, 210], fill=fg)
        draw.rectangle([175, 210, 200, 340], fill=fg)
        draw.rectangle([440, 210, 465, 340], fill=fg)
    elif shape == "cabinet":
        draw.rectangle([220, 110, 420, 350], fill=fg)
        draw.line([320, 115, 320, 345], fill=bg, width=4)
        draw.ellipse([296, 220, 308, 232], fill=bg)
        draw.ellipse([332, 220, 344, 232], fill=bg)
    elif shape == "bicycle":
        draw.ellipse([160, 220, 270, 330], outline=fg, width=10)
        draw.ellipse([370, 220, 480, 330], outline=fg, width=10)
        draw.line([215, 275, 310, 275, 425, 275], fill=fg, width=8)
        draw.line([275, 195, 310, 275, 385, 200, 275, 195], fill=fg, width=8)
    elif shape == "pot":
        draw.rounded_rectangle([200, 170, 440, 320], radius=24, fill=fg)
        draw.rectangle([185, 150, 455, 178], fill=fg)
        draw.rectangle([130, 185, 200, 205], fill=fg)
    elif shape == "plates":
        draw.ellipse([180, 150, 380, 350], outline=fg, width=12)
        draw.ellipse([235, 195, 455, 365], outline=fg, width=10)
    elif shape == "books":
        draw.rectangle([185, 265, 455, 315], fill=fg)
        draw.rectangle([205, 215, 435, 260], fill=(max(0, fg[0] - 25), max(0, fg[1] - 15), fg[2]))
        draw.rectangle([225, 165, 415, 210], fill=fg)
    else:
        draw.rounded_rectangle([190, 165, 450, 325], radius=18, fill=fg)
        draw.line([195, 220, 445, 220], fill=bg, width=4)
        draw.line([195, 270, 445, 270], fill=bg, width=4)

    font = ImageFont.load_default()
    label = item_name.title()
    bbox = draw.textbbox((0, 0), label, font=font)
    text_w = bbox[2] - bbox[0]
    draw.rectangle([40, 382, width - 40, 442], fill=(255, 255, 255))
    draw.text(((width - text_w) // 2, 405), label, fill=(32, 32, 32), font=font)
    img.save(dest_path, format="JPEG", quality=90)


def _listing_exists_for_seed(seed_session_id: str) -> bool:
    """Return True if an item+listing with this deterministic seed session_id already exists."""
    with db.get_connection() as conn:
        row = conn.execute(
            """
            SELECT 1
            FROM items i
            INNER JOIN listings l ON l.item_id = i.id
            WHERE i.session_id = ?
            LIMIT 1
            """,
            (seed_session_id,),
        ).fetchone()
    return row is not None


def _insert_seeded_listing(
    user_id: str,
    item_id: str,
    seed_session_id: str,
    image_rel_path: str,
    report: ConditionReport,
    hz_json: str,
    title: str,
    description: str,
    city: str,
    price_inr: float,
    co2_kg: float,
    created_at_str: str,
) -> None:
    """Insert seeded item and open sell listing with an explicit created_at timestamp."""
    listing_id = str(uuid.uuid4())
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO items (id, session_id, user_id, image_path, condition_json, hazard_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                seed_session_id,
                user_id,
                image_rel_path,
                report.model_dump_json(),
                hz_json,
                created_at_str,
            ),
        )
        conn.execute(
            """
            INSERT INTO listings (
                id, user_id, item_id, path, title, description,
                city, price_expected_inr, co2e_saved_kg, status, hidden, created_at
            )
            VALUES (?, ?, ?, 'sell', ?, ?, ?, ?, ?, 'open', 0, ?)
            """,
            (
                listing_id,
                user_id,
                item_id,
                title[:100],
                description[:1000],
                city,
                float(price_inr),
                float(co2_kg),
                created_at_str,
            ),
        )


def _generate_demo_password(length: int = 16) -> str:
    """Generate a random alphanumeric password of at least 12 characters using secrets."""
    if length < 12:
        length = 12
    alphabet = string.ascii_letters + string.digits
    chars = [
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.digits),
        *(secrets.choice(alphabet) for _ in range(length - 3)),
    ]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _update_demo_citizen_password(user_id: str, password_hash: str) -> None:
    """Update password_hash for a single demo citizen account only."""
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ? AND role = 'citizen'",
            (password_hash, user_id),
        )


def _count_existing_seed_listings() -> int:
    """Count existing seeded listings without modifying any listing row."""
    with db.get_connection() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM items i
            INNER JOIN listings l ON l.item_id = i.id
            WHERE i.session_id LIKE 'seed-market:%'
            """
        ).fetchone()
    return int(row["cnt"] or 0) if row else 0


def seed_market(
    images_dir: Path = DEFAULT_EVAL_IMAGES_DIR,
    labels_csv: Path = DEFAULT_EVAL_LABELS_CSV,
    uploads_dir: Path | None = None,
    target_count: int = TARGET_LISTING_COUNT,
    reset_passwords: bool = False,
    password: str | None = None,
) -> dict:
    """Seed 6 demo citizen accounts and ~30 safe sell listings, or reset demo citizen passwords."""
    if password is not None and len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")

    db.init_db()
    resolved_uploads = Path(uploads_dir) if uploads_dir is not None else Path(api_router.UPLOADS_DIR)
    if not reset_passwords:
        resolved_uploads.mkdir(parents=True, exist_ok=True)

    demo_password = password if password is not None else _generate_demo_password()

    users_created = 0
    users_skipped = 0
    passwords_reset = 0
    applied_emails: list[str] = []
    citizen_users: list[dict] = []
    for citizen in DEMO_CITIZENS:
        existing = db.get_user_by_email(citizen["email"])
        if existing is None:
            created_user = db.create_user(
                email=citizen["email"],
                password_hash=auth.hash_password(demo_password),
                role="citizen",
                city=citizen["city"],
                verified=1,
            )
            citizen_users.append(created_user)
            users_created += 1
            applied_emails.append(citizen["email"])
        elif reset_passwords:
            if existing.get("role") == "citizen":
                _update_demo_citizen_password(existing["id"], auth.hash_password(demo_password))
                passwords_reset += 1
                applied_emails.append(citizen["email"])
            citizen_users.append(existing)
        else:
            citizen_users.append(existing)
            users_skipped += 1

    if reset_passwords:
        skipped_listings = _count_existing_seed_listings()
        return {
            "demo_password": demo_password if applied_emails else None,
            "applied_emails": applied_emails,
            "passwords_reset": passwords_reset,
            "users_created": users_created,
            "users_skipped": users_skipped,
            "listings_created": 0,
            "listings_skipped": skipped_listings,
            "hazard_skipped": 0,
            "photos_copied": 0,
            "placeholders_generated": 0,
            "total_available": skipped_listings,
        }

    labels = _load_labels(labels_csv)
    image_files = (
        sorted(
            p
            for p in images_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )
        if images_dir.is_dir()
        else []
    )

    condition_cycle = ("good", "fair", "good", "fair", "poor")
    damage_by_cond = {"good": 0.16, "fair": 0.42, "poor": 0.68}
    tier_cycle = ("good_deal", "fair", "high")

    listings_created = 0
    listings_skipped = 0
    hazard_skipped = 0
    photos_copied = 0
    placeholders_generated = 0
    total_seeded_available = 0

    now_utc = datetime.now(timezone.utc)
    slot_idx = 0

    for img_path in image_files:
        if total_seeded_available >= target_count:
            break

        meta = labels.get(img_path.name.lower())
        if meta:
            obj_name = meta["true_object"] or _infer_from_filename(img_path.name)[0]
            material = meta["true_material"] or _infer_from_filename(img_path.name)[1]
            has_hazard_flag = meta["has_hazard"]
        else:
            obj_name, material = _infer_from_filename(img_path.name)
            has_hazard_flag = ""

        if _is_hazardous_entry(img_path.name, obj_name, material, has_hazard_flag):
            hazard_skipped += 1
            continue

        cond_name = condition_cycle[slot_idx % len(condition_cycle)]
        report = _build_condition_report(obj_name, material, damage_by_cond[cond_name])
        hz = hazard.check_condition(report)
        if hz.level == "block":
            hazard_skipped += 1
            continue

        total_seeded_available += 1
        seed_session_id = f"seed-market:photo:{img_path.name}"
        if _listing_exists_for_seed(seed_session_id):
            listings_skipped += 1
            slot_idx += 1
            continue

        item_id = str(uuid.uuid4())
        ext = img_path.suffix.lower()
        dest_name = f"{item_id}{ext}"
        shutil.copyfile(img_path, resolved_uploads / dest_name)
        photos_copied += 1

        seller = citizen_users[slot_idx % len(citizen_users)]
        city = CITIES[(slot_idx + 1) % len(CITIES)] if slot_idx % 2 else seller["city"]
        lo, hi = paths.sell_price_band(report)
        tier = tier_cycle[slot_idx % len(tier_cycle)]
        price_inr = _pick_price_for_tier(lo, hi, tier)
        co2_kg, _basis = paths.co2_for_path(report, "sell")

        title = f"{cond_name.capitalize()} {obj_name}".title()
        desc = _OBJECT_DESCRIPTIONS.get(
            obj_name.lower(),
            f"Pre-owned {obj_name} made of {material}, clean and ready for local pickup.",
        )

        # Spread created_at over the last 10 days (240 hours).
        hours_ago = int(round((slot_idx / max(1, target_count - 1)) * 230)) + 1
        created_at_str = (now_utc - timedelta(hours=hours_ago)).strftime("%Y-%m-%d %H:%M:%S")

        _insert_seeded_listing(
            user_id=seller["id"],
            item_id=item_id,
            seed_session_id=seed_session_id,
            image_rel_path=f"uploads/{dest_name}",
            report=report,
            hz_json=hz.model_dump_json(),
            title=title,
            description=desc,
            city=city,
            price_inr=price_inr,
            co2_kg=co2_kg,
            created_at_str=created_at_str,
        )
        listings_created += 1
        slot_idx += 1

    # Top up with safe Pillow placeholder items if fewer than target_count real photos were usable.
    ph_idx = 0
    while total_seeded_available < target_count and ph_idx < len(PLACEHOLDER_ITEMS):
        spec = PLACEHOLDER_ITEMS[ph_idx]
        ph_idx += 1

        cond_name = condition_cycle[slot_idx % len(condition_cycle)]
        report = _build_condition_report(
            spec["object"],
            spec["materials"][0],
            damage_by_cond[cond_name],
            category_override=spec["category"],
        )
        hz = hazard.check_condition(report)
        if hz.level == "block":
            continue

        total_seeded_available += 1
        seed_session_id = f"seed-market:placeholder:{spec['slug']}"
        if _listing_exists_for_seed(seed_session_id):
            listings_skipped += 1
            slot_idx += 1
            continue

        item_id = str(uuid.uuid4())
        dest_name = f"{item_id}.jpg"
        _render_placeholder_image(
            resolved_uploads / dest_name,
            spec["object"],
            spec["shape"],
            spec["bg"],
            spec["fg"],
        )
        placeholders_generated += 1

        seller = citizen_users[slot_idx % len(citizen_users)]
        city = CITIES[slot_idx % len(CITIES)]
        lo, hi = paths.sell_price_band(report)
        tier = tier_cycle[slot_idx % len(tier_cycle)]
        price_inr = _pick_price_for_tier(lo, hi, tier)
        co2_kg, _basis = paths.co2_for_path(report, "sell")

        hours_ago = int(round((slot_idx / max(1, target_count - 1)) * 230)) + 1
        created_at_str = (now_utc - timedelta(hours=hours_ago)).strftime("%Y-%m-%d %H:%M:%S")

        _insert_seeded_listing(
            user_id=seller["id"],
            item_id=item_id,
            seed_session_id=seed_session_id,
            image_rel_path=f"uploads/{dest_name}",
            report=report,
            hz_json=hz.model_dump_json(),
            title=spec["title"],
            description=spec["description"],
            city=city,
            price_inr=price_inr,
            co2_kg=co2_kg,
            created_at_str=created_at_str,
        )
        listings_created += 1
        slot_idx += 1

    return {
        "demo_password": demo_password if applied_emails else None,
        "applied_emails": applied_emails,
        "passwords_reset": passwords_reset,
        "users_created": users_created,
        "users_skipped": users_skipped,
        "listings_created": listings_created,
        "listings_skipped": listings_skipped,
        "hazard_skipped": hazard_skipped,
        "photos_copied": photos_copied,
        "placeholders_generated": placeholders_generated,
        "total_available": total_seeded_available,
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for seed_market.py."""
    parser = argparse.ArgumentParser(
        description="Seed SecondLife AI demo citizen accounts and marketplace sell listings."
    )
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="Reset passwords on the 6 demo citizen accounts without modifying other users or listings.",
    )
    parser.add_argument(
        "--password",
        default=None,
        help="Optional custom password (minimum 8 characters) to use instead of a random password.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    if args.password is not None and len(args.password) < 8:
        parser.error("--password must be at least 8 characters long.")

    summary = seed_market(reset_passwords=args.reset_passwords, password=args.password)
    header = (
        "Marketplace demo password reset complete:"
        if args.reset_passwords
        else "Marketplace demo seeding complete:"
    )
    print(header)
    print(
        f"  Passwords reset: {summary['passwords_reset']} | "
        f"Demo citizens created: {summary['users_created']} "
        f"(skipped existing: {summary['users_skipped']})"
    )
    if summary["demo_password"]:
        print(
            "  Shared demo citizen password (printed once, not saved to any file): "
            f"{summary['demo_password']}"
        )
        print("  Applies to demo citizen emails:")
        for email in summary["applied_emails"]:
            print(f"    - {email}")
    else:
        print("  Existing demo citizen accounts kept with their previously set password.")

    print(
        f"  Listings created: {summary['listings_created']} | "
        f"skipped existing: {summary['listings_skipped']} | "
        f"hazard items skipped: {summary['hazard_skipped']}"
    )
    if not args.reset_passwords:
        print(
            f"  Real photos copied to backend/uploads: {summary['photos_copied']} | "
            f"Pillow placeholders generated: {summary['placeholders_generated']}"
        )
    print("\nCommands to run:")
    print("  Backend:  cd backend && .\\.venv\\Scripts\\uvicorn app.main:app --reload")
    print("  Frontend: cd frontend && npm run dev")
    return 0


if __name__ == "__main__":
    sys.exit(main())
