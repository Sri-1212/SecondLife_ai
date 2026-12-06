"""Focused tests for Phase 3 public Marketplace feed, search, filters, privacy, and fair-price labels."""

import sqlite3

from fastapi.testclient import TestClient
import pytest

from app import auth, db, main, paths
from app.agents import hazard
from app.config import settings
from app.schemas import ConditionReport


@pytest.fixture(autouse=True)
def isolated_market_env(tmp_path, monkeypatch):
    """Isolate SQLite DB, JWT secret, and rate limiter for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "market_test.db")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-market-jwt-secret-key-32bytes-minimum")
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


def _insert_item(
    item_id: str,
    user_id: str,
    obj: str = "wooden chair",
    category: str = "furniture",
    materials: list[str] | None = None,
    damage_score: float = 0.2,
    hazard_hints: list[str] | None = None,
) -> ConditionReport:
    report = ConditionReport(
        object=obj,
        category=category,
        materials=materials or ["wood"],
        damage_score=damage_score,
        hazard_hints=hazard_hints or [],
    )
    hz = hazard.check_condition(report)
    db.insert_item(
        item_id=item_id,
        session_id="sess-market",
        image_path=f"uploads/{item_id}.jpg",
        condition_json=report.model_dump_json(),
        hazard_json=hz.model_dump_json(),
        user_id=user_id,
    )
    return report


def test_market_feed_privacy_and_visibility_rules():
    alice, alice_tok = _make_citizen("alice.smith@example.com", city="Bengaluru")
    bob, bob_tok = _make_citizen("bob.jones@example.com", city="Bengaluru")

    _insert_item("item-sell-open", alice["id"], obj="oak chair", category="furniture", damage_score=0.15)
    _insert_item("item-donate", alice["id"], obj="cotton shirt", category="textile", damage_score=0.1)
    _insert_item("item-hidden", alice["id"], obj="study lamp", category="other", damage_score=0.2)
    _insert_item("item-claimed", alice["id"], obj="coffee table", category="furniture", damage_score=0.2)
    _insert_item(
        "item-hazard",
        alice["id"],
        obj="power bank",
        category="electronics",
        materials=["lithium battery", "plastic"],
        damage_score=0.7,
        hazard_hints=["swollen battery"],
    )
    _insert_item("item-bob", bob["id"], obj="glass jar", category="glassware", damage_score=0.2)

    l_open = db.create_listing(
        user_id=alice["id"],
        item_id="item-sell-open",
        path="sell",
        title="Solid Oak Chair",
        description="Sturdy chair with minor scratches.",
        city="Bengaluru",
        price_expected_inr=500.0,
    )
    l_donate = db.create_listing(
        user_id=alice["id"],
        item_id="item-donate",
        path="donate",
        title="Cotton Shirt",
        description="Clean shirt.",
        city="Bengaluru",
    )
    l_hidden = db.create_listing(
        user_id=alice["id"],
        item_id="item-hidden",
        path="sell",
        title="Hidden Lamp",
        description="Should not appear.",
        city="Bengaluru",
        price_expected_inr=200.0,
    )
    l_claimed = db.create_listing(
        user_id=alice["id"],
        item_id="item-claimed",
        path="sell",
        title="Claimed Table",
        description="Already claimed.",
        city="Bengaluru",
        price_expected_inr=900.0,
    )
    l_bob = db.create_listing(
        user_id=bob["id"],
        item_id="item-bob",
        path="sell",
        title="Mason Jar Set",
        description="Clean glass jars.",
        city="Bengaluru",
        price_expected_inr=120.0,
    )

    # Manually insert a hazard-blocked sell listing and mark hidden/claimed rows in DB.
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.execute("UPDATE listings SET hidden = 1 WHERE id = ?", (l_hidden["id"],))
        conn.execute("UPDATE listings SET status = 'claimed' WHERE id = ?", (l_claimed["id"],))
        conn.execute(
            """
            INSERT INTO listings (id, user_id, item_id, path, title, description, city, price_expected_inr, status)
            VALUES ('l-hazard', ?, 'item-hazard', 'sell', 'Swollen Power Bank', 'Do not sell', 'Bengaluru', 300.0, 'open')
            """,
            (alice["id"],),
        )

    with TestClient(main.app) as client:
        # Public unauthenticated feed sees both Alice's and Bob's eligible open sell listings.
        res_pub = client.get("/api/market")
        assert res_pub.status_code == 200
        data_pub = res_pub.json()
        assert data_pub["total"] == 2
        ids = {item["id"] for item in data_pub["items"]}
        assert ids == {l_open["id"], l_bob["id"]}

        # Privacy check: no user_id, email, surname, contact_note, etc.
        alice_item = next(item for item in data_pub["items"] if item["id"] == l_open["id"])
        assert alice_item["seller_first_name"] == "Alice"
        assert "smith" not in str(alice_item).lower()
        assert "example.com" not in str(alice_item).lower()
        for forbidden_key in ("user_id", "email", "seller_email", "contact_note", "phone", "address"):
            assert forbidden_key not in alice_item
        assert alice_item["image_url"] == f"/api/listings/{l_open['id']}/image"

        # Logged-in Alice must NOT see her own listing in the feed.
        res_alice = client.get("/api/market", headers={"Authorization": f"Bearer {alice_tok}"})
        assert res_alice.status_code == 200
        assert res_alice.json()["total"] == 1
        assert res_alice.json()["items"][0]["id"] == l_bob["id"]

        # Logged-in Bob must NOT see his own listing in the feed.
        res_bob = client.get("/api/market", headers={"Authorization": f"Bearer {bob_tok}"})
        assert res_bob.status_code == 200
        assert res_bob.json()["total"] == 1
        assert res_bob.json()["items"][0]["id"] == l_open["id"]

        # Single item endpoint allows open sell listing and rejects donate/hidden/claimed/hazard with 404.
        assert client.get(f"/api/market/{l_open['id']}").status_code == 200
        assert client.get(f"/api/market/{l_donate['id']}").status_code == 404
        assert client.get(f"/api/market/{l_hidden['id']}").status_code == 404
        assert client.get(f"/api/market/{l_claimed['id']}").status_code == 404
        assert client.get("/api/market/l-hazard").status_code == 404


def test_market_bm25_search_filters_sorting_and_pagination():
    alice, _ = _make_citizen("alice@example.com", city="Bengaluru")
    _insert_item("i1", alice["id"], obj="wooden chair", category="furniture", damage_score=0.1)
    _insert_item("i2", alice["id"], obj="pine bookshelf", category="furniture", damage_score=0.45)
    _insert_item("i3", alice["id"], obj="glass vase", category="glassware", damage_score=0.2)
    _insert_item("i4", alice["id"], obj="steel kettle", category="metal", damage_score=0.75)

    l1 = db.create_listing(
        user_id=alice["id"],
        item_id="i1",
        path="sell",
        title="Vintage Oak Chair",
        description="Great for study desk.",
        city="Bengaluru",
        price_expected_inr=600.0,
    )
    l2 = db.create_listing(
        user_id=alice["id"],
        item_id="i2",
        path="sell",
        title="Tall Pine Bookshelf",
        description="Fits many books and wooden frames.",
        city="Mysuru",
        price_expected_inr=1200.0,
    )
    l3 = db.create_listing(
        user_id=alice["id"],
        item_id="i3",
        path="sell",
        title="Blue Glass Vase",
        description="Decorative flower vase.",
        city="Bengaluru",
        price_expected_inr=250.0,
    )
    l4 = db.create_listing(
        user_id=alice["id"],
        item_id="i4",
        path="sell",
        title="Old Steel Kettle",
        description="Needs handle repair.",
        city="Bengaluru",
        price_expected_inr=150.0,
    )

    with TestClient(main.app) as client:
        # BM25 search over title + description + category
        res_q = client.get("/api/market", params={"query": "bookshelf"})
        assert res_q.status_code == 200
        assert res_q.json()["total"] == 1
        assert res_q.json()["items"][0]["id"] == l2["id"]

        # Category filter
        res_cat = client.get("/api/market", params={"category": "furniture"})
        assert res_cat.status_code == 200
        assert {i["id"] for i in res_cat.json()["items"]} == {l1["id"], l2["id"]}

        # City + max_price + condition filters
        res_filt = client.get(
            "/api/market",
            params={"city": "bengaluru", "max_price": 300, "condition": "good"},
        )
        assert res_filt.status_code == 200
        assert res_filt.json()["total"] == 1
        assert res_filt.json()["items"][0]["id"] == l3["id"]

        # Sorting: price_asc and price_desc
        res_asc = client.get("/api/market", params={"sort": "price_asc"})
        assert [i["id"] for i in res_asc.json()["items"]] == [l4["id"], l3["id"], l1["id"], l2["id"]]

        res_desc = client.get("/api/market", params={"sort": "price_desc"})
        assert [i["id"] for i in res_desc.json()["items"]] == [l2["id"], l1["id"], l3["id"], l4["id"]]

        # Pagination: limit and offset
        res_page = client.get("/api/market", params={"sort": "price_asc", "limit": 2, "offset": 1})
        assert res_page.status_code == 200
        assert res_page.json()["total"] == 4
        assert [i["id"] for i in res_page.json()["items"]] == [l3["id"], l1["id"]]

        # Limit > 50 must be rejected with 422
        res_bad_limit = client.get("/api/market", params={"limit": 51})
        assert res_bad_limit.status_code == 422


def test_market_fair_price_labels_and_new_count():
    alice, alice_tok = _make_citizen("alice@example.com", city="Bengaluru")
    bob, _ = _make_citizen("bob@example.com", city="Bengaluru")

    report = _insert_item("i-chair-1", alice["id"], obj="wooden chair", category="furniture", damage_score=0.2)
    _insert_item("i-chair-2", alice["id"], obj="wooden chair", category="furniture", damage_score=0.2)
    _insert_item("i-chair-3", alice["id"], obj="wooden chair", category="furniture", damage_score=0.2)
    _insert_item("i-bob-1", bob["id"], obj="glass jar", category="glassware", damage_score=0.2)

    lo, hi = paths.sell_price_band(report)
    mid = (lo + hi) / 2.0

    l_good = db.create_listing(
        user_id=alice["id"],
        item_id="i-chair-1",
        path="sell",
        title="Chair Deal",
        description="Good deal price",
        city="Bengaluru",
        price_expected_inr=float(lo),
    )
    l_fair = db.create_listing(
        user_id=alice["id"],
        item_id="i-chair-2",
        path="sell",
        title="Chair Fair",
        description="Fair price",
        city="Bengaluru",
        price_expected_inr=mid,
    )
    l_high = db.create_listing(
        user_id=alice["id"],
        item_id="i-chair-3",
        path="sell",
        title="Chair High",
        description="High price",
        city="Bengaluru",
        price_expected_inr=float(hi + 200),
    )
    l_bob = db.create_listing(
        user_id=bob["id"],
        item_id="i-bob-1",
        path="sell",
        title="Bob Jar",
        description="Newer jar",
        city="Bengaluru",
        price_expected_inr=50.0,
    )

    with sqlite3.connect(db.DB_PATH) as conn:
        conn.execute("UPDATE listings SET created_at = '2026-01-01 10:00:00' WHERE id = ?", (l_good["id"],))
        conn.execute("UPDATE listings SET created_at = '2026-01-01 12:00:00' WHERE id = ?", (l_fair["id"],))
        conn.execute("UPDATE listings SET created_at = '2026-01-01 14:00:00' WHERE id = ?", (l_high["id"],))
        conn.execute("UPDATE listings SET created_at = '2026-01-01 15:00:00' WHERE id = ?", (l_bob["id"],))

    with TestClient(main.app) as client:
        assert client.get(f"/api/market/{l_good['id']}").json()["fair_price_label"] == "good_deal"
        assert client.get(f"/api/market/{l_fair['id']}").json()["fair_price_label"] == "fair"
        assert client.get(f"/api/market/{l_high['id']}").json()["fair_price_label"] == "high"
        assert client.get(f"/api/market/{l_fair['id']}").json()["fair_band"] == [lo, hi]

        # new_count after 11:00:00 should see l_fair, l_high, l_bob (3) for anonymous users
        res_nc_anon = client.get("/api/market/new_count", params={"since": "2026-01-01T11:00:00Z"})
        assert res_nc_anon.status_code == 200
        assert res_nc_anon.json()["count"] == 3

        # For logged-in Alice, her own listings are excluded so only l_bob (1) counts
        res_nc_alice = client.get(
            "/api/market/new_count",
            params={"since": "2026-01-01T11:00:00Z"},
            headers={"Authorization": f"Bearer {alice_tok}"},
        )
        assert res_nc_alice.status_code == 200
        assert res_nc_alice.json()["count"] == 1
