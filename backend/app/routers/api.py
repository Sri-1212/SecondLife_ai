"""API routes for SecondLife AI."""

import io
from pathlib import Path
import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel

from app.agents.hazard import check_condition
from app.agents.perception import analyze_image
from app.agents.retrieval import search
from app.config import settings
from app.db import get_item, insert_item
from app.llm import generate_text
from app.schemas import ConditionReport, UserProfile

router = APIRouter(prefix="/api", tags=["api"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB limit
MAX_IMAGE_SIDE = 1280
UPLOADS_DIR = Path(__file__).resolve().parents[2] / "uploads"

FORMAT_TO_MIME = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}


def _prepare_image(raw_bytes: bytes) -> tuple[bytes, str, str]:
    """Validate JPEG/PNG/WebP image and resize longest side to max 1280px."""
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img_format = (img.format or "").upper()
        if img_format not in FORMAT_TO_MIME:
            raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images are allowed.")
        img = ImageOps.exif_transpose(img)
    except UnidentifiedImageError as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupted image file.") from exc

    mime, ext = FORMAT_TO_MIME[img_format]

    # Resize only if larger than 1280px on either side.
    if max(img.size) > MAX_IMAGE_SIDE:
        img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)

    if img_format == "JPEG" and img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    buf = io.BytesIO()
    save_kwargs = {"quality": 90} if img_format in ("JPEG", "WEBP") else {}
    img.save(buf, format=img_format, **save_kwargs)
    return buf.getvalue(), mime, ext


@router.get("/llm-test")
def llm_test() -> dict[str, str | bool]:
    """Temporary endpoint to verify Gemini text generation or mock mode."""
    try:
        reply = generate_text("Say hello in one short sentence", agent="llm_test")
        return {"reply": reply, "mock": settings.MOCK_LLM}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/analyze")
def analyze_upload(
    image: UploadFile = File(...),
    session_id: str | None = Form(default=None),
) -> dict:
    """Validate and resize an uploaded image, run perception, and persist to SQLite."""
    if image.content_type and image.content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images are allowed.")

    raw_bytes = image.file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Image exceeds 8 MB maximum size.")

    processed_bytes, mime, ext = _prepare_image(raw_bytes)

    item_id = str(uuid.uuid4())
    resolved_session_id = session_id.strip() if session_id and session_id.strip() else str(uuid.uuid4())

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    file_name = f"{item_id}.{ext}"
    (UPLOADS_DIR / file_name).write_bytes(processed_bytes)

    try:
        condition = analyze_image(processed_bytes, mime)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Image analysis failed: {exc}") from exc

    hazard = check_condition(condition)

    insert_item(
        item_id=item_id,
        session_id=resolved_session_id,
        image_path=f"uploads/{file_name}",
        condition_json=condition.model_dump_json(),
        hazard_json=hazard.model_dump_json(),
    )

    response: dict = {
        "item_id": item_id,
        "session_id": resolved_session_id,
        "condition": condition,
        "hazard": hazard,
    }
    if condition.image_quality in ("blurry", "dark", "no_object") or condition.category == "not_an_object":
        response["retake"] = True
    return response


class DebugRetrieveRequest(BaseModel):
    """Request body for temporary /api/debug/retrieve endpoint."""

    item_id: str
    k: int = 8
    profile: UserProfile | None = None


@router.post("/debug/retrieve")
def debug_retrieve(req: DebugRetrieveRequest) -> dict:
    """Temporary debug endpoint returning retrieved card titles and RRF scores."""
    row = get_item(req.item_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Item '{req.item_id}' not found.")

    condition = ConditionReport.model_validate_json(row["condition_json"])
    cards = search(condition, req.profile, k=req.k)
    return {
        "item_id": req.item_id,
        "object": condition.object,
        "results": [
            {
                "id": c["id"],
                "title": c["title"],
                "source_object": c["source_object"],
                "rrf_score": c["rrf_score"],
            }
            for c in cards
        ],
    }
