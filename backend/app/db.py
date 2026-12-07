"""SQLite database connection and schema helpers."""

import json
import logging
from pathlib import Path
import sqlite3
import uuid

logger = logging.getLogger("secondlife.db")
DB_PATH = Path(__file__).resolve().parents[1] / "secondlife.db"


def get_connection() -> sqlite3.Connection:
    """Open a SQLite connection to backend/secondlife.db with dict-like rows."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _rebuild_offers_table(conn: sqlite3.Connection, has_buyer_user_id: bool) -> None:
    """Rebuild offers table so partner_id is nullable while preserving rows and indexes."""
    existing_indexes = [
        row["sql"]
        for row in conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = 'offers' AND sql IS NOT NULL"
        ).fetchall()
    ]
    conn.execute("DROP TABLE IF EXISTS offers_new")
    conn.execute(
        """
        CREATE TABLE offers_new (
            id TEXT PRIMARY KEY,
            listing_id TEXT NOT NULL,
            partner_id TEXT,
            buyer_user_id TEXT,
            message TEXT NOT NULL DEFAULT '',
            offer_price_inr REAL,
            contact_note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'rejected')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    buyer_expr = "buyer_user_id" if has_buyer_user_id else "NULL"
    conn.execute(
        f"""
        INSERT INTO offers_new (
            id, listing_id, partner_id, buyer_user_id, message,
            offer_price_inr, contact_note, status, created_at
        )
        SELECT
            id, listing_id, partner_id, {buyer_expr}, message,
            offer_price_inr, contact_note, status, created_at
        FROM offers
        """
    )
    conn.execute("DROP TABLE offers")
    conn.execute("ALTER TABLE offers_new RENAME TO offers")
    for index_sql in existing_indexes:
        conn.execute(index_sql)


def init_db() -> None:
    """Create all SecondLife AI SQLite tables if they do not exist."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                user_id TEXT,
                image_path TEXT NOT NULL,
                condition_json TEXT NOT NULL,
                hazard_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS ideas (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                idea_json TEXT NOT NULL,
                score REAL NOT NULL DEFAULT 0.0,
                features_json TEXT NOT NULL DEFAULT '{}',
                selected INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS plans (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                idea_id TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                cost_lo REAL NOT NULL DEFAULT 0.0,
                cost_hi REAL NOT NULL DEFAULT 0.0,
                co2e_saved_kg REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS feedback (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL DEFAULT '',
                item_id TEXT NOT NULL,
                idea_id TEXT NOT NULL,
                rating INTEGER NOT NULL,
                built INTEGER NOT NULL DEFAULT 0,
                comment TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS user_weights (
                id TEXT PRIMARY KEY,
                weights_json TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS llm_calls (
                id TEXT PRIMARY KEY,
                stage TEXT NOT NULL,
                agent TEXT NOT NULL DEFAULT '',
                model TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                latency_ms REAL NOT NULL DEFAULT 0.0,
                ok INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('citizen', 'partner')),
                org_name TEXT,
                org_type TEXT CHECK(org_type IN ('ngo', 'recycler', 'buyer') OR org_type IS NULL),
                city TEXT NOT NULL DEFAULT '',
                verified INTEGER NOT NULL DEFAULT 0,
                password_changed_at TEXT,
                lat REAL,
                lng REAL,
                address_text TEXT,
                accepts_categories TEXT,
                opening_hours TEXT,
                public_phone TEXT,
                source_url TEXT,
                verified_on TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS password_resets (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                token_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS listings (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                item_id TEXT NOT NULL,
                path TEXT NOT NULL CHECK(path IN ('donate', 'sell', 'recycle')),
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                city TEXT NOT NULL,
                price_expected_inr REAL,
                co2e_saved_kg REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'claimed', 'completed', 'cancelled')),
                hidden INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS offers (
                id TEXT PRIMARY KEY,
                listing_id TEXT NOT NULL,
                partner_id TEXT,
                buyer_user_id TEXT,
                message TEXT NOT NULL DEFAULT '',
                offer_price_inr REAL,
                contact_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'rejected')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                listing_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        # Add columns cleanly if upgrading an existing local secondlife.db.
        user_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        if "password_changed_at" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN password_changed_at TEXT")
        for col_name, col_type in (
            ("lat", "REAL"),
            ("lng", "REAL"),
            ("address_text", "TEXT"),
            ("accepts_categories", "TEXT"),
            ("opening_hours", "TEXT"),
            ("public_phone", "TEXT"),
            ("source_url", "TEXT"),
            ("verified_on", "TEXT"),
        ):
            if col_name not in user_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}")

        item_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(items)").fetchall()
        }
        if "user_id" not in item_cols:
            conn.execute("ALTER TABLE items ADD COLUMN user_id TEXT")

        listing_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(listings)").fetchall()
        }
        if "co2e_saved_kg" not in listing_cols:
            conn.execute(
                "ALTER TABLE listings ADD COLUMN co2e_saved_kg REAL DEFAULT 0.0"
            )
        if "hidden" not in listing_cols:
            conn.execute(
                "ALTER TABLE listings ADD COLUMN hidden INTEGER DEFAULT 0"
            )

        offer_info = conn.execute("PRAGMA table_info(offers)").fetchall()
        offer_cols = {row["name"] for row in offer_info}
        partner_col = next((row for row in offer_info if row["name"] == "partner_id"), None)
        if partner_col is not None and int(partner_col["notnull"] or 0) == 1:
            # SQLite cannot drop NOT NULL via ALTER TABLE; rebuild offers safely.
            _rebuild_offers_table(conn, has_buyer_user_id=("buyer_user_id" in offer_cols))
        elif "buyer_user_id" not in offer_cols:
            conn.execute("ALTER TABLE offers ADD COLUMN buyer_user_id TEXT")
        idea_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(ideas)").fetchall()
        }
        if "features_json" not in idea_cols:
            conn.execute(
                "ALTER TABLE ideas ADD COLUMN features_json TEXT NOT NULL DEFAULT '{}'"
            )

        feedback_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(feedback)").fetchall()
        }
        if "session_id" not in feedback_cols:
            conn.execute(
                "ALTER TABLE feedback ADD COLUMN session_id TEXT NOT NULL DEFAULT ''"
            )
        if "built" not in feedback_cols:
            conn.execute(
                "ALTER TABLE feedback ADD COLUMN built INTEGER NOT NULL DEFAULT 0"
            )

        llm_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(llm_calls)").fetchall()
        }
        if "agent" not in llm_cols:
            conn.execute(
                "ALTER TABLE llm_calls ADD COLUMN agent TEXT NOT NULL DEFAULT ''"
            )
        if "ok" not in llm_cols:
            conn.execute(
                "ALTER TABLE llm_calls ADD COLUMN ok INTEGER NOT NULL DEFAULT 1"
            )


def insert_item(
    item_id: str,
    session_id: str,
    image_path: str,
    condition_json: str,
    hazard_json: str = "{}",
    user_id: str | None = None,
) -> None:
    """Insert an analyzed object record into the items table."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO items (id, session_id, user_id, image_path, condition_json, hazard_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (item_id, session_id, user_id, image_path, condition_json, hazard_json),
        )


