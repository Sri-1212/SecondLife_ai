"""Focused tests for Phase 3 reports, auto-hide, unhide script, image serving, and impact."""

import io
import sqlite3

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app import auth, db, main
from app.agents import hazard
from app.config import settings
from app.routers import api as api_router
from app.schemas import ConditionReport
from scripts import unhide_listing


@pytest.fixture(autouse=True)
def isolated_mod_env(tmp_path, monkeypatch):
    """Isolate DB, uploads dir, JWT secret, and rate limiter for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "mod_test.db")
    monkeypatch.setattr(api_router, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-mod-jwt-secret-key-32bytes-minimum")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(80, 140, 90)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_citizen(email: str, city: str = "Bengaluru") -> tuple[dict, str]:
    user = db.create_user(
        email=email,
        password_hash=auth.hash_password("password123"),
        role="citizen",
        city=city,
        verified=1,
    )
    return user, auth.create_token(user)


def _insert_item_with_image(
    item_id: str,
    user_id: str,
    *,
    write_file: bool = True,
    hazard_blocked: bool = False,
) -> None:
    report = ConditionReport(
        object="power bank" if hazard_blocked else "wooden chair",
        category="electronics" if hazard_blocked else "furniture",
        materials=["lithium battery"] if hazard_blocked else ["wood"],
        damage_score=0.7 if hazard_blocked else 0.2,
        hazard_hints=["swollen battery"] if hazard_blocked else [],
    )
    hz = hazard.check_condition(report)
    if write_file:
        api_router.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        (api_router.UPLOADS_DIR / f"{item_id}.jpg").write_bytes(_make_jpeg_bytes())

    db.insert_item(
        item_id=item_id,
        session_id="sess-mod",
        image_path=f"uploads/{item_id}.jpg",
        condition_json=report.model_dump_json(),
        hazard_json=hz.model_dump_json(),
        user_id=user_id,
    )


def test_reports_auto_hide_at_three_and_unhide_script_restores():
    seller, _ = _make_citizen("seller@example.com")
    _u1, t1 = _make_citizen("r1@example.com")
    _u2, t2 = _make_citizen("r2@example.com")
    _u3, t3 = _make_citizen("r3@example.com")

    _insert_item_with_image("item-rep-1", seller["id"])
    listing = db.create_listing(
        user_id=seller["id"],
        item_id="item-rep-1",
        path="sell",
        title="Reported Chair",
        description="Needs checking.",
        city="Bengaluru",
        price_expected_inr=500.0,
    )
    lid = listing["id"]

    with TestClient(main.app) as client:
        # Auth & validation
        assert client.post(f"/api/market/{lid}/report", json={"reason": "Spam"}).status_code == 401
        assert (
            client.post(
                f"/api/market/{lid}/report",
                headers={"Authorization": f"Bearer {t1}"},
                json={"reason": "   "},
            ).status_code
            == 422
        )

        # Report 1 -> visible
        r1 = client.post(
            f"/api/market/{lid}/report",
            headers={"Authorization": f"Bearer {t1}"},
            json={"reason": "Misleading title"},
        )
        assert r1.status_code == 200
        assert r1.json() == {"status": "reported", "hidden": False}

        # Duplicate report by same user -> 409
        dup = client.post(
            f"/api/market/{lid}/report",
            headers={"Authorization": f"Bearer {t1}"},
            json={"reason": "Duplicate"},
        )
        assert dup.status_code == 409

        # Report 2 -> still visible
        r2 = client.post(
            f"/api/market/{lid}/report",
            headers={"Authorization": f"Bearer {t2}"},
            json={"reason": "Spam"},
        )
        assert r2.status_code == 200
        assert r2.json()["hidden"] is False
        assert client.get(f"/api/market/{lid}").status_code == 200

        # Report 3 -> auto-hides listing
        r3 = client.post(
            f"/api/market/{lid}/report",
            headers={"Authorization": f"Bearer {t3}"},
            json={"reason": "Prohibited item"},
        )
        assert r3.status_code == 200
        assert r3.json() == {"status": "reported", "hidden": True}
        assert client.get(f"/api/market/{lid}").status_code == 404
        assert client.get("/api/market").json()["total"] == 0

    # Admin script restores visibility
    ok_missing, _ = unhide_listing.restore_listing("missing-id")
    assert ok_missing is False
    ok, _msg = unhide_listing.restore_listing(lid)
    assert ok is True

    with TestClient(main.app) as client:
        assert client.get(f"/api/market/{lid}").status_code == 200
        assert client.get("/api/market").json()["total"] == 1


def test_listing_image_access_rules_and_no_path_leak():
    owner, owner_tok = _make_citizen("owner@example.com")
    _other, other_tok = _make_citizen("other@example.com")

    _insert_item_with_image("img-sell", owner["id"])
    _insert_item_with_image("img-donate", owner["id"])
    _insert_item_with_image("img-hidden", owner["id"])
    _insert_item_with_image("img-hazard", owner["id"], hazard_blocked=True)
    _insert_item_with_image("img-missing-file", owner["id"], write_file=False)

    l_sell = db.create_listing(owner["id"], "img-sell", "sell", "Open Sell", "", "Bengaluru", 300.0)
    l_donate = db.create_listing(owner["id"], "img-donate", "donate", "Donate Item", "", "Bengaluru")
    l_hidden = db.create_listing(owner["id"], "img-hidden", "sell", "Hidden Sell", "", "Bengaluru", 300.0)
    l_missing = db.create_listing(owner["id"], "img-missing-file", "sell", "Missing File", "", "Bengaluru", 300.0)

    with sqlite3.connect(db.DB_PATH) as conn:
        conn.execute("UPDATE listings SET hidden = 1 WHERE id = ?", (l_hidden["id"],))
        conn.execute(
            """
            INSERT INTO listings (id, user_id, item_id, path, title, description, city, price_expected_inr, status)
            VALUES ('l-haz-img', ?, 'img-hazard', 'sell', 'Hazard Item', '', 'Bengaluru', 200.0, 'open')
            """,
            (owner["id"],),
        )

    with TestClient(main.app) as client:
        # Public open sell listing image -> 200
        res_open = client.get(f"/api/listings/{l_sell['id']}/image")
        assert res_open.status_code == 200
        assert res_open.headers["content-type"].startswith("image/")

        # Non-sell, hidden, and hazard-blocked -> 404 for public/other users
        assert client.get(f"/api/listings/{l_donate['id']}/image").status_code == 404
        assert client.get(f"/api/listings/{l_hidden['id']}/image").status_code == 404
        assert (
            client.get(
                f"/api/listings/{l_hidden['id']}/image",
                headers={"Authorization": f"Bearer {other_tok}"},
            ).status_code
            == 404
        )
        assert client.get("/api/listings/l-haz-img/image").status_code == 404

        # Owner can still view their own donate/hidden listing images
        assert (
            client.get(
                f"/api/listings/{l_donate['id']}/image",
                headers={"Authorization": f"Bearer {owner_tok}"},
            ).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/listings/{l_hidden['id']}/image",
                headers={"Authorization": f"Bearer {owner_tok}"},
            ).status_code
            == 200
        )

        # Missing file on disk -> 404 with no internal file path leaked
        res_missing = client.get(f"/api/listings/{l_missing['id']}/image")
        assert res_missing.status_code == 404
        assert "uploads" not in res_missing.text.lower()
        assert str(api_router.UPLOADS_DIR).lower() not in res_missing.text.lower()


def test_citizen_to_citizen_sale_increments_impact_sold():
    seller, seller_tok = _make_citizen("seller@impact.test")
    _buyer, buyer_tok = _make_citizen("buyer@impact.test")

    _insert_item_with_image("item-c2c", seller["id"])
    listing = db.create_listing(
        user_id=seller["id"],
        item_id="item-c2c",
        path="sell",
        title="Pine Chair",
        description="Good condition",
        city="Bengaluru",
        price_expected_inr=650.0,
        co2e_saved_kg=3.2,
    )

    with TestClient(main.app) as client:
        req = client.post(
            f"/api/market/{listing['id']}/buy-request",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={"message": "Will pick up today", "contact_note": "9999988888"},
        )
        assert req.status_code == 201
        offer_id = req.json()["id"]

        assert (
            client.post(
                f"/api/offers/{offer_id}/accept",
                headers={"Authorization": f"Bearer {seller_tok}"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/listings/{listing['id']}/complete",
                headers={"Authorization": f"Bearer {seller_tok}"},
            ).status_code
            == 200
        )

        imp = client.get("/api/impact", headers={"Authorization": f"Bearer {seller_tok}"})
        assert imp.status_code == 200
        assert imp.json()["sold"] == 1
        assert imp.json()["co2e_saved_kg_total"] == 3.2
        assert imp.json()["inr_value_total"] == 650.0
