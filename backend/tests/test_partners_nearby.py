"""Tests for P30: partner geo fields, registration validation, /api/partners/nearby, and script."""

import logging
import sqlite3

from fastapi.testclient import TestClient
import pytest

from app import auth, db, main
from app.config import settings
from scripts import set_partner_location


@pytest.fixture(autouse=True)
def isolated_partner_geo_env(tmp_path, monkeypatch):
    """Isolate SQLite DB, JWT secret, and rate-limiter state for each test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "partners_geo_test.db")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-key-for-pytest-only")
    monkeypatch.setattr(settings, "JWT_EXPIRE_HOURS", 24)
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def _create_citizen_token(email: str = "citizen@example.com") -> str:
    user = db.create_user(
        email=email,
        password_hash=auth.hash_password("password123"),
        role="citizen",
        city="Bengaluru",
        verified=1,
    )
    return auth.create_token(user)


def _create_partner(
    email: str,
    org_name: str,
    org_type: str,
    verified: int = 1,
    lat: float | None = None,
    lng: float | None = None,
    address_text: str | None = None,
    accepts_categories: list[str] | None = None,
    opening_hours: str | None = None,
    public_phone: str | None = None,
    source_url: str | None = None,
    verified_on: str | None = None,
) -> dict:
    return db.create_user(
        email=email,
        password_hash=auth.hash_password("password123"),
        role="partner",
        city="Bengaluru",
        org_name=org_name,
        org_type=org_type,
        verified=verified,
        lat=lat,
        lng=lng,
        address_text=address_text,
        accepts_categories=accepts_categories,
        opening_hours=opening_hours,
        public_phone=public_phone,
        source_url=source_url,
        verified_on=verified_on,
    )


def test_db_migrates_legacy_users_table_with_partner_geo_columns(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy_users.db"
    with sqlite3.connect(legacy_db) as conn:
        conn.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('citizen', 'partner')),
                org_name TEXT,
                org_type TEXT,
                city TEXT NOT NULL DEFAULT '',
                verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            INSERT INTO users (id, email, password_hash, role, org_name, org_type, city, verified)
            VALUES ('u1', 'old@example.com', 'salt$hash', 'partner', 'Old NGO', 'ngo', 'Bengaluru', 1)
            """
        )

    monkeypatch.setattr(db, "DB_PATH", legacy_db)
    db.init_db()

    with sqlite3.connect(legacy_db) as conn:
        user_cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}

    expected_cols = {
        "password_changed_at",
        "lat",
        "lng",
        "address_text",
        "accepts_categories",
        "opening_hours",
        "public_phone",
        "source_url",
        "verified_on",
    }
    assert expected_cols.issubset(user_cols)

    preserved = db.get_user_by_email("old@example.com")
    assert preserved is not None
    assert preserved["org_name"] == "Old NGO"
    assert preserved["lat"] is None
    assert preserved["accepts_categories"] is None