def _clean_optional_text(value: str | None) -> str | None:
    """Trim optional string fields and normalize blanks to None."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def serialize_categories(value: list[str] | str | None) -> str | None:
    """Serialize partner category list as a JSON array string (or None when unset)."""
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                items = [str(item).strip().lower() for item in parsed if str(item).strip()]
                return json.dumps(items)
        except json.JSONDecodeError:
            pass
        items = [part.strip().lower() for part in stripped.split(",") if part.strip()]
        return json.dumps(items)
    items = [str(item).strip().lower() for item in value if str(item).strip()]
    return json.dumps(items)


def parse_categories_or_none(raw: str | list | None) -> list[str] | None:
    """Parse stored accepts_categories JSON string into a normalized list (or None)."""
    if raw is None:
        return None
    if isinstance(raw, list):
        return [str(item).strip().lower() for item in raw if str(item).strip()]
    text = str(raw).strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(item).strip().lower() for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    return [part.strip().lower() for part in text.split(",") if part.strip()]


def create_user(
    email: str,
    password_hash: str,
    role: str,
    city: str = "",
    org_name: str | None = None,
    org_type: str | None = None,
    verified: int | bool = 0,
    user_id: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    address_text: str | None = None,
    accepts_categories: list[str] | str | None = None,
    opening_hours: str | None = None,
    public_phone: str | None = None,
    source_url: str | None = None,
    verified_on: str | None = None,
) -> dict:
    """Insert a citizen or partner user row and return the created record."""
    uid = user_id or str(uuid.uuid4())
    normalized_email = email.strip().lower()
    cats_json = serialize_categories(accepts_categories)
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (
                id, email, password_hash, role, org_name, org_type, city, verified,
                lat, lng, address_text, accepts_categories,
                opening_hours, public_phone, source_url, verified_on
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                normalized_email,
                password_hash,
                role,
                _clean_optional_text(org_name),
                org_type,
                city.strip(),
                1 if verified else 0,
                float(lat) if lat is not None else None,
                float(lng) if lng is not None else None,
                _clean_optional_text(address_text),
                cats_json,
                _clean_optional_text(opening_hours),
                _clean_optional_text(public_phone),
                _clean_optional_text(source_url),
                _clean_optional_text(verified_on),
            ),
        )
    created = get_user(uid)
    assert created is not None
    return created


def update_partner_location(
    email: str,
    lat: float,
    lng: float,
    address_text: str | None = None,
    accepts_categories: list[str] | str | None = None,
) -> dict | None:
    """Update a partner's coordinates, address_text, and accepts_categories JSON list."""
    normalized_email = email.strip().lower()
    cats_json = serialize_categories(accepts_categories if accepts_categories is not None else [])
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE users
            SET lat = ?, lng = ?, address_text = ?, accepts_categories = ?
            WHERE LOWER(email) = ?
            """,
            (
                float(lat),
                float(lng),
                _clean_optional_text(address_text),
                cats_json,
                normalized_email,
            ),
        )
    return get_user_by_email(normalized_email)


def get_verified_partners_by_org_type(org_type: str) -> list[dict]:
    """Fetch verified partners of the given org_type that have coordinates set."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                id, org_name, org_type, lat, lng, address_text,
                accepts_categories, opening_hours, public_phone, source_url, verified_on
            FROM users
            WHERE role = 'partner'
              AND verified = 1
              AND org_type = ?
              AND lat IS NOT NULL
              AND lng IS NOT NULL
            """,
            (org_type,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_user_by_email(email: str) -> dict | None:
    """Fetch a user row by normalized email, or return None if not found."""
    normalized_email = email.strip().lower()
    if not normalized_email:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = ?",
            (normalized_email,),
        ).fetchone()
    return dict(row) if row is not None else None


def get_user(user_id: str) -> dict | None:
    """Fetch a user row by ID, or return None if not found."""
    if not user_id or not user_id.strip():
        return None
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id.strip(),)).fetchone()
    return dict(row) if row is not None else None


def set_user_verified(email: str, verified: bool = True) -> dict | None:
    """Update a user's verified flag by email and return the updated record."""
    normalized_email = email.strip().lower()
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET verified = ? WHERE LOWER(email) = ?",
            (1 if verified else 0, normalized_email),
        )
    return get_user_by_email(normalized_email)


