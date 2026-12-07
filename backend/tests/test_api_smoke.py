"""API smoke tests for FastAPI endpoints, error handling, metrics, and abuse protection."""

import io
import sqlite3

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app import db, main
from app.config import settings
from app.routers import api


def _make_jpeg_bytes(size: tuple[int, int] = (320, 240), with_exif: bool = False) -> bytes:
    """Create valid JPEG bytes in memory, optionally embedding synthetic EXIF tags."""
    img = Image.new("RGB", size, color=(140, 95, 60))
    buf = io.BytesIO()
    if with_exif:
        exif = img.getexif()
        exif[271] = "TestCameraMaker"  # Make
        exif[272] = "TestCameraModel"  # Model
        exif[305] = "TestFirmware"     # Software
        img.save(buf, format="JPEG", exif=exif.tobytes())
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def isolated_app_env(tmp_path, monkeypatch):
    """Run every smoke test in MOCK_LLM=true mode with isolated SQLite DB and uploads dir."""
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "smoke.db")
    monkeypatch.setattr(api, "UPLOADS_DIR", tmp_path / "uploads")
    db.init_db()
    main.reset_rate_limiter()
    yield
    main.reset_rate_limiter()


def test_health_ok():
    with TestClient(main.app) as client:
        res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_analyze_rejects_txt_and_fake_image_and_oversize():
    with TestClient(main.app) as client:
        # 1. Reject .txt file
        res_txt = client.post(
            "/api/analyze",
            files={"image": ("notes.txt", b"just some plain text", "text/plain")},
        )
        assert res_txt.status_code == 400
        body_txt = res_txt.json()
        assert "error" in body_txt and "detail" in body_txt

        # 2. Reject spoofed .jpg whose bytes are not a real image
        res_fake = client.post(
            "/api/analyze",
            files={"image": ("fake.jpg", b"not-a-real-jpeg", "image/jpeg")},
        )
        assert res_fake.status_code == 400
        body_fake = res_fake.json()
        assert "error" in body_fake and "detail" in body_fake

        # 3. Reject file larger than 8 MB
        oversize = b"\xff\xd8\xff\xe0" + (b"0" * (8 * 1024 * 1024 + 1))
        res_big = client.post(
            "/api/analyze",
            files={"image": ("huge.jpg", oversize, "image/jpeg")},
        )
        assert res_big.status_code == 400
        body_big = res_big.json()
        assert "error" in body_big and "detail" in body_big


def test_analyze_strips_exif_metadata_before_saving():
    jpeg_with_exif = _make_jpeg_bytes(with_exif=True)
    # Confirm input bytes actually contain EXIF before upload.
    with Image.open(io.BytesIO(jpeg_with_exif)) as original:
        assert len(original.getexif()) > 0

    with TestClient(main.app) as client:
        res = client.post(
            "/api/analyze",
            files={"image": ("crate.jpg", jpeg_with_exif, "image/jpeg")},
        )
    assert res.status_code == 200

    saved_files = list(api.UPLOADS_DIR.iterdir())
    assert len(saved_files) == 1
    with Image.open(saved_files[0]) as saved_img:
        assert len(saved_img.getexif()) == 0


def test_ideas_unknown_item_returns_404():
    profile = {
        "budget_inr": 300,
        "tools": ["hammer", "sandpaper"],
        "skill": 0,
        "time_hours": 3.0,
        "preferences": ["desk organizer"],
        "owned_materials": [],
        "forbidden_tools": [],
    }
    with TestClient(main.app) as client:
        res = client.post(
            "/api/ideas",
            json={"item_id": "non-existent-item-id", "profile": profile},
        )
    assert res.status_code == 404
    body = res.json()
    assert body["error"] == "Not Found"
    assert "non-existent-item-id" in body["detail"]


