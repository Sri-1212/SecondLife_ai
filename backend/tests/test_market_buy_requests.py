"""Focused tests for Phase 3 citizen-to-citizen Marketplace buy requests."""

from fastapi.testclient import TestClient
import pytest

from app import auth, db, main
from app.agents import hazard
from app.config import settings
from app.schemas import ConditionReport


@pytest.fixture(autouse=True)
def isolated_buy_request_env(tmp_path, monkeypatch):
    """Isolate SQLite DB, JWT secret, and rate limiter for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "buy_request_test.db")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-buy-req-jwt-secret-key-32bytes-min")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def _make_user(
    email: str,
    role: str = "citizen",
    city: str = "Bengaluru",
    org_type: str | None = None,
    verified: bool = True,
) -> tuple[dict, str]:
    user = db.create_user(
        email=email,
        password_hash=auth.hash_password("password123"),
        role=role,
        city=city,
        org_name="Demo Partner" if role == "partner" else None,
        org_type=org_type,
        verified=1 if verified else 0,
    )
    return user, auth.create_token(user)


def _create_sell_listing(seller_id: str, title: str = "Wooden Study Desk") -> dict:
    report = ConditionReport(
        object="wooden desk",
        category="furniture",
        materials=["wood"],
        damage_score=0.2,
    )
    hz = hazard.check_condition(report)
    db.insert_item(
        item_id=f"item-{seller_id[:8]}",
        session_id="sess-br",
        image_path="uploads/desk.jpg",
        condition_json=report.model_dump_json(),
        hazard_json=hz.model_dump_json(),
        user_id=seller_id,
    )
    return db.create_listing(
        user_id=seller_id,
        item_id=f"item-{seller_id[:8]}",
        path="sell",
        title=title,
        description="Solid wood desk in good shape.",
        city="Bengaluru",
        price_expected_inr=800.0,
    )


def test_buy_request_auth_self_and_duplicate_rules():
    seller, seller_tok = _make_user("alice.seller@example.com", role="citizen")
    buyer, buyer_tok = _make_user("bob.buyer@example.com", role="citizen")
    _partner, partner_tok = _make_user("partner@demo.local", role="partner", org_type="buyer")

    listing = _create_sell_listing(seller["id"])
    lid = listing["id"]

    with TestClient(main.app) as client:
        # Unauthenticated -> 401
        assert (
            client.post(
                f"/api/market/{lid}/buy-request",
                json={"message": "Interested", "contact_note": "Call me"},
            ).status_code
            == 401
        )

        # Partner role -> 403
        assert (
            client.post(
                f"/api/market/{lid}/buy-request",
                headers={"Authorization": f"Bearer {partner_tok}"},
                json={"message": "Interested", "contact_note": "Call me"},
            ).status_code
            == 403
        )

        # Seller on own listing -> 403
        assert (
            client.post(
                f"/api/market/{lid}/buy-request",
                headers={"Authorization": f"Bearer {seller_tok}"},
                json={"message": "Self buy", "contact_note": "Call me"},
            ).status_code
            == 403
        )

        # Validation: empty message or oversized contact_note -> 422
        assert (
            client.post(
                f"/api/market/{lid}/buy-request",
                headers={"Authorization": f"Bearer {buyer_tok}"},
                json={"message": "   ", "contact_note": "Call me"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/market/{lid}/buy-request",
                headers={"Authorization": f"Bearer {buyer_tok}"},
                json={"message": "Interested", "contact_note": "x" * 201},
            ).status_code
            == 422
        )

        # Valid first buy request -> 201
        first = client.post(
            f"/api/market/{lid}/buy-request",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={
                "message": "Can pick up this evening",
                "offer_price_inr": 750.0,
                "contact_note": "Phone: 9876543210",
            },
        )
        assert first.status_code == 201
        assert first.json()["status"] == "pending"

        # Duplicate buy request from same citizen -> 409
        dup = client.post(
            f"/api/market/{lid}/buy-request",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={"message": "Sending again", "contact_note": "Phone: 9876543210"},
        )
        assert dup.status_code == 409


def test_buy_request_privacy_accept_reject_complete_and_offers_mine():
    seller, seller_tok = _make_user("alice.seller@example.com", role="citizen")
    bob, bob_tok = _make_user("bob.verma@example.com", role="citizen")
    charlie, charlie_tok = _make_user("charlie.rao@example.com", role="citizen")
    dan, dan_tok = _make_user("dan.nair@example.com", role="citizen")

    listing = _create_sell_listing(seller["id"])
    lid = listing["id"]

    with TestClient(main.app) as client:
        r_bob = client.post(
            f"/api/market/{lid}/buy-request",
            headers={"Authorization": f"Bearer {bob_tok}"},
            json={
                "message": "I can collect at 5 PM",
                "offer_price_inr": 780.0,
                "contact_note": "Meet at Indiranagar metro, 9999900001",
            },
        )
        r_charlie = client.post(
            f"/api/market/{lid}/buy-request",
            headers={"Authorization": f"Bearer {charlie_tok}"},
            json={
                "message": "Available tomorrow",
                "offer_price_inr": 700.0,
                "contact_note": "Charlie 9999900002",
            },
        )
        r_dan = client.post(
            f"/api/market/{lid}/buy-request",
            headers={"Authorization": f"Bearer {dan_tok}"},
            json={
                "message": "Lowball offer",
                "offer_price_inr": 300.0,
                "contact_note": "Dan 9999900003",
            },
        )
        assert r_bob.status_code == 201
        assert r_charlie.status_code == 201
        assert r_dan.status_code == 201

        bob_offer_id = r_bob.json()["id"]
        charlie_offer_id = r_charlie.json()["id"]
        dan_offer_id = r_dan.json()["id"]

        # Seller views offers before acceptance: first name + message visible, contact_note hidden (None)
        offers_before = client.get(
            f"/api/listings/{lid}/offers",
            headers={"Authorization": f"Bearer {seller_tok}"},
        )
        assert offers_before.status_code == 200
        by_id = {o["id"]: o for o in offers_before.json()}
        assert by_id[bob_offer_id]["buyer_first_name"] == "Bob"
        assert by_id[bob_offer_id]["message"] == "I can collect at 5 PM"
        assert by_id[bob_offer_id]["contact_note"] is None
        assert "verma" not in str(by_id[bob_offer_id]).lower()
        assert "example.com" not in str(by_id[bob_offer_id]).lower()

        # Seller rejects Dan's request; contact_note remains hidden
        rej = client.post(
            f"/api/offers/{dan_offer_id}/reject",
            headers={"Authorization": f"Bearer {seller_tok}"},
        )
        assert rej.status_code == 200
        assert rej.json()["status"] == "rejected"
        assert rej.json()["contact_note"] is None

        # Seller accepts Bob's request; contact_note revealed and Charlie's auto-rejected
        acc = client.post(
            f"/api/offers/{bob_offer_id}/accept",
            headers={"Authorization": f"Bearer {seller_tok}"},
        )
        assert acc.status_code == 200
        assert acc.json()["status"] == "accepted"
        assert acc.json()["contact_note"] == "Meet at Indiranagar metro, 9999900001"
        assert acc.json()["buyer_first_name"] == "Bob"

        # Seller marks claimed listing as completed
        comp = client.post(
            f"/api/listings/{lid}/complete",
            headers={"Authorization": f"Bearer {seller_tok}"},
        )
        assert comp.status_code == 200
        assert comp.json()["status"] == "completed"

        # Citizens see their own buy requests and final statuses in GET /api/offers/mine
        bob_mine = client.get("/api/offers/mine", headers={"Authorization": f"Bearer {bob_tok}"})
        assert bob_mine.status_code == 200
        assert len(bob_mine.json()) == 1
        assert bob_mine.json()[0]["id"] == bob_offer_id
        assert bob_mine.json()[0]["status"] == "accepted"
        assert bob_mine.json()[0]["listing_status"] == "completed"

        charlie_mine = client.get(
            "/api/offers/mine",
            headers={"Authorization": f"Bearer {charlie_tok}"},
        )
        assert charlie_mine.status_code == 200
        assert charlie_mine.json()[0]["id"] == charlie_offer_id
        assert charlie_mine.json()[0]["status"] == "rejected"