def update_user_password(user_id: str, password_hash: str, password_changed_at: str) -> None:
    """Update a user's password hash and password_changed_at timestamp."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?",
            (password_hash, password_changed_at, user_id),
        )


def create_password_reset(
    user_id: str,
    token_hash: str,
    expires_at: str,
    now_iso: str,
) -> str:
    """Invalidate older unused reset tokens for user_id and insert a new reset token row."""
    reset_id = str(uuid.uuid4())
    with get_connection() as conn:
        conn.execute(
            "UPDATE password_resets SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
            (now_iso, user_id),
        )
        conn.execute(
            """
            INSERT INTO password_resets (id, user_id, token_hash, expires_at, used_at, created_at)
            VALUES (?, ?, ?, ?, NULL, ?)
            """,
            (reset_id, user_id, token_hash, expires_at, now_iso),
        )
    return reset_id


def get_password_reset_by_hash(token_hash: str) -> dict | None:
    """Fetch a password_resets row by sha256 token_hash, or return None."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM password_resets WHERE token_hash = ? LIMIT 1",
            (token_hash,),
        ).fetchone()
    return dict(row) if row is not None else None


def consume_password_reset_and_update_password(
    reset_id: str,
    user_id: str,
    password_hash: str,
    now_iso: str,
) -> bool:
    """Atomically mark a reset token used and update the user's password and password_changed_at."""
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE password_resets SET used_at = ? WHERE id = ? AND used_at IS NULL",
            (now_iso, reset_id),
        )
        if cur.rowcount != 1:
            return False
        conn.execute(
            "UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?",
            (password_hash, now_iso, user_id),
        )
    return True


def attach_item_user(item_id: str, user_id: str) -> None:
    """Attach an unowned item record to a citizen user_id."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE items SET user_id = ? WHERE id = ? AND (user_id IS NULL OR user_id = '')",
            (user_id, item_id),
        )


def create_listing(
    user_id: str,
    item_id: str,
    path: str,
    title: str,
    description: str,
    city: str,
    price_expected_inr: float | None = None,
    co2e_saved_kg: float = 0.0,
) -> dict:
    """Insert a new donate/sell/recycle listing and return the stored row."""
    listing_id = str(uuid.uuid4())
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO listings (
                id, user_id, item_id, path, title, description,
                city, price_expected_inr, co2e_saved_kg, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open')
            """,
            (
                listing_id,
                user_id,
                item_id,
                path,
                title,
                description,
                city,
                price_expected_inr,
                float(co2e_saved_kg),
            ),
        )
    created = get_listing(listing_id)
    assert created is not None
    return created


