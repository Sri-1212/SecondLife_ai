"""Tests for Prompt 21: listings, offers, server-side auth/privacy/state rules."""

from fastapi.testclient import TestClient
import pytest

from app import auth, db, main
from app.agents import hazard
from app.config import settings
from app.schemas import ConditionReport


@pytest.fixture(autouse=True)
def isolated_listings_env(tmp_path, monkeypatch):
    """Isolate SQLite DB, JWT secret, and rate limiter for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "listings_test.db")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-listings-jwt-secret-key-32bytes-minimum")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def _make_citizen(email: str, city: str = "Bengaluru") -> tuple[dict, str]:
    user = db.create_user(
        email=email,
        password_hash=auth.hash_password("password123"),
        role="citizen",
        city=city,
        verified=1,
    )
    return user, auth.create_token(user)


def _make_partner(
    email: str,
    org_type: str,
    city: str = "Bengaluru",
    verified: bool = True,
    org_name: str = "Demo Partner Org",
) -> tuple[dict, str]:
    user = db.create_user(
        email=email,
        password_hash=auth.hash_password("password123"),
        role="partner",
        org_name=org_name,
        org_type=org_type,
        city=city,
        verified=1 if verified else 0,
    )
    return user, auth.create_token(user)


def _insert_safe_chair(item_id: str = "item-chair-1", user_id: str | None = None) -> None:
    report = ConditionReport(
        object="wooden chair",
        category="furniture",
        materials=["wood"],
        damage_score=0.2,
    )
    hz = hazard.check_condition(report)
    db.insert_item(
        item_id=item_id,
        session_id="sess-1",
        image_path="uploads/chair.jpg",
        condition_json=report.model_dump_json(),
        hazard_json=hz.model_dump_json(),
        user_id=user_id,
    )


def _insert_blocked_power_bank(item_id: str = "item-pb-1", user_id: str | None = None) -> None:
    report = ConditionReport(
        object="power bank",
        category="electronics",
        materials=["lithium battery", "plastic"],
        damage_score=0.7,
        hazard_hints=["swollen battery"],
    )
    hz = hazard.check_condition(report)
    assert hz.level == "block"
    db.insert_item(
        item_id=item_id,
        session_id="sess-1",
        image_path="uploads/pb.jpg",
        condition_json=report.model_dump_json(),
        hazard_json=hz.model_dump_json(),
        user_id=user_id,
    )


def test_full_happy_path_listing_offers_accept_reject_complete():
    citizen, citizen_tok = _make_citizen("alice@example.com", city="Bengaluru")
    _b1, buyer1_tok = _make_partner("buyer1@demo.local", "buyer", city="bengaluru", org_name="Buyer One")
    _b2, buyer2_tok = _make_partner("buyer2@demo.local", "buyer", city="Bengaluru", org_name="Buyer Two")
    _insert_safe_chair("chair-happy", user_id=None)

    with TestClient(main.app) as client:
        # 1. Citizen creates a sell listing; unowned item gets attached to citizen.
        res_create = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "chair-happy",
                "path": "sell",
                "title": "Sturdy Wooden Chair",
                "description": "Minor wear, solid joints.",
                "city": "Bengaluru",
                "price_expected_inr": 750,
            },
        )
        assert res_create.status_code == 201
        listing = res_create.json()
        listing_id = listing["id"]
        assert listing["status"] == "open"
        assert listing["co2e_saved_kg"] > 0
        assert db.get_item("chair-happy")["user_id"] == citizen["id"]

        # 2. Citizen sees it in /api/listings/mine.
        mine = client.get("/api/listings/mine", headers={"Authorization": f"Bearer {citizen_tok}"})
        assert mine.status_code == 200
        assert len(mine.json()) == 1
        assert mine.json()[0]["offers_count"] == 0

        # 3. Verified buyer in matching city (case-insensitive) sees privacy-stripped listing.
        feed = client.get("/api/listings", headers={"Authorization": f"Bearer {buyer1_tok}"})
        assert feed.status_code == 200
        assert len(feed.json()) == 1
        p_item = feed.json()[0]
        assert p_item["id"] == listing_id
        assert p_item["category"] == "furniture"
        assert p_item["condition"] == "good"
        assert "user_id" not in p_item
        assert "email" not in p_item
        assert "name" not in p_item
        assert "alice@example.com" not in feed.text

        # 4. Two buyers submit offers with contact_note.
        o1 = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {buyer1_tok}"},
            json={"message": "Can pick up tomorrow", "offer_price_inr": 700, "contact_note": "Call 9999900001"},
        )
        assert o1.status_code == 201
        offer1_id = o1.json()["id"]

        o2 = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {buyer2_tok}"},
            json={"message": "Interested this weekend", "offer_price_inr": 650, "contact_note": "Call 9999900002"},
        )
        assert o2.status_code == 201
        offer2_id = o2.json()["id"]

        # 5. Citizen views offers: contact_note MUST be null while pending.
        offers_res = client.get(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {citizen_tok}"},
        )
        assert offers_res.status_code == 200
        offers_list = offers_res.json()
        assert len(offers_list) == 2
        assert all(o["contact_note"] is None for o in offers_list)

        # 6. Citizen accepts offer1 -> contact_note revealed, offer2 auto-rejected, listing claimed.
        acc = client.post(
            f"/api/offers/{offer1_id}/accept",
            headers={"Authorization": f"Bearer {citizen_tok}"},
        )
        assert acc.status_code == 200
        assert acc.json()["status"] == "accepted"
        assert acc.json()["contact_note"] == "Call 9999900001"

        after_offers = client.get(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {citizen_tok}"},
        ).json()
        by_id = {o["id"]: o for o in after_offers}
        assert by_id[offer1_id]["status"] == "accepted"
        assert by_id[offer1_id]["contact_note"] == "Call 9999900001"
        assert by_id[offer2_id]["status"] == "rejected"
        assert by_id[offer2_id]["contact_note"] is None

        # 7. Claimed listing disappears from partner open feed.
        feed_after = client.get("/api/listings", headers={"Authorization": f"Bearer {buyer1_tok}"})
        assert feed_after.status_code == 200
        assert feed_after.json() == []

        # 8. Partner sees status in /api/offers/mine.
        p_offers = client.get("/api/offers/mine", headers={"Authorization": f"Bearer {buyer1_tok}"})
        assert p_offers.status_code == 200
        assert p_offers.json()[0]["status"] == "accepted"
        assert p_offers.json()[0]["listing_status"] == "claimed"

        # 9. Citizen marks claimed listing completed.
        comp = client.post(
            f"/api/listings/{listing_id}/complete",
            headers={"Authorization": f"Bearer {citizen_tok}"},
        )
        assert comp.status_code == 200
        assert comp.json()["status"] == "completed"


def test_hazard_block_refuses_donate_and_sell_allows_recycle():
    _c, citizen_tok = _make_citizen("citizen-hz@example.com")
    _r, recycler_tok = _make_partner("recycler@demo.local", "recycler", city="Bengaluru")
    _insert_blocked_power_bank("pb-block")

    with TestClient(main.app) as client:
        for forbidden_path in ("donate", "sell"):
            res = client.post(
                "/api/listings",
                headers={"Authorization": f"Bearer {citizen_tok}"},
                json={
                    "item_id": "pb-block",
                    "path": forbidden_path,
                    "title": "Old Power Bank",
                    "description": "Swollen battery",
                    "city": "Bengaluru",
                },
            )
            assert res.status_code == 400

        ok = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "pb-block",
                "path": "recycle",
                "title": "Swollen Power Bank for E-waste",
                "description": "Safe e-waste disposal needed",
                "city": "Bengaluru",
            },
        )
        assert ok.status_code == 201
        assert ok.json()["path"] == "recycle"

        rec_feed = client.get("/api/listings", headers={"Authorization": f"Bearer {recycler_tok}"})
        assert rec_feed.status_code == 200
        assert len(rec_feed.json()) == 1


def test_wrong_city_and_wrong_org_type_visibility():
    _c, citizen_tok = _make_citizen("city@example.com", city="Mysuru")
    _b_blr, buyer_blr_tok = _make_partner("blr@demo.local", "buyer", city="Bengaluru")
    _ngo_mys, ngo_mys_tok = _make_partner("ngo-mys@demo.local", "ngo", city="Mysuru")
    _insert_safe_chair("chair-mys")

    with TestClient(main.app) as client:
        created = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "chair-mys",
                "path": "sell",
                "title": "Chair in Mysuru",
                "description": "Good condition",
                "city": "Mysuru",
                "price_expected_inr": 500,
            },
        )
        assert created.status_code == 201
        listing_id = created.json()["id"]

        # Bengaluru buyer cannot see Mysuru listing by default.
        assert client.get("/api/listings", headers={"Authorization": f"Bearer {buyer_blr_tok}"}).json() == []
        # With ?city=mysuru (case-insensitive), Bengaluru buyer can see it.
        filtered = client.get("/api/listings?city=mysuru", headers={"Authorization": f"Bearer {buyer_blr_tok}"})
        assert len(filtered.json()) == 1

        # Mysuru NGO cannot see a 'sell' listing or send an offer on it.
        assert client.get("/api/listings", headers={"Authorization": f"Bearer {ngo_mys_tok}"}).json() == []
        bad_offer = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {ngo_mys_tok}"},
            json={"message": "We are an NGO"},
        )
        assert bad_offer.status_code == 403


def test_unverified_partner_gets_403():
    _c, citizen_tok = _make_citizen("owner@example.com")
    _p, unverified_tok = _make_partner("unverified@demo.local", "buyer", verified=False)
    _insert_safe_chair("chair-unv")

    with TestClient(main.app) as client:
        listing_id = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "chair-unv",
                "path": "sell",
                "title": "Chair",
                "city": "Bengaluru",
            },
        ).json()["id"]

        r_feed = client.get("/api/listings", headers={"Authorization": f"Bearer {unverified_tok}"})
        assert r_feed.status_code == 403
        assert "verification" in r_feed.json()["detail"].lower()

        r_offer = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {unverified_tok}"},
            json={"message": "Hello"},
        )
        assert r_offer.status_code == 403

        r_mine = client.get("/api/offers/mine", headers={"Authorization": f"Bearer {unverified_tok}"})
        assert r_mine.status_code == 403

        r_detail = client.get(f"/api/listings/{listing_id}", headers={"Authorization": f"Bearer {unverified_tok}"})
        assert r_detail.status_code == 403


def test_duplicate_pending_offer_returns_409():
    _c, citizen_tok = _make_citizen("dup@example.com")
    _p, ngo_tok = _make_partner("ngo-dup@demo.local", "ngo", city="Bengaluru")
    _insert_safe_chair("chair-dup")

    with TestClient(main.app) as client:
        listing_id = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "chair-dup",
                "path": "donate",
                "title": "Free Chair",
                "city": "Bengaluru",
            },
        ).json()["id"]

        first = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {ngo_tok}"},
            json={"message": "We can collect it"},
        )
        assert first.status_code == 201

        second = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {ngo_tok}"},
            json={"message": "Duplicate pending offer"},
        )
        assert second.status_code == 409


def test_ownership_privacy_and_invalid_state_transitions():
    alice, alice_tok = _make_citizen("alice2@example.com")
    _bob, bob_tok = _make_citizen("bob2@example.com")
    _p, buyer_tok = _make_partner("buyer-state@demo.local", "buyer", city="Bengaluru")
    _insert_safe_chair("chair-owned", user_id=alice["id"])

    with TestClient(main.app) as client:
        # Partner cannot create listings.
        p_create = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={"item_id": "chair-owned", "path": "sell", "title": "No", "city": "Bengaluru"},
        )
        assert p_create.status_code == 403

        # Other citizen cannot create a listing for Alice's item.
        bob_create = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {bob_tok}"},
            json={"item_id": "chair-owned", "path": "sell", "title": "Stolen", "city": "Bengaluru"},
        )
        assert bob_create.status_code == 403

        # Alice creates listing.
        listing_id = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {alice_tok}"},
            json={"item_id": "chair-owned", "path": "sell", "title": "Alice Chair", "city": "Bengaluru"},
        ).json()["id"]

        # Cannot complete an open listing -> 409.
        comp_open = client.post(
            f"/api/listings/{listing_id}/complete",
            headers={"Authorization": f"Bearer {alice_tok}"},
        )
        assert comp_open.status_code == 409

        # Partner sends offer.
        offer_id = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={"message": "Offer 1", "contact_note": "9999911111"},
        ).json()["id"]

        # Other citizen Bob cannot view offers, accept, reject, or complete Alice's listing.
        assert client.get(f"/api/listings/{listing_id}/offers", headers={"Authorization": f"Bearer {bob_tok}"}).status_code == 403
        assert client.post(f"/api/offers/{offer_id}/accept", headers={"Authorization": f"Bearer {bob_tok}"}).status_code == 403
        assert client.post(f"/api/offers/{offer_id}/reject", headers={"Authorization": f"Bearer {bob_tok}"}).status_code == 403
        assert client.post(f"/api/listings/{listing_id}/complete", headers={"Authorization": f"Bearer {bob_tok}"}).status_code == 403

        # Alice rejects offer -> rejecting or accepting again returns 409.
        rej = client.post(
            f"/api/offers/{offer_id}/reject",
            headers={"Authorization": f"Bearer {alice_tok}"},
        )
        assert rej.status_code == 200
        assert rej.json()["status"] == "rejected"
        assert rej.json()["contact_note"] is None

        assert client.post(
            f"/api/offers/{offer_id}/accept",
            headers={"Authorization": f"Bearer {alice_tok}"},
        ).status_code == 409
        assert client.post(
            f"/api/offers/{offer_id}/reject",
            headers={"Authorization": f"Bearer {alice_tok}"},
        ).status_code == 409


def test_text_length_sanitisation_enforced_on_server():
    _c, citizen_tok = _make_citizen("len@example.com")
    _p, buyer_tok = _make_partner("buyer-len@demo.local", "buyer", city="Bengaluru")
    _insert_safe_chair("chair-len")

    with TestClient(main.app) as client:
        # title > 100 rejected
        bad_title = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "chair-len",
                "path": "sell",
                "title": "x" * 101,
                "city": "Bengaluru",
            },
        )
        assert bad_title.status_code == 422

        # description > 1000 rejected
        bad_desc = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "chair-len",
                "path": "sell",
                "title": "Valid Title",
                "description": "d" * 1001,
                "city": "Bengaluru",
            },
        )
        assert bad_desc.status_code == 422

        # Valid listing
        listing_id = client.post(
            "/api/listings",
            headers={"Authorization": f"Bearer {citizen_tok}"},
            json={
                "item_id": "chair-len",
                "path": "sell",
                "title": "  Valid Title  ",
                "city": "Bengaluru",
            },
        ).json()["id"]

        # message > 500 rejected
        bad_msg = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={"message": "m" * 501, "contact_note": "ok"},
        )
        assert bad_msg.status_code == 422

        # contact_note > 200 rejected
        bad_note = client.post(
            f"/api/listings/{listing_id}/offers",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={"message": "ok", "contact_note": "c" * 201},
        )
        assert bad_note.status_code == 422


def test_create_listing_for_all_paths_with_frontend_payload():
    citizen, citizen_tok = _make_citizen("seller@example.com", city="Bengaluru")
    _insert_safe_chair("chair-sell", user_id=citizen["id"])
    _insert_safe_chair("chair-donate", user_id=citizen["id"])
    _insert_safe_chair("chair-recycle", user_id=citizen["id"])

    headers = {"Authorization": f"Bearer {citizen_tok}"}
    with TestClient(main.app) as client:
        # Sell with numeric price
        res_sell = client.post(
            "/api/listings",
            headers=headers,
            json={
                "item_id": "chair-sell",
                "path": "sell",
                "title": "Good Wooden Chair for Reuse",
                "description": "Pre-owned wooden chair in good condition.",
                "city": "Bengaluru",
                "price_expected_inr": 650,
            },
        )
        assert res_sell.status_code == 201
        sell_body = res_sell.json()
        assert sell_body["path"] == "sell"
        assert sell_body["city"] == "Bengaluru"
        assert sell_body["price_expected_inr"] == 650

        # Sell with empty/null price
        res_sell_no_price = client.post(
            "/api/listings",
            headers=headers,
            json={
                "item_id": "chair-sell",
                "path": "sell",
                "title": "Wooden Chair (Open to Offers)",
                "description": "Clean wooden chair ready for pickup.",
                "city": "Bengaluru",
                "price_expected_inr": None,
            },
        )
        assert res_sell_no_price.status_code == 201
        assert res_sell_no_price.json()["price_expected_inr"] is None

        # Donate without price
        res_donate = client.post(
            "/api/listings",
            headers=headers,
            json={
                "item_id": "chair-donate",
                "path": "donate",
                "title": "Wooden chair available for donation",
                "description": "Clean wooden chair in usable condition.",
                "city": "Bengaluru",
            },
        )
        assert res_donate.status_code == 201
        donate_body = res_donate.json()
        assert donate_body["path"] == "donate"
        assert donate_body["city"] == "Bengaluru"
        assert donate_body["price_expected_inr"] is None

        # Recycle without price
        res_recycle = client.post(
            "/api/listings",
            headers=headers,
            json={
                "item_id": "chair-recycle",
                "path": "recycle",
                "title": "Wooden chair for dry waste recycling",
                "description": "Prepared wooden chair ready for recycling pickup.",
                "city": "Bengaluru",
            },
        )
        assert res_recycle.status_code == 201
        recycle_body = res_recycle.json()
        assert recycle_body["path"] == "recycle"
        assert recycle_body["city"] == "Bengaluru"
        assert recycle_body["price_expected_inr"] is None

        # Missing or empty city -> 422 validation error
        missing_city = client.post(
            "/api/listings",
            headers=headers,
            json={
                "item_id": "chair-sell",
                "path": "sell",
                "title": "Chair missing city",
                "description": "Test description",
            },
        )
        assert missing_city.status_code == 422
        assert "city" in missing_city.json()["detail"].lower()