def test_end_to_end_analyze_ideas_plan_and_metrics():
    profile = {
        "budget_inr": 300,
        "tools": ["hammer", "sandpaper"],
        "skill": 0,
        "time_hours": 3.0,
        "preferences": ["desk organizer", "natural wood look"],
        "owned_materials": [],
        "forbidden_tools": [],
    }
    with TestClient(main.app) as client:
        # 1. Analyze
        res_analyze = client.post(
            "/api/analyze",
            files={"image": ("crate.jpg", _make_jpeg_bytes(), "image/jpeg")},
            data={"session_id": "smoke-sess"},
        )
        assert res_analyze.status_code == 200
        analyze_data = res_analyze.json()
        item_id = analyze_data["item_id"]
        assert analyze_data["session_id"] == "smoke-sess"
        assert analyze_data["condition"]["object"] == "wooden crate"

        # 2. Ideas
        res_ideas = client.post(
            "/api/ideas",
            json={"item_id": item_id, "profile": profile},
        )
        assert res_ideas.status_code == 200
        ideas_data = res_ideas.json()
        assert len(ideas_data["ranked"]) == 3
        chosen_idea_id = ideas_data["ranked"][0]["idea"]["id"]

        # 3. Plan
        res_plan = client.post(
            "/api/plan",
            json={
                "item_id": item_id,
                "idea_id": chosen_idea_id,
                "profile": profile,
                "language": "en",
            },
        )
        assert res_plan.status_code == 200
        plan_data = res_plan.json()
        assert plan_data["idea_id"] == chosen_idea_id
        assert len(plan_data["steps"]) > 0
        assert len(plan_data["bom"]) > 0
        assert plan_data["cost_hi"] >= plan_data["cost_lo"] >= 0
        assert plan_data["co2e_saved_kg"] >= 0

        # 4. Metrics endpoint & llm_calls table populated
        res_metrics = client.get("/api/metrics")
        assert res_metrics.status_code == 200
        metrics = res_metrics.json()
        assert "agents" in metrics and "avg_latency_ms" in metrics
        for agent_name in ("perception", "retrieval", "ideation", "pfar", "planner"):
            assert agent_name in metrics["avg_latency_ms"]
            assert metrics["avg_latency_ms"][agent_name] >= 0.0

    with sqlite3.connect(db.DB_PATH) as conn:
        rows = conn.execute("SELECT agent, latency_ms, ok FROM llm_calls").fetchall()
    assert len(rows) >= 5
    assert all(row[2] == 1 for row in rows)


def test_global_exception_handler_returns_clean_json_without_traceback(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("secret internal failure details")

    monkeypatch.setattr(api, "get_llm_metrics", boom)
    with TestClient(main.app, raise_server_exceptions=False) as client:
        res = client.get("/api/metrics")
    assert res.status_code == 500
    body = res.json()
    assert body == {
        "error": "Internal server error",
        "detail": "An unexpected error occurred.",
    }
    assert "Traceback" not in res.text
    assert "secret internal failure" not in res.text


def test_rate_limit_30_requests_per_min_on_api():
    payload = {
        "session_id": "rl-sess",
        "item_id": "rl-item",
        "idea_id": "rl-idea",
        "rating": 5,
    }
    with TestClient(main.app) as client:
        for _ in range(30):
            ok_res = client.post("/api/feedback", json=payload)
            assert ok_res.status_code == 200

        blocked = client.post("/api/feedback", json=payload)
        assert blocked.status_code == 429
        body = blocked.json()
        assert body["error"] == "Too many requests"
        assert "30 requests/min" in body["detail"]

        # Different session_id and /health remain unaffected
        other_res = client.post("/api/feedback", json={**payload, "session_id": "rl-other"})
        assert other_res.status_code == 200
        assert client.get("/health").status_code == 200


def test_market_reads_and_images_allow_100_while_auth_rate_limits():
    api.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    (api.UPLOADS_DIR / "sample.jpg").write_bytes(_make_jpeg_bytes())

    seller = db.create_user(
        email="seller_rl@example.com",
        password_hash="not-used",
        role="citizen",
        city="Bengaluru",
        verified=1,
    )
    db.insert_item(
        item_id="item-rl-1",
        session_id="sess-rl-1",
        image_path="uploads/sample.jpg",
        condition_json='{"object":"chair","category":"wood","materials":["wood"],"damage_score":0.2}',
        hazard_json='{"level":"none","matches":[],"messages":[],"guidance":[]}',
        user_id=seller["id"],
    )
    listing = db.create_listing(
        user_id=seller["id"],
        item_id="item-rl-1",
        path="sell",
        title="Wooden Chair",
        description="Good condition chair",
        city="Bengaluru",
        price_expected_inr=450.0,
    )

    with TestClient(main.app) as client:
        # OPTIONS preflight and exempted endpoints must never be rate-limited.
        for _ in range(5):
            opt_res = client.options(
                "/api/market",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert opt_res.status_code != 429

        for _ in range(100):
            market_res = client.get("/api/market")
            assert market_res.status_code == 200

        for _ in range(100):
            img_res = client.get(f"/api/listings/{listing['id']}/image")
            assert img_res.status_code == 200

        for _ in range(35):
            new_res = client.get("/api/market/new_count", params={"since": "2020-01-01T00:00:00Z"})
            assert new_res.status_code == 200

        # Auth endpoints remain strictly capped at 10 requests/min per IP.
        for _ in range(10):
            auth_res = client.post(
                "/api/auth/login",
                json={"email": "nobody@example.com", "password": "wrongpassword"},
            )
            assert auth_res.status_code == 401

        blocked_auth = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrongpassword"},
        )
        assert blocked_auth.status_code == 429