def get_listing(listing_id: str) -> dict | None:
    """Fetch a single listing joined with its item condition_json and offers_count."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                l.*,
                i.condition_json AS condition_json,
                (SELECT COUNT(*) FROM offers o WHERE o.listing_id = l.id) AS offers_count
            FROM listings l
            LEFT JOIN items i ON l.item_id = i.id
            WHERE l.id = ?
            """,
            (listing_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def get_listings_by_user(user_id: str) -> list[dict]:
    """Fetch all listings owned by a citizen, newest first, with offers_count."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                l.*,
                i.condition_json AS condition_json,
                (SELECT COUNT(*) FROM offers o WHERE o.listing_id = l.id) AS offers_count
            FROM listings l
            LEFT JOIN items i ON l.item_id = i.id
            WHERE l.user_id = ?
            ORDER BY l.created_at DESC, l.rowid DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_open_listings_for_partner(path: str, city: str) -> list[dict]:
    """Fetch open listings matching partner path and city (case-insensitive)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                l.id, l.item_id, l.path, l.title, l.description,
                l.city, l.price_expected_inr, l.co2e_saved_kg, l.status, l.created_at,
                i.condition_json AS condition_json
            FROM listings l
            LEFT JOIN items i ON l.item_id = i.id
            WHERE l.status = 'open'
              AND l.path = ?
              AND LOWER(l.city) = LOWER(?)
            ORDER BY l.created_at DESC, l.rowid DESC
            """,
            (path, city.strip()),
        ).fetchall()
    return [dict(row) for row in rows]


def complete_listing(listing_id: str) -> dict | None:
    """Mark a claimed listing as completed."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE listings SET status = 'completed' WHERE id = ?",
            (listing_id,),
        )
    return get_listing(listing_id)


def has_pending_offer(listing_id: str, partner_id: str) -> bool:
    """Return True if this partner already has a pending offer on the listing."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT 1 FROM offers
            WHERE listing_id = ? AND partner_id = ? AND status = 'pending'
            LIMIT 1
            """,
            (listing_id, partner_id),
        ).fetchone()
    return row is not None


def has_any_offer(listing_id: str, partner_id: str) -> bool:
    """Return True if this partner has ever sent an offer on the listing."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM offers WHERE listing_id = ? AND partner_id = ? LIMIT 1",
            (listing_id, partner_id),
        ).fetchone()
    return row is not None


def create_offer(
    listing_id: str,
    partner_id: str,
    message: str,
    offer_price_inr: float | None = None,
    contact_note: str = "",
) -> dict:
    """Insert a pending partner offer on a listing and return the stored offer."""
    offer_id = str(uuid.uuid4())
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO offers (
                id, listing_id, partner_id, message, offer_price_inr, contact_note, status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
            """,
            (offer_id, listing_id, partner_id, message, offer_price_inr, contact_note),
        )
    created = get_offer(offer_id)
    assert created is not None
    return created


def has_any_buy_request(listing_id: str, buyer_user_id: str) -> bool:
    """Return True if this citizen already sent a buy request on the listing."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM offers WHERE listing_id = ? AND buyer_user_id = ? LIMIT 1",
            (listing_id, buyer_user_id),
        ).fetchone()
    return row is not None


def create_buy_request(
    listing_id: str,
    buyer_user_id: str,
    message: str,
    offer_price_inr: float | None = None,
    contact_note: str = "",
) -> dict:
    """Insert a pending citizen buy request on a listing and return the stored offer."""
    offer_id = str(uuid.uuid4())
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO offers (
                id, listing_id, partner_id, buyer_user_id, message, offer_price_inr, contact_note, status
            )
            VALUES (?, ?, NULL, ?, ?, ?, ?, 'pending')
            """,
            (offer_id, listing_id, buyer_user_id, message, offer_price_inr, contact_note),
        )
    created = get_offer(offer_id)
    assert created is not None
    return created


