"""End-to-end Phase 2 flow test in MOCK_LLM mode."""

import io

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app import db, main
from app.config import settings
from app.routers import api
from scripts import seed_partners


@pytest.fixture(autouse=True)
def isolated_e2e_env(tmp_path, monkeypatch):
    """Run E2E test in MOCK_LLM=true mode with isolated SQLite DB and uploads dir."""
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-phase2-e2e-jwt-secret-key-32bytes")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "e2e.db")
    monkeypatch.setattr(api, "UPLOADS_DIR", tmp_path / "uploads")
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (240, 180), color=(140, 95, 60)).save(buf, format="JPEG")
    return buf.getvalue()


def test_phase2_end_to_end_flow_in_mock_mode():
    demo_password = seed_partners.seed_demo_partners()

    with TestClient(main.app) as client:
        # 1. Register citizen
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "citizen-e2e@example.com",
                "password": "password123",
                "role": "citizen",
                "city": "Bengaluru",
            },
        )
        assert reg.status_code == 201
        citizen_token = reg.json()["access_token"]
        citizen_headers = {"Authorization": f"Bearer {citizen_token}"}

        # 2. Analyze item (MOCK_LLM=true) as logged-in citizen
        analyze = client.post(
            "/api/analyze",
            headers=citizen_headers,
            files={"image": ("crate.jpg", _make_jpeg_bytes(), "image/jpeg")},
            data={"session_id": "e2e-sess"},
        )
        assert analyze.status_code == 200
        item_id = analyze.json()["item_id"]
        assert db.get_item(item_id)["user_id"] == reg.json()["user"]["id"]

        # 3. Advise circular paths
        advise = client.post(
            "/api/paths/advise",
            headers=citizen_headers,
            json={"item_id": item_id, "goal": "money", "city": "Bengaluru"},
        )
        assert advise.status_code == 200
        advise_body = advise.json()
        assert advise_body["safe_mode"] is False
        assert len(advise_body["paths"]) == 4

        # 4. Create a sell listing using suggested copy
        listing_res = client.post(
            "/api/listings",
            headers=citizen_headers,
            json={
                "item_id": item_id,
                "path": "sell",
                "title": advise_body["suggested_title"] or "Wooden Crate",
                "description": advise_body["suggested_description"] or "Reusable wooden crate.",
                "city": "Bengaluru",
                "price_expected_inr": 400,
            },
        )
        assert listing_res.status_code == 201
        listing_id = listing_res.json()["id"]

        # 5. Demo buyer logs in, sees listing, and sends an offer
        buyer_login = client.post(
            "/api/auth/login",
            json={"email": "demo-buyer@secondlife.local", "password": demo_password},
        )
        assert buyer_login.status_code == 200
        buyer_headers = {"Authorization": f"Bearer {buyer_login.json()['access_token']}"}

        partner_feed = client.get("/api/listings", headers=buyer_headers)
        assert partner_feed.status_code == 200
        assert len(partner_feed.json()) == 1
        assert "user_id" not in partner_feed.json()[0]

        offer_res = client.post(
            f"/api/listings/{listing_id}/offers",
            headers=buyer_headers,
            json={
                "message": "We can pick this up this afternoon.",
                "offer_price_inr": 380,
                "contact_note": "Call +91-90000-00001",
            },
        )
        assert offer_res.status_code == 201
        offer_id = offer_res.json()["id"]

        # 6. Citizen inspects offer (contact_note hidden), accepts it (contact_note revealed), and completes listing
        offers_before = client.get(f"/api/listings/{listing_id}/offers", headers=citizen_headers)
        assert offers_before.status_code == 200
        assert offers_before.json()[0]["contact_note"] is None

        accept = client.post(f"/api/offers/{offer_id}/accept", headers=citizen_headers)
        assert accept.status_code == 200
        assert accept.json()["contact_note"] == "Call +91-90000-00001"

        complete = client.post(f"/api/listings/{listing_id}/complete", headers=citizen_headers)
        assert complete.status_code == 200
        assert complete.json()["status"] == "completed"

        # 7. Impact increments and history includes the completed listing
        impact = client.get("/api/impact", headers=citizen_headers)
        assert impact.status_code == 200
        imp = impact.json()
        assert imp["sold"] == 1
        assert imp["co2e_saved_kg_total"] > 0
        assert imp["inr_value_total"] == 400.0

        history = client.get("/api/history", headers=citizen_headers)
        assert history.status_code == 200
        assert len(history.json()["listings"]) == 1
        assert history.json()["listings"][0]["status"] == "completed"