def test_partner_registration_accepts_optional_geo_fields_and_validates():
    with TestClient(main.app) as client:
        ok = client.post(
            "/api/auth/register",
            json={
                "email": "geo-ngo@example.com",
                "password": "password123",
                "role": "partner",
                "org_name": "Green Shelter NGO",
                "org_type": "ngo",
                "city": "Bengaluru",
                "lat": 12.9716,
                "lng": 77.5946,
                "address_text": "12 MG Road, Bengaluru",
                "accepts_categories": ["Furniture", "Wood", "wood"],
                "opening_hours": "Mon-Sat 9am-6pm",
                "public_phone": "+91-80-12345678",
                "source_url": "https://ngodarpan.gov.in/demo",
                "verified_on": "2026-12-01",
            },
        )
        assert ok.status_code == 201
        user = ok.json()["user"]
        assert user["lat"] == pytest.approx(12.9716)
        assert user["lng"] == pytest.approx(77.5946)
        assert user["address_text"] == "12 MG Road, Bengaluru"
        assert user["accepts_categories"] == ["furniture", "wood"]
        assert user["opening_hours"] == "Mon-Sat 9am-6pm"
        assert user["public_phone"] == "+91-80-12345678"
        assert user["source_url"] == "https://ngodarpan.gov.in/demo"
        assert user["verified_on"] == "2026-12-01"

        # Citizens never store location/partner fields.
        cit = client.post(
            "/api/auth/register",
            json={
                "email": "cit-noloc@example.com",
                "password": "password123",
                "role": "citizen",
                "city": "Bengaluru",
                "lat": 12.97,
                "lng": 77.59,
                "address_text": "Secret Street",
            },
        )
        assert cit.status_code == 201
        assert cit.json()["user"]["lat"] is None
        assert cit.json()["user"]["lng"] is None
        assert cit.json()["user"]["address_text"] is None

        # Invalid lat/lng and field lengths -> 422.
        invalid_payloads = [
            {"lat": 90.1},
            {"lat": -90.1},
            {"lng": 180.1},
            {"lng": -180.1},
            {"address_text": "a" * 301},
            {"opening_hours": "h" * 121},
            {"public_phone": "1" * 31},
            {"source_url": "https://example.com/" + ("x" * 300)},
            {"verified_on": "2" * 41},
            {"accepts_categories": [""]},
            {"accepts_categories": ["c" * 51]},
            {"accepts_categories": [f"cat{i}" for i in range(21)]},
        ]
        for idx, extra in enumerate(invalid_payloads):
            res = client.post(
                "/api/auth/register",
                json={
                    "email": f"bad{idx}@example.com",
                    "password": "password123",
                    "role": "partner",
                    "org_name": "Bad Geo Org",
                    "org_type": "ngo",
                    "city": "Bengaluru",
                    **extra,
                },
                headers={"X-Forwarded-For": f"10.1.0.{idx + 1}"},
            )
            assert res.status_code == 422, f"Expected 422 for {extra}, got {res.status_code}"


def test_nearby_partners_distance_ordering_and_limit():
    citizen_token = _create_citizen_token()
    _create_partner(
        email="far@example.com",
        org_name="Far NGO",
        org_type="ngo",
        lat=13.10,
        lng=77.59,
        address_text="Yelahanka",
        accepts_categories=["wood"],
    )
    _create_partner(
        email="near@example.com",
        org_name="Near NGO",
        org_type="ngo",
        lat=12.98,
        lng=77.59,
        address_text="Shivajinagar",
        accepts_categories=["wood"],
        opening_hours="10am-5pm",
        public_phone="080-11112222",
        source_url="https://example.org/near",
        verified_on="2026-12-01",
    )
    _create_partner(
        email="mid@example.com",
        org_name="Mid NGO",
        org_type="ngo",
        lat=13.02,
        lng=77.59,
        address_text="Hebbal",
        accepts_categories=["wood"],
    )

    with TestClient(main.app) as client:
        res = client.get(
            "/api/partners/nearby",
            params={"lat": 12.97, "lng": 77.59, "path": "donate", "category": "wood", "limit": 2},
            headers={"Authorization": f"Bearer {citizen_token}"},
        )

    assert res.status_code == 200
    body = res.json()
    assert len(body) == 2
    assert [p["org_name"] for p in body] == ["Near NGO", "Mid NGO"]
    assert body[0]["distance_km"] < body[1]["distance_km"]
    assert set(body[0].keys()) == {
        "org_name",
        "org_type",
        "distance_km",
        "lat",
        "lng",
        "address_text",
        "opening_hours",
        "public_phone",
        "source_url",
        "verified_on",
    }
    assert body[0]["org_type"] == "ngo"
    assert body[0]["opening_hours"] == "10am-5pm"
    assert body[0]["public_phone"] == "080-11112222"
    assert body[0]["source_url"] == "https://example.org/near"
    assert body[0]["verified_on"] == "2026-12-01"