def get_offer(offer_id: str) -> dict | None:
    """Fetch an offer joined with partner/buyer info and listing info."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                o.*,
                u.org_name AS partner_org_name,
                u.org_type AS partner_org_type,
                u.city AS partner_city,
                b.email AS buyer_email,
                l.title AS listing_title,
                l.path AS listing_path,
                l.city AS listing_city,
                l.status AS listing_status
            FROM offers o
            LEFT JOIN users u ON o.partner_id = u.id
            LEFT JOIN users b ON o.buyer_user_id = b.id
            LEFT JOIN listings l ON o.listing_id = l.id
            WHERE o.id = ?
            """,
            (offer_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def get_offers_for_listing(listing_id: str) -> list[dict]:
    """Fetch all offers on a listing with partner organisation or buyer email details."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                o.*,
                u.org_name AS partner_org_name,
                u.org_type AS partner_org_type,
                u.city AS partner_city,
                b.email AS buyer_email
            FROM offers o
            LEFT JOIN users u ON o.partner_id = u.id
            LEFT JOIN users b ON o.buyer_user_id = b.id
            WHERE o.listing_id = ?
            ORDER BY o.created_at DESC, o.rowid DESC
            """,
            (listing_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_offers_by_partner(partner_id: str) -> list[dict]:
    """Fetch all offers submitted by a partner, newest first."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                o.*,
                l.title AS listing_title,
                l.path AS listing_path,
                l.city AS listing_city,
                l.status AS listing_status
            FROM offers o
            LEFT JOIN listings l ON o.listing_id = l.id
            WHERE o.partner_id = ?
            ORDER BY o.created_at DESC, o.rowid DESC
            """,
            (partner_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_offers_by_buyer(buyer_user_id: str) -> list[dict]:
    """Fetch all buy requests submitted by a citizen, newest first."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                o.*,
                l.title AS listing_title,
                l.path AS listing_path,
                l.city AS listing_city,
                l.status AS listing_status
            FROM offers o
            LEFT JOIN listings l ON o.listing_id = l.id
            WHERE o.buyer_user_id = ?
            ORDER BY o.created_at DESC, o.rowid DESC
            """,
            (buyer_user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def accept_offer(offer_id: str, listing_id: str) -> dict | None:
    """Accept one offer, reject all other pending offers on the listing, and mark listing claimed."""
    with get_connection() as conn:
        conn.execute("UPDATE offers SET status = 'accepted' WHERE id = ?", (offer_id,))
        conn.execute(
            "UPDATE offers SET status = 'rejected' WHERE listing_id = ? AND id != ? AND status = 'pending'",
            (listing_id, offer_id),
        )
        conn.execute("UPDATE listings SET status = 'claimed' WHERE id = ?", (listing_id,))
    return get_offer(offer_id)


def reject_offer(offer_id: str) -> dict | None:
    """Mark a pending offer as rejected."""
    with get_connection() as conn:
        conn.execute("UPDATE offers SET status = 'rejected' WHERE id = ?", (offer_id,))
    return get_offer(offer_id)


def get_item(item_id: str) -> dict | None:
    """Fetch an item row by ID from SQLite, or return None if missing."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row is not None else None


def save_ideas(
    item_id: str,
    ideas: list,
    scores: list[float] | None = None,
    features_list: list[dict[str, float]] | None = None,
) -> None:
    """Replace and store candidate ideas, scores, and PFAR features for an item."""
    with get_connection() as conn:
        conn.execute("DELETE FROM ideas WHERE item_id = ?", (item_id,))
        for idx, idea in enumerate(ideas):
            score = scores[idx] if scores and idx < len(scores) else 0.0
            feats = features_list[idx] if features_list and idx < len(features_list) else {}
            row_id = f"{item_id}__{idea.id}"
            conn.execute(
                """
                INSERT INTO ideas (id, item_id, idea_json, score, features_json, selected)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (row_id, item_id, idea.model_dump_json(), float(score), json.dumps(feats)),
            )


def get_idea_features(item_id: str, idea_id: str) -> dict[str, float]:
    """Return stored PFAR feature_scores dict for a candidate idea, or {} if missing."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT features_json FROM ideas WHERE id = ? AND item_id = ?",
            (f"{item_id}__{idea_id}", item_id),
        ).fetchone()
    if row is None or not row["features_json"]:
        return {}
    data = json.loads(row["features_json"])
    return data if isinstance(data, dict) else {}


def get_user_weights(session_id: str) -> dict[str, float] | None:
    """Load saved PFAR weights for a session from user_weights, or None if not set."""
    if not session_id or not session_id.strip():
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT weights_json FROM user_weights WHERE id = ?",
            (session_id.strip(),),
        ).fetchone()
    if row is None or not row["weights_json"]:
        return None
    data = json.loads(row["weights_json"])
    return {str(k): float(v) for k, v in data.items()} if isinstance(data, dict) else None


def save_user_weights(session_id: str, weights: dict[str, float]) -> None:
    """Insert or update learned PFAR weights for a session in user_weights."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO user_weights (id, weights_json, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                weights_json = excluded.weights_json,
                updated_at = CURRENT_TIMESTAMP
            """,
            (session_id.strip(), json.dumps(weights)),
        )


def get_session_mean_rating(session_id: str) -> float:
    """Return the running mean rating for a session, or 3.0 if no prior ratings exist."""
    if not session_id or not session_id.strip():
        return 3.0
    with get_connection() as conn:
        row = conn.execute(
            "SELECT AVG(rating) AS avg_rating, COUNT(*) AS cnt FROM feedback WHERE session_id = ?",
            (session_id.strip(),),
        ).fetchone()
    if row is None or int(row["cnt"] or 0) == 0 or row["avg_rating"] is None:
        return 3.0
    return float(row["avg_rating"])


def save_feedback(
    feedback_id: str,
    session_id: str,
    item_id: str,
    idea_id: str,
    rating: int,
    built: bool = False,
    comment: str = "",
) -> None:
    """Persist a user rating and built flag in the feedback table."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO feedback (id, session_id, item_id, idea_id, rating, built, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (feedback_id, session_id.strip(), item_id, idea_id, int(rating), int(bool(built)), comment),
        )


def get_ideas(item_id: str) -> list[dict]:
    """Fetch stored candidate idea rows for an item."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM ideas WHERE item_id = ? ORDER BY score DESC, rowid ASC",
            (item_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_plan(plan_id: str, item_id: str, idea_id: str, plan) -> None:
    """Persist a generated Plan and mark its idea as selected in the ideas table."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO plans (id, item_id, idea_id, plan_json, cost_lo, cost_hi, co2e_saved_kg)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id,
                item_id,
                idea_id,
                plan.model_dump_json(),
                float(plan.cost_lo),
                float(plan.cost_hi),
                float(plan.co2e_saved_kg),
            ),
        )
        conn.execute("UPDATE ideas SET selected = 0 WHERE item_id = ?", (item_id,))
        conn.execute(
            "UPDATE ideas SET selected = 1 WHERE id = ? AND item_id = ?",
            (f"{item_id}__{idea_id}", item_id),
        )


