"""Tests for Prompt 19: JWT auth, PBKDF2 hashing, DB user helpers, rate limiting, and scripts."""

import logging
import sqlite3

from fastapi import Depends, HTTPException
from fastapi.testclient import TestClient
import pytest

from app import auth, db, main
from app.config import Settings, settings
from scripts import seed_partners, verify_partner


@pytest.fixture(autouse=True)
def isolated_auth_env(tmp_path, monkeypatch):
    """Isolate SQLite DB, JWT secret, and rate-limiter state for each test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "auth_test.db")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-key-for-pytest-only")
    monkeypatch.setattr(settings, "JWT_EXPIRE_HOURS", 24)
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def test_missing_jwt_secret_generates_random_and_logs_warning(caplog):
    with caplog.at_level(logging.WARNING, logger="secondlife.config"):
        cfg = Settings(_env_file=None, JWT_SECRET="")
    assert len(cfg.JWT_SECRET) >= 20
    assert cfg.JWT_EXPIRE_HOURS == 24
    assert "tokens will reset" in caplog.text.lower()


def test_db_migrates_legacy_items_table_with_user_id(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy.db"
    with sqlite3.connect(legacy_db) as conn:
        conn.execute(
            """
            CREATE TABLE items (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                image_path TEXT NOT NULL,
                condition_json TEXT NOT NULL,
                hazard_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

    monkeypatch.setattr(db, "DB_PATH", legacy_db)
    db.init_db()

    with sqlite3.connect(legacy_db) as conn:
        item_cols = {row[1] for row in conn.execute("PRAGMA table_info(items)").fetchall()}
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

    assert "user_id" in item_cols
    assert {"users", "listings", "offers"}.issubset(tables)


def test_password_hash_is_pbkdf2_salt_hash_and_not_plain():
    plain = "StrongPass123"
    stored = auth.hash_password(plain)
    assert stored != plain
    assert plain not in stored
    assert "$" in stored
    salt, hex_hash = stored.split("$", 1)
    assert len(salt) == 32
    assert len(hex_hash) == 64
    assert auth.verify_password(plain, stored) is True
    assert auth.verify_password("WrongPass123", stored) is False
    # Random salts mean two hashes of the same password differ.
    assert auth.hash_password(plain) != stored


def test_register_login_me_and_no_password_hash_leaked():
    with TestClient(main.app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "Citizen@Example.com",
                "password": "password123",
                "role": "citizen",
                "city": "Bengaluru",
            },
        )
        assert reg.status_code == 201
        reg_body = reg.json()
        assert reg_body["token_type"] == "bearer"
        assert reg_body["access_token"]
        assert reg_body["user"]["email"] == "citizen@example.com"
        assert reg_body["user"]["role"] == "citizen"
        assert reg_body["user"]["city"] == "Bengaluru"
        assert "password_hash" not in reg_body["user"]
        assert "password_hash" not in reg.text

        # DB row must store a salted PBKDF2 hash, never the plain password.
        stored_row = db.get_user_by_email("citizen@example.com")
        assert stored_row is not None
        assert stored_row["password_hash"] != "password123"
        assert "$" in stored_row["password_hash"]

        # Login with the same credentials.
        login = client.post(
            "/api/auth/login",
            json={"email": "citizen@example.com", "password": "password123"},
        )
        assert login.status_code == 200
        login_body = login.json()
        token = login_body["access_token"]
        assert "password_hash" not in login_body["user"]

        # /me with valid Bearer token.
        me_ok = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_ok.status_code == 200
        assert me_ok.json()["email"] == "citizen@example.com"
        assert "password_hash" not in me_ok.json()


def test_register_login_me_with_returned_access_token():
    with TestClient(main.app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "roundtrip@example.com",
                "password": "password123",
                "role": "citizen",
                "city": "Bengaluru",
            },
        )
        assert reg.status_code == 201

        login = client.post(
            "/api/auth/login",
            json={"email": "roundtrip@example.com", "password": "password123"},
        )
        assert login.status_code == 200
        login_data = login.json()
        assert login_data["token_type"] == "bearer"
        token = login_data["access_token"]
        assert isinstance(token, str) and len(token) > 0

        me = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me.status_code == 200
        assert me.json()["email"] == "roundtrip@example.com"


def test_duplicate_email_returns_409():
    payload = {
        "email": "dup@example.com",
        "password": "password123",
        "role": "citizen",
    }
    with TestClient(main.app) as client:
        first = client.post("/api/auth/register", json=payload)
        assert first.status_code == 201

        second = client.post(
            "/api/auth/register",
            json={**payload, "email": "DUP@example.com"},
        )
        assert second.status_code == 409