def test_nearby_partners_filters_by_path_category_and_verified_status():
    citizen_token = _create_citizen_token()

    # Matching verified partners across the 3 org types.
    _create_partner(
        email="ngo-match@example.com",
        org_name="Donate Wood NGO",
        org_type="ngo",
        verified=1,
        lat=12.97,
        lng=77.59,
        accepts_categories=["wood", "furniture"],
    )
    _create_partner(
        email="ngo-any@example.com",
        org_name="Donate All NGO",
        org_type="ngo",
        verified=1,
        lat=12.98,
        lng=77.59,
        accepts_categories=[],
    )
    _create_partner(
        email="ngo-none@example.com",
        org_name="Donate Null Cats NGO",
        org_type="ngo",
        verified=1,
        lat=12.99,
        lng=77.59,
        accepts_categories=None,
    )
    _create_partner(
        email="ngo-other-cat@example.com",
        org_name="Textiles Only NGO",
        org_type="ngo",
        verified=1,
        lat=12.97,
        lng=77.59,
        accepts_categories=["textile"],
    )
    _create_partner(
        email="ngo-unverified@example.com",
        org_name="Unverified NGO",
        org_type="ngo",
        verified=0,
        lat=12.97,
        lng=77.59,
        accepts_categories=["wood"],
    )
    _create_partner(
        email="ngo-noloc@example.com",
        org_name="No Location NGO",
        org_type="ngo",
        verified=1,
        lat=None,
        lng=None,
        accepts_categories=["wood"],
    )
    _create_partner(
        email="recycler@example.com",
        org_name="E-Waste Recycler",
        org_type="recycler",
        verified=1,
        lat=12.97,
        lng=77.59,
        accepts_categories=["electronics"],
    )
    _create_partner(
        email="buyer@example.com",
        org_name="Timber Buyer",
        org_type="buyer",
        verified=1,
        lat=12.97,
        lng=77.59,
        accepts_categories=["wood"],
    )

    with TestClient(main.app) as client:
        donate_res = client.get(
            "/api/partners/nearby",
            params={"lat": 12.97, "lng": 77.59, "path": "donate", "category": "Wood"},
            headers={"Authorization": f"Bearer {citizen_token}"},
        )
        recycle_res = client.get(
            "/api/partners/nearby",
            params={"lat": 12.97, "lng": 77.59, "path": "recycle", "category": "electronics"},
            headers={"Authorization": f"Bearer {citizen_token}"},
        )
        sell_res = client.get(
            "/api/partners/nearby",
            params={"lat": 12.97, "lng": 77.59, "path": "sell", "category": "wood"},
            headers={"Authorization": f"Bearer {citizen_token}"},
        )

    assert donate_res.status_code == 200
    assert [p["org_name"] for p in donate_res.json()] == [
        "Donate Wood NGO",
        "Donate All NGO",
        "Donate Null Cats NGO",
    ]
    assert recycle_res.status_code == 200
    assert [p["org_name"] for p in recycle_res.json()] == ["E-Waste Recycler"]
    assert sell_res.status_code == 200
    assert [p["org_name"] for p in sell_res.json()] == ["Timber Buyer"]


def test_nearby_partners_rounds_citizen_coordinates_and_never_stores_them(caplog):
    citizen_token = _create_citizen_token("privacy@example.com")
    _create_partner(
        email="exact-rounded@example.com",
        org_name="Rounded Point NGO",
        org_type="ngo",
        verified=1,
        lat=12.97,
        lng=77.59,
        accepts_categories=["wood"],
    )

    # Both 12.9749,77.5949 and 12.9701,77.5901 round to (12.97, 77.59) -> distance_km == 0.0.
    with caplog.at_level(logging.INFO, logger="secondlife.partners"):
        with TestClient(main.app) as client:
            res_a = client.get(
                "/api/partners/nearby",
                params={"lat": 12.9749, "lng": 77.5949, "path": "donate", "category": "wood"},
                headers={"Authorization": f"Bearer {citizen_token}"},
            )
            res_b = client.get(
                "/api/partners/nearby",
                params={"lat": 12.9701, "lng": 77.5901, "path": "donate", "category": "wood"},
                headers={"Authorization": f"Bearer {citizen_token}"},
            )

    assert res_a.status_code == 200
    assert res_b.status_code == 200
    assert res_a.json()[0]["distance_km"] == 0.0
    assert res_b.json()[0]["distance_km"] == 0.0
    assert "12.97" in caplog.text and "77.59" in caplog.text
    assert "12.9749" not in caplog.text
    assert "77.5949" not in caplog.text

    stored_citizen = db.get_user_by_email("privacy@example.com")
    assert stored_citizen is not None
    assert stored_citizen["lat"] is None
    assert stored_citizen["lng"] is None