def get_history(
    session_id: str | None = None,
    limit: int = 50,
    user_id: str | None = None,
) -> dict:
    """Return items, plan impact totals, and (for logged-in users) their listings."""
    sid = session_id.strip() if session_id and session_id.strip() else ""
    uid = user_id.strip() if user_id and user_id.strip() else ""

    with get_connection() as conn:
        if uid:
            if sid:
                item_rows = conn.execute(
                    """
                    SELECT id, condition_json, created_at
                    FROM items
                    WHERE user_id = ? OR (session_id = ? AND (user_id IS NULL OR user_id = ''))
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (uid, sid, limit),
                ).fetchall()
                totals_row = conn.execute(
                    """
                    SELECT
                        COUNT(p.id) AS plans_count,
                        COALESCE(SUM(p.co2e_saved_kg), 0.0) AS total_co2e,
                        COALESCE(SUM(p.cost_hi), 0.0) AS total_cost_hi
                    FROM plans p
                    INNER JOIN items i ON p.item_id = i.id
                    WHERE i.user_id = ? OR (i.session_id = ? AND (i.user_id IS NULL OR i.user_id = ''))
                    """,
                    (uid, sid),
                ).fetchone()
            else:
                item_rows = conn.execute(
                    """
                    SELECT id, condition_json, created_at
                    FROM items
                    WHERE user_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (uid, limit),
                ).fetchall()
                totals_row = conn.execute(
                    """
                    SELECT
                        COUNT(p.id) AS plans_count,
                        COALESCE(SUM(p.co2e_saved_kg), 0.0) AS total_co2e,
                        COALESCE(SUM(p.cost_hi), 0.0) AS total_cost_hi
                    FROM plans p
                    INNER JOIN items i ON p.item_id = i.id
                    WHERE i.user_id = ?
                    """,
                    (uid,),
                ).fetchone()
        elif sid:
            item_rows = conn.execute(
                """
                SELECT id, condition_json, created_at
                FROM items
                WHERE session_id = ? AND (user_id IS NULL OR user_id = '')
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (sid, limit),
            ).fetchall()
            totals_row = conn.execute(
                """
                SELECT
                    COUNT(p.id) AS plans_count,
                    COALESCE(SUM(p.co2e_saved_kg), 0.0) AS total_co2e,
                    COALESCE(SUM(p.cost_hi), 0.0) AS total_cost_hi
                FROM plans p
                INNER JOIN items i ON p.item_id = i.id
                WHERE i.session_id = ? AND (i.user_id IS NULL OR i.user_id = '')
                """,
                (sid,),
            ).fetchone()
        else:
            item_rows = []
            totals_row = None

        items_out: list[dict] = []
        for row in item_rows:
            cond = json.loads(row["condition_json"])
            chosen_row = conn.execute(
                """
                SELECT idea_json
                FROM ideas
                WHERE item_id = ? AND selected = 1
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (row["id"],),
            ).fetchone()
            chosen_title = None
            if chosen_row is not None:
                chosen_title = json.loads(chosen_row["idea_json"]).get("title")

            items_out.append(
                {
                    "id": row["id"],
                    "object": cond.get("object", ""),
                    "date": row["created_at"],
                    "chosen_idea_title": chosen_title,
                }
            )

    result: dict = {
        "session_id": session_id,
        "items": items_out,
        "totals": {
            "plans": int(totals_row["plans_count"]) if totals_row else 0,
            "co2e_saved_kg": round(float(totals_row["total_co2e"]), 2) if totals_row else 0.0,
            "cost_hi": round(float(totals_row["total_cost_hi"]), 2) if totals_row else 0.0,
        },
    }
    if uid:
        listing_rows = get_listings_by_user(uid)
        result["listings"] = [
            {
                "id": row["id"],
                "item_id": row["item_id"],
                "path": row["path"],
                "title": row["title"],
                "status": row["status"],
                "city": row["city"],
                "price_expected_inr": row.get("price_expected_inr"),
                "co2e_saved_kg": round(float(row.get("co2e_saved_kg") or 0.0), 2),
                "offers_count": int(row.get("offers_count") or 0),
                "created_at": row.get("created_at"),
            }
            for row in listing_rows
        ]
    return result


