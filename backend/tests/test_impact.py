"""Tests for Prompt 22: /api/impact, /api/history listings, isolation, and CORS settings."""

import io

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app import auth, db, main
from app.agents import hazard
from app.config import Settings, settings
from app.routers import api
from app.schemas import ConditionReport, Idea, Plan


@pytest.fixture(autouse=True)
def isolated_impact_env(tmp_path, monkeypatch):
    """Isolate DB, uploads dir, JWT secret, and rate limiter for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "impact_test.db")
    monkeypatch.setattr(api, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-impact-jwt-secret-key-32bytes-min")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (160, 120), color=(130, 90, 50)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_user(email: str, role: str = "citizen", **kwargs) -> tuple[dict, str]:
    user = db.create_user(
        email=email,
        password_hash=auth.hash_password("password123"),
        role=role,
        verified=kwargs.pop("verified", 1),
        **kwargs,
    )
    return user, auth.create_token(user)


def test_cors_origins_config_default_and_csv():
    default_cfg = Settings(_env_file=None)
    assert default_cfg.cors_origins_list == ["http://localhost:5173"]

    custom_cfg = Settings(
        _env_file=None,
        CORS_ORIGINS="http://localhost:5173, https://secondlife.example.com ",
    )
    assert custom_cfg.cors_origins_list == [
        "http://localhost:5173",
        "https://secondlife.example.com",
    ]


def test_impact_anonymous_session_and_empty_caller():
    report = ConditionReport(object="wooden crate", category="wood", materials=["pine wood"], damage_score=0.4)
    hz = hazard.check_condition(report)
    db.insert_item("item-anon-1", "anon-sess-1", "uploads/a.jpg", report.model_dump_json(), hz.model_dump_json())
    db.save_ideas("item-anon-1", [Idea(id="i1", title="Crate Bin", summary="Repair", ladder_level="repair")], [0.8])
    db.save_plan("plan-anon-1", "item-anon-1", "i1", Plan(idea_id="i1", co2e_saved_kg=2.5))

    with TestClient(main.app) as client:
        # No token and no session_id -> zeros, never leaks data
        empty = client.get("/api/impact")
        assert empty.status_code == 200
        assert empty.json() == {
            "plans_made": 0,
            "donated": 0,
            "sold": 0,
            "recycled": 0,
            "co2e_saved_kg_total": 0.0,
            "inr_value_total": 0.0,
        }

        # Matching anonymous session_id -> sees its plan impact
        sess = client.get("/api/impact", params={"session_id": "anon-sess-1"})
        assert sess.status_code == 200
        assert sess.json()["plans_made"] == 1
        assert sess.json()["co2e_saved_kg_total"] == 2.5


def test_impact_and_history_for_logged_in_user_and_isolation():
    alice, alice_tok = _make_user("alice@impact.test", city="Bengaluru")
    _bob, bob_tok = _make_user("bob@impact.test", city="Bengaluru")

    report = ConditionReport(object="wooden chair", category="furniture", materials=["wood"], damage_score=0.2)
    hz = hazard.check_condition(report)

    # Alice has 1 plan (3.0 kg CO2) + 3 completed listings (donate, sell, recycle) + 1 open listing (ignored in impact).
    db.insert_item("a-item-1", "s-a", "uploads/1.jpg", report.model_dump_json(), hz.model_dump_json(), user_id=alice["id"])
    db.save_ideas("a-item-1", [Idea(id="i1", title="Chair Fix", summary="Fix", ladder_level="repair")], [0.8])
    db.save_plan("a-plan-1", "a-item-1", "i1", Plan(idea_id="i1", co2e_saved_kg=3.0))

    l_donate = db.create_listing(alice["id"], "a-item-1", "donate", "Donate Chair", "", "Bengaluru", None, 2.0)
    l_sell = db.create_listing(alice["id"], "a-item-1", "sell", "Sell Chair", "", "Bengaluru", 850.0, 2.5)
    l_recycle = db.create_listing(alice["id"], "a-item-1", "recycle", "Recycle Scrap", "", "Bengaluru", None, 1.5)
    _l_open = db.create_listing(alice["id"], "a-item-1", "sell", "Open Sell", "", "Bengaluru", 500.0, 9.0)

    for lst in (l_donate, l_sell, l_recycle):
        db.complete_listing(lst["id"])

    with TestClient(main.app) as client:
        alice_imp = client.get("/api/impact", headers={"Authorization": f"Bearer {alice_tok}"})
        assert alice_imp.status_code == 200
        assert alice_imp.json() == {
            "plans_made": 1,
            "donated": 1,
            "sold": 1,
            "recycled": 1,
            "co2e_saved_kg_total": 9.0,  # 3.0 + 2.0 + 2.5 + 1.5 (excludes open listing)
            "inr_value_total": 850.0,    # only completed sell listing
        }

        # Bob cannot see Alice's impact or listings.
        bob_imp = client.get("/api/impact", headers={"Authorization": f"Bearer {bob_tok}"})
        assert bob_imp.status_code == 200
        assert bob_imp.json()["co2e_saved_kg_total"] == 0.0
        assert bob_imp.json()["sold"] == 0

        alice_hist = client.get("/api/history", headers={"Authorization": f"Bearer {alice_tok}"})
        assert alice_hist.status_code == 200
        hist_body = alice_hist.json()
        assert len(hist_body["items"]) == 1
        assert len(hist_body["listings"]) == 4
        assert "password_hash" not in alice_hist.text

        bob_hist = client.get("/api/history", headers={"Authorization": f"Bearer {bob_tok}"})
        assert bob_hist.status_code == 200
        assert bob_hist.json()["items"] == []
        assert bob_hist.json()["listings"] == []


def test_analyze_attaches_user_id_when_logged_in_and_works_anonymously():
    alice, alice_tok = _make_user("upload-alice@test.local")

    with TestClient(main.app) as client:
        # Anonymous upload still works
        anon_res = client.post(
            "/api/analyze",
            files={"image": ("crate.jpg", _make_jpeg_bytes(), "image/jpeg")},
            data={"session_id": "anon-up"},
        )
        assert anon_res.status_code == 200
        anon_item = db.get_item(anon_res.json()["item_id"])
        assert anon_item is not None
        assert anon_item["user_id"] is None

        # Logged-in upload attaches user_id
        auth_res = client.post(
            "/api/analyze",
            headers={"Authorization": f"Bearer {alice_tok}"},
            files={"image": ("crate2.jpg", _make_jpeg_bytes(), "image/jpeg")},
            data={"session_id": "alice-up"},
        )
        assert auth_res.status_code == 200
        alice_item = db.get_item(auth_res.json()["item_id"])
        assert alice_item is not None
        assert alice_item["user_id"] == alice["id"]
