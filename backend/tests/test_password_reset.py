"""Tests for change-password, forgot-password, reset-password, JWT invalidation, and rate limits."""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
import sqlite3

from fastapi.testclient import TestClient
import pytest

from app import auth, db, main
from app.config import settings


@pytest.fixture(autouse=True)
def isolated_reset_env(tmp_path, monkeypatch):
    """Isolate SQLite DB, JWT secret, SMTP config, and rate limiter per test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "password_reset_test.db")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-reset-jwt-secret-32-bytes-minimum")
    monkeypatch.setattr(settings, "JWT_EXPIRE_HOURS", 24)
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:5173")
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_USER", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    monkeypatch.setattr(settings, "SMTP_FROM", "")
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def _register_user(client: TestClient, email: str, password: str = "InitialPass123") -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "role": "citizen", "city": "Bengaluru"},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


def _extract_token_from_logs(caplog_text: str) -> str:
    match = re.search(r"http://localhost:5173/reset-password\?token=([A-Za-z0-9_\-]+)", caplog_text)
    assert match is not None, f"Reset link not found in logs: {caplog_text!r}"
    return match.group(1)


def test_change_password_success_rejects_wrong_current_and_invalidates_old_jwt():
    with TestClient(main.app) as client:
        old_token = _register_user(client, "change@example.com", "OldPass123")

        # Wrong current password -> 400 (must not confuse with genuine 401)
        bad_res = client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {old_token}"},
            json={"current_password": "WrongPassword", "new_password": "NewPass123"},
        )
        assert bad_res.status_code == 400

        # Same password -> 400
        same_res = client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {old_token}"},
            json={"current_password": "OldPass123", "new_password": "OldPass123"},
        )
        assert same_res.status_code == 400

        # Valid change-password -> 200
        ok_res = client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {old_token}"},
            json={"current_password": "OldPass123", "new_password": "NewPass123"},
        )
        assert ok_res.status_code == 200
        fresh_token = ok_res.json().get("access_token")
        assert fresh_token

        # Old password no longer logs in
        old_login = client.post(
            "/api/auth/login",
            json={"email": "change@example.com", "password": "OldPass123"},
        )
        assert old_login.status_code == 401

        # New password logs in
        new_login = client.post(
            "/api/auth/login",
            json={"email": "change@example.com", "password": "NewPass123"},
        )
        assert new_login.status_code == 200

        # Old JWT issued before password_changed_at is rejected, fresh JWT still works
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"}).status_code == 401
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {fresh_token}"}).status_code == 200


def test_forgot_and_reset_password_flow_single_use_and_old_jwt_rejected(caplog):
    with TestClient(main.app) as client:
        old_token = _register_user(client, "reset@example.com", "StartPass123")

        with caplog.at_level(logging.INFO, logger="secondlife.auth"):
            known_res = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
            unknown_res = client.post("/api/auth/forgot-password", json={"email": "missing@example.com"})

        assert known_res.status_code == 200
        assert unknown_res.status_code == 200
        assert known_res.json() == unknown_res.json()
        assert known_res.json()["message"] == "If that account exists, a reset link has been created"

        raw_token = _extract_token_from_logs(caplog.text)
        # Token must never appear in the HTTP response.
        assert raw_token not in known_res.text

        # Only sha256 hash is stored in password_resets.
        expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        with sqlite3.connect(db.DB_PATH) as conn:
            row = conn.execute("SELECT token_hash FROM password_resets").fetchone()
        assert row is not None
        assert row[0] == expected_hash
        assert raw_token not in row[0]

        # Reset works once
        reset_res = client.post(
            "/api/auth/reset-password",
            json={"token": raw_token, "new_password": "ResetPass456"},
        )
        assert reset_res.status_code == 200

        # Second use of same token fails with 400
        reuse_res = client.post(
            "/api/auth/reset-password",
            json={"token": raw_token, "new_password": "AnotherPass789"},
        )
        assert reuse_res.status_code == 400

        # Old JWT issued before reset is rejected
        me_old = client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"})
        assert me_old.status_code == 401

        # New password logs in and gives working JWT
        login_res = client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "ResetPass456"},
        )
        assert login_res.status_code == 200
        new_jwt = login_res.json()["access_token"]
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_jwt}"}).status_code == 200


def test_expired_and_superseded_reset_tokens_fail(caplog):
    with TestClient(main.app) as client:
        _register_user(client, "expire@example.com", "StartPass123")

        with caplog.at_level(logging.INFO, logger="secondlife.auth"):
            assert client.post("/api/auth/forgot-password", json={"email": "expire@example.com"}).status_code == 200
        first_token = _extract_token_from_logs(caplog.text)
        caplog.clear()

        # Requesting a second reset link invalidates the first unused token.
        with caplog.at_level(logging.INFO, logger="secondlife.auth"):
            assert client.post("/api/auth/forgot-password", json={"email": "expire@example.com"}).status_code == 200
        second_token = _extract_token_from_logs(caplog.text)
        assert second_token != first_token

        superseded_res = client.post(
            "/api/auth/reset-password",
            json={"token": first_token, "new_password": "UpdatedPass99"},
        )
        assert superseded_res.status_code == 400

        # Force-expire the second token in DB and verify it fails with 400.
        past_iso = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        second_hash = hashlib.sha256(second_token.encode("utf-8")).hexdigest()
        with sqlite3.connect(db.DB_PATH) as conn:
            conn.execute(
                "UPDATE password_resets SET expires_at = ? WHERE token_hash = ?",
                (past_iso, second_hash),
            )
            conn.commit()

        expired_res = client.post(
            "/api/auth/reset-password",
            json={"token": second_token, "new_password": "UpdatedPass99"},
        )
        assert expired_res.status_code == 400


def test_forgot_and_reset_password_rate_limited_to_5_per_min_per_ip():
    with TestClient(main.app) as client:
        for _ in range(5):
            res = client.post(
                "/api/auth/forgot-password",
                json={"email": "rl@example.com"},
                headers={"X-Forwarded-For": "10.20.30.40"},
            )
            assert res.status_code == 200

        blocked = client.post(
            "/api/auth/reset-password",
            json={"token": "bad-token", "new_password": "Password123"},
            headers={"X-Forwarded-For": "10.20.30.40"},
        )
        assert blocked.status_code == 429
        assert "5 requests/min" in blocked.json()["detail"]

        # Different IP is unaffected
        other = client.post(
            "/api/auth/forgot-password",
            json={"email": "rl@example.com"},
            headers={"X-Forwarded-For": "10.20.30.41"},
        )
        assert other.status_code == 200


def test_init_db_migrates_legacy_users_table_with_password_changed_at(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy_users.db"
    monkeypatch.setattr(db, "DB_PATH", legacy_db)
    with sqlite3.connect(legacy_db) as conn:
        conn.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                org_name TEXT,
                org_type TEXT,
                city TEXT NOT NULL DEFAULT '',
                verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    db.init_db()
    with sqlite3.connect(legacy_db) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "password_changed_at" in cols
    assert "password_resets" in tables