def test_wrong_password_and_unknown_user_return_generic_401():
    with TestClient(main.app) as client:
        client.post(
            "/api/auth/register",
            json={
                "email": "alice@example.com",
                "password": "correctpassword",
                "role": "citizen",
            },
        )
        bad_pw = client.post(
            "/api/auth/login",
            json={"email": "alice@example.com", "password": "wrongpassword"},
        )
        bad_email = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrongpassword"},
        )

    assert bad_pw.status_code == 401
    assert bad_email.status_code == 401
    assert bad_pw.json()["detail"] == bad_email.json()["detail"] == "Invalid email or password."


def test_me_without_token_returns_401():
    with TestClient(main.app) as client:
        res = client.get("/api/auth/me")
    assert res.status_code == 401


def test_expired_token_rejected():
    user = db.create_user(
        email="expired@example.com",
        password_hash=auth.hash_password("password123"),
        role="citizen",
        city="Bengaluru",
        verified=1,
    )
    expired_token = auth.create_token(user, expires_hours=-1.0)

    with TestClient(main.app) as client:
        res = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
    assert res.status_code == 401
    assert "expired" in res.json()["detail"].lower()


def test_partner_registration_unverified_and_dependencies():
    with TestClient(main.app) as client:
        # Missing partner org fields -> 422 validation error.
        invalid = client.post(
            "/api/auth/register",
            json={
                "email": "badpartner@example.com",
                "password": "password123",
                "role": "partner",
            },
        )
        assert invalid.status_code == 422

        reg = client.post(
            "/api/auth/register",
            json={
                "email": "ngo@example.com",
                "password": "password123",
                "role": "partner",
                "org_name": "Helping Hands Demo",
                "org_type": "ngo",
                "city": "Bengaluru",
            },
        )
        assert reg.status_code == 201
        body = reg.json()
        assert body["user"]["role"] == "partner"
        assert body["user"]["verified"] is False
        partner_token = body["access_token"]

        me = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {partner_token}"},
        )
        assert me.status_code == 200
        assert me.json()["verified"] is False

    # Unverified partner blocked by require_verified_partner and citizen-only check.
    partner_user = auth.sanitize_user(db.get_user_by_email("ngo@example.com"))
    with pytest.raises(HTTPException) as exc_partner:
        auth.require_verified_partner(partner_user)
    assert exc_partner.value.status_code == 403

    citizen_check = auth.require_role("citizen")
    with pytest.raises(HTTPException) as exc_role:
        citizen_check(partner_user)
    assert exc_role.value.status_code == 403

    # Verify via script helper, then require_verified_partner succeeds.
    ok, _msg = verify_partner.verify_partner_email("ngo@example.com")
    assert ok is True
    verified_partner = auth.sanitize_user(db.get_user_by_email("ngo@example.com"))
    assert auth.require_verified_partner(verified_partner)["verified"] is True

    # get_optional_user returns None when no credentials passed.
    assert auth.get_optional_user(None) is None


def test_register_validation_rules():
    with TestClient(main.app) as client:
        bad_email = client.post(
            "/api/auth/register",
            json={"email": "not-an-email", "password": "password123", "role": "citizen"},
        )
        assert bad_email.status_code == 422

        short_pw = client.post(
            "/api/auth/register",
            json={"email": "ok@example.com", "password": "short", "role": "citizen"},
        )
        assert short_pw.status_code == 422

        bad_role = client.post(
            "/api/auth/register",
            json={"email": "ok@example.com", "password": "password123", "role": "admin"},
        )
        assert bad_role.status_code == 422


def test_auth_rate_limit_10_requests_per_min_per_ip():
    with TestClient(main.app) as client:
        for _ in range(10):
            res = client.post(
                "/api/auth/login",
                json={"email": "nobody@example.com", "password": "wrongpassword"},
                headers={"X-Forwarded-For": "10.0.0.1"},
            )
            assert res.status_code == 401

        blocked = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrongpassword"},
            headers={"X-Forwarded-For": "10.0.0.1"},
        )
        assert blocked.status_code == 429
        assert "10 requests/min" in blocked.json()["detail"]

        # Different IP still gets through.
        other_ip = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrongpassword"},
            headers={"X-Forwarded-For": "10.0.0.2"},
        )
        assert other_ip.status_code == 401


def test_seed_partners_creates_verified_demo_accounts():
    password = seed_partners.seed_demo_partners()
    assert len(password) >= 10
    for entry in seed_partners.DEMO_PARTNERS:
        user = db.get_user_by_email(entry["email"])
        assert user is not None
        assert user["role"] == "partner"
        assert user["verified"] == 1
        assert auth.verify_password(password, user["password_hash"]) is True