def get_impact_summary(
    user_id: str | None = None,
    session_id: str | None = None,
) -> dict:
    """Compute circular impact totals from plans and completed listings."""
    uid = user_id.strip() if user_id and user_id.strip() else ""
    sid = session_id.strip() if session_id and session_id.strip() else ""

    if not uid and not sid:
        return {
            "plans_made": 0,
            "donated": 0,
            "sold": 0,
            "recycled": 0,
            "co2e_saved_kg_total": 0.0,
            "inr_value_total": 0.0,
        }

    with get_connection() as conn:
        if uid:
            plan_row = conn.execute(
                """
                SELECT COUNT(p.id) AS plans_made, COALESCE(SUM(p.co2e_saved_kg), 0.0) AS plan_co2
                FROM plans p
                INNER JOIN items i ON p.item_id = i.id
                WHERE i.user_id = ?
                """,
                (uid,),
            ).fetchone()
            listing_row = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN path = 'donate' THEN 1 ELSE 0 END) AS donated,
                    SUM(CASE WHEN path = 'sell' THEN 1 ELSE 0 END) AS sold,
                    SUM(CASE WHEN path = 'recycle' THEN 1 ELSE 0 END) AS recycled,
                    COALESCE(SUM(co2e_saved_kg), 0.0) AS listing_co2,
                    COALESCE(SUM(CASE WHEN path = 'sell' THEN COALESCE(price_expected_inr, 0.0) ELSE 0.0 END), 0.0) AS inr_total
                FROM listings
                WHERE user_id = ? AND status = 'completed'
                """,
                (uid,),
            ).fetchone()
        else:
            plan_row = conn.execute(
                """
                SELECT COUNT(p.id) AS plans_made, COALESCE(SUM(p.co2e_saved_kg), 0.0) AS plan_co2
                FROM plans p
                INNER JOIN items i ON p.item_id = i.id
                WHERE i.session_id = ? AND (i.user_id IS NULL OR i.user_id = '')
                """,
                (sid,),
            ).fetchone()
            listing_row = None

    plans_made = int(plan_row["plans_made"] or 0) if plan_row else 0
    plan_co2 = float(plan_row["plan_co2"] or 0.0) if plan_row else 0.0
    donated = int(listing_row["donated"] or 0) if listing_row else 0
    sold = int(listing_row["sold"] or 0) if listing_row else 0
    recycled = int(listing_row["recycled"] or 0) if listing_row else 0
    listing_co2 = float(listing_row["listing_co2"] or 0.0) if listing_row else 0.0
    inr_total = float(listing_row["inr_total"] or 0.0) if listing_row else 0.0

    return {
        "plans_made": plans_made,
        "donated": donated,
        "sold": sold,
        "recycled": recycled,
        "co2e_saved_kg_total": round(plan_co2 + listing_co2, 2),
        "inr_value_total": round(inr_total, 2),
    }


def log_llm_call(
    agent: str,
    model: str,
    latency_ms: float,
    ok: bool,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> None:
    """Persist an LLM call record (agent, latency, ok) to the llm_calls table."""
    resolved_agent = (agent or "unknown").strip() or "unknown"
    params = (
        str(uuid.uuid4()),
        resolved_agent,
        resolved_agent,
        model,
        int(prompt_tokens),
        int(completion_tokens),
        round(float(latency_ms), 3),
        1 if ok else 0,
    )
    sql = """
        INSERT INTO llm_calls (id, stage, agent, model, prompt_tokens, completion_tokens, latency_ms, ok)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    try:
        with get_connection() as conn:
            conn.execute(sql, params)
    except sqlite3.OperationalError:
        try:
            init_db()
            with get_connection() as conn:
                conn.execute(sql, params)
        except sqlite3.Error as exc:
            logger.warning("Failed to log llm_call to SQLite: %s", exc)
    except sqlite3.Error as exc:
        logger.warning("Failed to log llm_call to SQLite: %s", exc)


