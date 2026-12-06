"""Focused tests for Phase 3 Marketplace SQLite schema and migrations."""

import sqlite3

import pytest

from app import db


def test_init_db_fresh_has_phase3_schema(tmp_path, monkeypatch):
    fresh_db = tmp_path / "fresh.db"
    monkeypatch.setattr(db, "DB_PATH", fresh_db)

    db.init_db()

    with sqlite3.connect(fresh_db) as conn:
        conn.row_factory = sqlite3.Row
        listing_cols = {
            row["name"]: row for row in conn.execute("PRAGMA table_info(listings)").fetchall()
        }
        offer_cols = {
            row["name"]: row for row in conn.execute("PRAGMA table_info(offers)").fetchall()
        }
        report_cols = [
            row["name"] for row in conn.execute("PRAGMA table_info(reports)").fetchall()
        ]

        assert "hidden" in listing_cols
        assert listing_cols["hidden"]["dflt_value"] == "0"

        assert "partner_id" in offer_cols
        assert offer_cols["partner_id"]["notnull"] == 0
        assert "buyer_user_id" in offer_cols

        assert report_cols == ["id", "listing_id", "user_id", "reason", "created_at"]

        # Citizen buy-request with partner_id = NULL should succeed.
        conn.execute(
            """
            INSERT INTO offers (id, listing_id, partner_id, buyer_user_id, message, contact_note, status)
            VALUES ('offer-1', 'listing-1', NULL, 'buyer-1', 'Interested!', 'Call me', 'pending')
            """
        )
        row = conn.execute("SELECT * FROM offers WHERE id = 'offer-1'").fetchone()
        assert row["partner_id"] is None
        assert row["buyer_user_id"] == "buyer-1"

        # CHECK constraint on status must still be enforced.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO offers (id, listing_id, partner_id, buyer_user_id, status)
                VALUES ('offer-bad', 'listing-1', NULL, 'buyer-1', 'invalid_status')
                """
            )


def test_init_db_migrates_legacy_phase2_db_safely(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy_phase2.db"
    with sqlite3.connect(legacy_db) as conn:
        conn.executescript(
            """
            CREATE TABLE listings (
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
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE offers (
                id TEXT PRIMARY KEY,
                listing_id TEXT NOT NULL,
                partner_id TEXT NOT NULL,
                message TEXT NOT NULL DEFAULT '',
                offer_price_inr REAL,
                contact_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'rejected')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX idx_offers_listing_id ON offers(listing_id);

            INSERT INTO listings (id, user_id, item_id, path, title, city, price_expected_inr, status)
            VALUES ('l-1', 'u-1', 'i-1', 'sell', 'Wooden Chair', 'Bengaluru', 450.0, 'open');

            INSERT INTO offers (id, listing_id, partner_id, message, offer_price_inr, contact_note, status)
            VALUES ('o-1', 'l-1', 'p-1', 'Can pick up tomorrow', 400.0, '9999999999', 'pending');
            """
        )

    monkeypatch.setattr(db, "DB_PATH", legacy_db)
    db.init_db()
    # Running a second time must be idempotent.
    db.init_db()

    with sqlite3.connect(legacy_db) as conn:
        conn.row_factory = sqlite3.Row
        listing_row = conn.execute("SELECT * FROM listings WHERE id = 'l-1'").fetchone()
        assert listing_row is not None
        assert listing_row["title"] == "Wooden Chair"
        assert listing_row["hidden"] == 0

        offer_cols = {
            row["name"]: row for row in conn.execute("PRAGMA table_info(offers)").fetchall()
        }
        assert offer_cols["partner_id"]["notnull"] == 0
        assert "buyer_user_id" in offer_cols

        existing_offer = conn.execute("SELECT * FROM offers WHERE id = 'o-1'").fetchone()
        assert existing_offer is not None
        assert existing_offer["partner_id"] == "p-1"
        assert existing_offer["buyer_user_id"] is None
        assert existing_offer["offer_price_inr"] == 400.0
        assert existing_offer["contact_note"] == "9999999999"
        assert existing_offer["status"] == "pending"

        # Custom index on offers must be preserved after table rebuild.
        indexes = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'offers'"
            ).fetchall()
        }
        assert "idx_offers_listing_id" in indexes

        # reports table must exist.
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        assert "reports" in tables
