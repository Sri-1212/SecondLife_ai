"""Tests for backend/scripts/demo_setup.py using a temporary SQLite database."""

import getpass
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app import auth, db, main
from app.config import settings
from scripts import demo_setup
from scripts.seed_market import DEMO_CITIZENS
from scripts.seed_partners import DEMO_PARTNERS


@pytest.fixture
def isolated_demo_db(tmp_path, monkeypatch):
    """Isolate SQLite DB, JWT secret, and rate limiter for demo_setup tests."""
    tmp_db = tmp_path / "demo_setup_test.db"
    monkeypatch.setattr(db, "DB_PATH", tmp_db)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-demo-setup-secret-32bytes-minimum")
    main.reset_rate_limiter()
    yield tmp_db
    main.reset_rate_limiter()


def test_demo_setup_creates_resets_and_verifies_logins(
    isolated_demo_db: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    tmp_db = isolated_demo_db
    db.init_db()

    # Pre-create one unrelated citizen, one existing demo citizen with an old password,
    # and two open sell listings on that demo citizen.
    unrelated_pw = "UnrelatedPass123"
    unrelated = db.create_user(
        email="someone_else@example.com",
        password_hash=auth.hash_password(unrelated_pw),
        role="citizen",
        city="Bengaluru",
        verified=1,
    )
    asha_old_pw = "OldAshaPass123"
    asha = db.create_user(
        email="demo_asha@example.com",
        password_hash=auth.hash_password(asha_old_pw),
        role="citizen",
        city="Bengaluru",
        verified=1,
    )
    db.insert_item(
        item_id="item-demo-1",
        session_id="sess-demo-1",
        image_path="uploads/demo1.jpg",
        condition_json='{"object":"chair","category":"wood","materials":["wood"],"damage_score":0.2}',
        hazard_json='{"level":"none","matches":[],"messages":[],"guidance":[]}',
        user_id=asha["id"],
    )
    db.create_listing(
        user_id=asha["id"],
        item_id="item-demo-1",
        path="sell",
        title="Wooden Chair",
        description="Good wooden chair",
        city="Bengaluru",
        price_expected_inr=500.0,
    )

    # 1. Reject passwords shorter than 8 chars.
    with pytest.raises(SystemExit) as exc_info:
        demo_setup.main(["--password", "short7"])
    assert exc_info.value.code == 2

    # 2. Run via --password and check output, DB path, logins, and summary table.
    chosen_pw = "DemoSharedPass99"
    assert demo_setup.main(["--password", chosen_pw]) == 0
    out = capsys.readouterr().out

    assert str(tmp_db.resolve()) in out
    assert chosen_pw not in out

    expected_emails = [c["email"] for c in DEMO_CITIZENS] + [p["email"] for p in DEMO_PARTNERS]
    for email in expected_emails:
        assert f"OK {email}" in out
        assert email in out

    # Verify old password no longer works for pre-existing demo citizen, and new one works.
    asha_after = db.get_user_by_email("demo_asha@example.com")
    assert asha_after is not None
    assert auth.verify_password(asha_old_pw, asha_after["password_hash"]) is False
    assert auth.verify_password(chosen_pw, asha_after["password_hash"]) is True

    # Verify demo partners are verified.
    for partner in DEMO_PARTNERS:
        p_row = db.get_user_by_email(partner["email"])
        assert p_row is not None
        assert p_row["role"] == "partner"
        assert p_row["verified"] == 1

    # Verify unrelated user and listing count are untouched.
    unrelated_after = db.get_user(unrelated["id"])
    assert unrelated_after is not None
    assert unrelated_after["password_hash"] == unrelated["password_hash"]
    assert auth.verify_password(unrelated_pw, unrelated_after["password_hash"]) is True
    with db.get_connection() as conn:
        listing_count = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    assert listing_count == 1

    # Verify summary table shows Asha's open sell listing count of 1.
    asha_line = next(
        line for line in out.splitlines() if line.startswith("demo_asha@example.com")
    )
    assert asha_line.rstrip().endswith("1")

    # 3. Verify getpass fallback when --password is omitted.
    prompted_pw = "PromptedPass456"
    monkeypatch.setattr(getpass, "getpass", lambda _prompt="": prompted_pw)
    assert demo_setup.main([]) == 0
    out2 = capsys.readouterr().out
    assert prompted_pw not in out2
    with TestClient(main.app) as client:
        main.reset_rate_limiter()
        for email in expected_emails:
            res = client.post("/api/auth/login", json={"email": email, "password": prompted_pw})
            assert res.status_code == 200
            assert res.json().get("access_token")