def get_llm_metrics() -> dict:
    """Return average latency and call counts per agent from the llm_calls table."""
    sql = """
        SELECT
            COALESCE(NULLIF(agent, ''), stage) AS agent_name,
            COUNT(*) AS calls,
            SUM(CASE WHEN ok = 1 THEN 1 ELSE 0 END) AS ok_calls,
            ROUND(AVG(latency_ms), 2) AS avg_latency_ms
        FROM llm_calls
        GROUP BY COALESCE(NULLIF(agent, ''), stage)
        ORDER BY agent_name ASC
    """
    try:
        with get_connection() as conn:
            rows = conn.execute(sql).fetchall()
    except sqlite3.OperationalError:
        init_db()
        with get_connection() as conn:
            rows = conn.execute(sql).fetchall()

    agents = [
        {
            "agent": row["agent_name"],
            "calls": int(row["calls"]),
            "ok_calls": int(row["ok_calls"] or 0),
            "avg_latency_ms": round(float(row["avg_latency_ms"] or 0.0), 2),
        }
        for row in rows
    ]
    return {
        "agents": agents,
        "avg_latency_ms": {item["agent"]: item["avg_latency_ms"] for item in agents},
    }


def get_open_market_listings(exclude_user_id: str | None = None) -> list[dict]:
    """Fetch open, unhidden sell listings joined with item condition/hazard and seller email."""
    sql = """
        SELECT
            l.id,
            l.user_id,
            l.item_id,
            l.path,
            l.title,
            l.description,
            l.city,
            l.price_expected_inr,
            l.status,
            l.hidden,
            l.created_at,
            i.condition_json AS condition_json,
            i.hazard_json AS hazard_json,
            u.email AS seller_email
        FROM listings l
        LEFT JOIN items i ON l.item_id = i.id
        LEFT JOIN users u ON l.user_id = u.id
        WHERE l.path = 'sell'
          AND l.status = 'open'
          AND COALESCE(l.hidden, 0) = 0
    """
    params: list[object] = []
    if exclude_user_id:
        sql += " AND l.user_id != ?"
        params.append(exclude_user_id)
    sql += " ORDER BY l.created_at DESC, l.rowid DESC"

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def get_open_market_listing(listing_id: str) -> dict | None:
    """Fetch a single open, unhidden sell listing by ID for the public marketplace."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                l.id,
                l.user_id,
                l.item_id,
                l.path,
                l.title,
                l.description,
                l.city,
                l.price_expected_inr,
                l.status,
                l.hidden,
                l.created_at,
                i.condition_json AS condition_json,
                i.hazard_json AS hazard_json,
                u.email AS seller_email
            FROM listings l
            LEFT JOIN items i ON l.item_id = i.id
            LEFT JOIN users u ON l.user_id = u.id
            WHERE l.id = ?
              AND l.path = 'sell'
              AND l.status = 'open'
              AND COALESCE(l.hidden, 0) = 0
            """,
            (listing_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def has_user_reported_listing(listing_id: str, user_id: str) -> bool:
    """Return True if this user has already reported the listing."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM reports WHERE listing_id = ? AND user_id = ? LIMIT 1",
            (listing_id, user_id),
        ).fetchone()
    return row is not None


def create_report(listing_id: str, user_id: str, reason: str) -> int:
    """Insert a listing report and return the updated total report count for that listing."""
    report_id = str(uuid.uuid4())
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO reports (id, listing_id, user_id, reason)
            VALUES (?, ?, ?, ?)
            """,
            (report_id, listing_id, user_id, reason),
        )
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM reports WHERE listing_id = ?",
            (listing_id,),
        ).fetchone()
        total = int(row["cnt"] or 0) if row else 0
        if total >= 3:
            conn.execute("UPDATE listings SET hidden = 1 WHERE id = ?", (listing_id,))
    return total


def unhide_listing(listing_id: str) -> bool:
    """Restore a hidden listing's visibility (hidden = 0). Returns True if listing exists."""
    with get_connection() as conn:
        cur = conn.execute("UPDATE listings SET hidden = 0 WHERE id = ?", (listing_id,))
    return cur.rowcount > 0