def test_nearby_partners_auth_and_query_validation_errors():
    citizen_token = _create_citizen_token()
    partner = _create_partner(
        email="partner@example.com",
        org_name="Partner Org",
        org_type="ngo",
        verified=1,
        lat=12.97,
        lng=77.59,
    )
    partner_token = auth.create_token(partner)

    with TestClient(main.app) as client:
        unauth = client.get(
            "/api/partners/nearby",
            params={"lat": 12.97, "lng": 77.59, "path": "donate"},
        )
        assert unauth.status_code == 401

        forbidden = client.get(
            "/api/partners/nearby",
            params={"lat": 12.97, "lng": 77.59, "path": "donate"},
            headers={"Authorization": f"Bearer {partner_token}"},
        )
        assert forbidden.status_code == 403

        for bad_params in (
            {"lat": 95.0, "lng": 77.59, "path": "donate"},
            {"lat": -95.0, "lng": 77.59, "path": "donate"},
            {"lat": 12.97, "lng": 185.0, "path": "donate"},
            {"lat": 12.97, "lng": -185.0, "path": "donate"},
            {"lat": 12.97, "lng": 77.59, "path": "make"},
            {"lat": 12.97, "lng": 77.59, "path": "donate", "limit": 0},
            {"lat": 12.97, "lng": 77.59, "path": "donate", "limit": 51},
        ):
            res = client.get(
                "/api/partners/nearby",
                params=bad_params,
                headers={"Authorization": f"Bearer {citizen_token}"},
            )
            assert res.status_code == 422, f"Expected 422 for {bad_params}, got {res.status_code}"


def test_set_partner_location_script_helper():
    _create_citizen_token("cit@example.com")
    _create_partner(
        email="script-partner@example.com",
        org_name="Script NGO",
        org_type="ngo",
        verified=1,
    )

    ok, msg = set_partner_location.set_partner_location(
        email="script-partner@example.com",
        lat=12.9352,
        lng=77.6245,
        address_text="Koramangala 4th Block, Bengaluru",
        categories_csv="furniture, wood , textile",
    )
    assert ok is True
    assert "script-partner@example.com" in msg

    updated = db.get_user_by_email("script-partner@example.com")
    assert updated is not None
    assert updated["lat"] == pytest.approx(12.9352)
    assert updated["lng"] == pytest.approx(77.6245)
    assert updated["address_text"] == "Koramangala 4th Block, Bengaluru"
    assert db.parse_categories_or_none(updated["accepts_categories"]) == [
        "furniture",
        "wood",
        "textile",
    ]

    bad_role, _ = set_partner_location.set_partner_location(
        email="cit@example.com",
        lat=12.9,
        lng=77.6,
        address_text="Somewhere",
        categories_csv="wood",
    )
    assert bad_role is False

    bad_lat, _ = set_partner_location.set_partner_location(
        email="script-partner@example.com",
        lat=100.0,
        lng=77.6,
        address_text="Somewhere",
        categories_csv="wood",
    )
    assert bad_lat is False

    missing, _ = set_partner_location.set_partner_location(
        email="missing@example.com",
        lat=12.9,
        lng=77.6,
        address_text="Somewhere",
        categories_csv="wood",
    )
    assert missing is False
