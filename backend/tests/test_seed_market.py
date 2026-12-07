"""Tests for backend/scripts/seed_market.py using temporary DB and uploads folder."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app import auth, db, main
from app.config import settings
from app.routers import api as api_router
from scripts import seed_market


@pytest.fixture
def isolated_seed_env(tmp_path, monkeypatch):
    """Isolate SQLite DB, uploads folder, JWT secret, and rate limiter."""
    tmp_db = tmp_path / "seed_market_test.db"
    tmp_uploads = tmp_path / "uploads"
    tmp_uploads.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(db, "DB_PATH", tmp_db)
    monkeypatch.setattr(api_router, "UPLOADS_DIR", tmp_uploads)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-seed-market-secret-32bytes-minimum")
    main.reset_rate_limiter()
    yield tmp_uploads
    main.reset_rate_limiter()


def test_seed_market_populates_safe_listings_and_is_idempotent(isolated_seed_env: Path):
    tmp_uploads = isolated_seed_env

    first = seed_market.seed_market(uploads_dir=tmp_uploads)
    assert first["users_created"] == 6
    assert first["users_skipped"] == 0
    assert first["listings_created"] == 30
    assert first["hazard_skipped"] >= 4
    assert first["demo_password"]

    # Verify all 6 demo citizen accounts exist with PBKDF2 password hashes.
    for citizen in seed_market.DEMO_CITIZENS:
        user_row = db.get_user_by_email(citizen["email"])
        assert user_row is not None
        assert user_row["role"] == "citizen"
        assert user_row["password_hash"] != first["demo_password"]
        assert auth.verify_password(first["demo_password"], user_row["password_hash"]) is True

    # Verify uploaded image files were created in tmp_uploads with UUID names.
    uploaded_files = list(tmp_uploads.iterdir())
    assert len(uploaded_files) == 30

    # Second run must skip existing demo users and listings without duplicating files.
    second = seed_market.seed_market(uploads_dir=tmp_uploads)
    assert second["users_created"] == 0
    assert second["users_skipped"] == 6
    assert second["listings_created"] == 0
    assert second["listings_skipped"] == 30
    assert second["photos_copied"] == 0
    assert second["placeholders_generated"] == 0
    assert len(list(tmp_uploads.iterdir())) == 30

    # Verify seeded listings appear in GET /api/market and no hazard items are listed.
    with TestClient(main.app) as client:
        res = client.get("/api/market?limit=50")
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 30
        items = body["items"]
        assert len(items) == 30

        titles_and_descs = " ".join(f"{it['title']} {it['description']}".lower() for it in items)
        for blocked_kw in ("power bank", "cfl", "paint can", "smartphone"):
            assert blocked_kw not in titles_and_descs

        labels = {it["fair_price_label"] for it in items}
        assert {"good_deal", "fair", "high"}.issubset(labels)

        cities = {it["city"] for it in items}
        assert len(cities) >= 4

        # Verify listing image endpoint works for seeded listings.
        img_res = client.get(items[0]["image_url"])
        assert img_res.status_code == 200
        assert len(img_res.content) > 100


def test_reset_passwords_updates_only_demo_citizens_and_preserves_listings(
    isolated_seed_env: Path,
    capsys: pytest.CaptureFixture[str],
):
    tmp_uploads = isolated_seed_env

    # 1. Seed demo citizens + listings, plus a non-demo citizen and a partner account.
    first = seed_market.seed_market(uploads_dir=tmp_uploads)
    old_password = first["demo_password"]
    assert old_password

    non_demo_pw = "NonDemoUserPass99"
    partner_pw = "PartnerAccountPass99"
    non_demo_user = db.create_user(
        email="regular_citizen@example.com",
        password_hash=auth.hash_password(non_demo_pw),
        role="citizen",
        city="Bengaluru",
        verified=1,
    )
    partner_user = db.create_user(
        email="demo-ngo@secondlife.local",
        password_hash=auth.hash_password(partner_pw),
        role="partner",
        org_name="GreenHands Demo NGO",
        org_type="ngo",
        city="Bengaluru",
        verified=1,
    )

    with db.get_connection() as conn:
        listings_before = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    assert listings_before == 30

    # 2. Run --reset-passwords via CLI main() with auto-generated random password.
    exit_code = seed_market.main(["--reset-passwords"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Passwords reset: 6" in out
    assert "Listings created: 0" in out

    # Extract the printed one-time password and verify each demo email is listed.
    pw_line = next(line for line in out.splitlines() if "Shared demo citizen password" in line)
    new_password = pw_line.split(": ", 1)[1].strip()
    assert len(new_password) >= 12
    assert new_password.isalnum()
    assert new_password != old_password
    for citizen in seed_market.DEMO_CITIZENS:
        assert citizen["email"] in out

    for citizen in seed_market.DEMO_CITIZENS:
        row = db.get_user_by_email(citizen["email"])
        assert row is not None
        assert auth.verify_password(old_password, row["password_hash"]) is False
        assert auth.verify_password(new_password, row["password_hash"]) is True

    # Non-demo citizen and partner accounts must be untouched.
    non_demo_after = db.get_user(non_demo_user["id"])
    partner_after = db.get_user(partner_user["id"])
    assert non_demo_after is not None
    assert partner_after is not None
    assert non_demo_after["password_hash"] == non_demo_user["password_hash"]
    assert partner_after["password_hash"] == partner_user["password_hash"]
    assert auth.verify_password(non_demo_pw, non_demo_after["password_hash"]) is True
    assert auth.verify_password(partner_pw, partner_after["password_hash"]) is True

    # Listings count must be unchanged.
    with db.get_connection() as conn:
        listings_after = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    assert listings_after == listings_before

    # 3. Verify --password validation (reject <8 chars, accept >=8 chars).
    with pytest.raises(SystemExit) as exc_info:
        seed_market.main(["--reset-passwords", "--password", "short7"])
    assert exc_info.value.code == 2

    assert seed_market.main(["--reset-passwords", "--password", "CustomDemo123"]) == 0
    for citizen in seed_market.DEMO_CITIZENS:
        row = db.get_user_by_email(citizen["email"])
        assert row is not None
        assert auth.verify_password("CustomDemo123", row["password_hash"]) is True
        assert auth.verify_password(new_password, row["password_hash"]) is False
