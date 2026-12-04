"""Unit tests for Prompt 3: perception, Noisy-OR, SQLite init_db, and /api/analyze."""

import io
import sqlite3

from fastapi import HTTPException, UploadFile
from PIL import Image
import pytest
from starlette.datastructures import Headers

from app import db
from app.agents.perception import analyze_image, compute_damage_score
from app.config import settings
from app.routers import api
from app.schemas import ConditionReport, Defect


def _make_image_bytes(size=(400, 300), fmt="JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=(150, 110, 70)).save(buf, format=fmt)
    return buf.getvalue()


def test_compute_damage_score_noisy_or():
    assert compute_damage_score([]) == 0.0
    defects = [
        Defect(type="loose_joint", severity=0.6, location="left corner"),
        Defect(type="scratch", severity=0.4, location="top panel"),
    ]
    assert compute_damage_score(defects) == 0.648
    assert compute_damage_score([Defect(type="crack", severity=0.9, location="side")]) == 0.9


def test_analyze_image_overwrites_llm_damage_score(monkeypatch):
    fake_report = ConditionReport(
        object="old chair",
        category="furniture",
        materials=["wood"],
        defects=[Defect(type="crack", severity=0.7, location="leg")],
        damage_score=0.05,  # Wrong value from LLM should be overwritten
        confidence=0.9,
        image_quality="good",
    )
    monkeypatch.setattr("app.agents.perception.llm.generate_json", lambda **kwargs: fake_report)

    result = analyze_image(b"fake", "image/jpeg")
    assert result.damage_score == 0.7


def test_init_db_creates_all_six_tables(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)

    db.init_db()
    with sqlite3.connect(test_db) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert {"items", "ideas", "plans", "feedback", "user_weights", "llm_calls"} <= tables


def test_prepare_image_resizes_and_validates():
    large_jpg = _make_image_bytes(size=(2000, 1000), fmt="JPEG")
    resized_bytes, mime, ext = api._prepare_image(large_jpg)
    assert mime == "image/jpeg"
    assert ext == "jpg"
    with Image.open(io.BytesIO(resized_bytes)) as img:
        assert max(img.size) == 1280

    png_bytes = _make_image_bytes(size=(300, 300), fmt="PNG")
    _, png_mime, png_ext = api._prepare_image(png_bytes)
    assert png_mime == "image/png"
    assert png_ext == "png"

    gif_bytes = _make_image_bytes(size=(100, 100), fmt="GIF")
    with pytest.raises(HTTPException) as exc:
        api._prepare_image(gif_bytes)
    assert exc.value.status_code == 400


def test_analyze_upload_persists_item_and_flags_retake(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    monkeypatch.setattr(api, "UPLOADS_DIR", uploads_dir)
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    db.init_db()

    upload = UploadFile(
        file=io.BytesIO(_make_image_bytes((1600, 800), "JPEG")),
        filename="crate.jpg",
        headers=Headers({"content-type": "image/jpeg"}),
    )
    res = api.analyze_upload(image=upload, session_id=None)

    assert res["item_id"]
    assert res["session_id"]
    assert res["condition"].object == "wooden crate"
    assert res["condition"].damage_score == 0.648
    assert "retake" not in res
    assert len(list(uploads_dir.iterdir())) == 1

    with sqlite3.connect(test_db) as conn:
        row = conn.execute("SELECT id, session_id, image_path FROM items WHERE id = ?", (res["item_id"],)).fetchone()
    assert row is not None

    # Blurry/selfie report should set retake=True
    selfie_report = ConditionReport(
        object="person",
        category="not_an_object",
        image_quality="no_object",
    )
    monkeypatch.setattr(api, "analyze_image", lambda b, m: selfie_report)
    upload2 = UploadFile(
        file=io.BytesIO(_make_image_bytes((400, 400), "PNG")),
        filename="selfie.png",
        headers=Headers({"content-type": "image/png"}),
    )
    res2 = api.analyze_upload(image=upload2, session_id="sess-1")
    assert res2["session_id"] == "sess-1"
    assert res2["retake"] is True


def test_analyze_upload_rejects_bad_type_and_oversize(monkeypatch):
    monkeypatch.setattr(api, "MAX_IMAGE_BYTES", 100)

    bad_type = UploadFile(
        file=io.BytesIO(b"hello"),
        filename="notes.txt",
        headers=Headers({"content-type": "text/plain"}),
    )
    with pytest.raises(HTTPException) as exc1:
        api.analyze_upload(image=bad_type, session_id=None)
    assert exc1.value.status_code == 400

    too_big = UploadFile(
        file=io.BytesIO(b"x" * 200),
        filename="big.jpg",
        headers=Headers({"content-type": "image/jpeg"}),
    )
    with pytest.raises(HTTPException) as exc2:
        api.analyze_upload(image=too_big, session_id=None)
    assert exc2.value.status_code == 400
