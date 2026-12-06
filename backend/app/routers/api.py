"""API routes for SecondLife AI."""

import io
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from app import pfar, pipeline
from app.agents.hazard import check_condition
from app.agents.perception import analyze_image
from app.agents.planner import make_plan
from app.auth import get_optional_user
from app.config import settings
from app.db import (
    get_history,
    get_idea_features,
    get_ideas,
    get_item,
    get_llm_metrics,
    get_session_mean_rating,
    get_user_weights,
    insert_item,
    save_feedback,
    save_plan,
    save_user_weights,
)
from app.llm import generate_text
from app.schemas import ConditionReport, Idea, Plan, UserProfile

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
    """Verify real JPEG/PNG/WebP image with Pillow, strip EXIF metadata, and resize max side to 1280px."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            img_format = (probe.format or "").upper()
            if img_format not in FORMAT_TO_MIME:
                raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images are allowed.")
            # Verify integrity of image data beyond just the header.
            probe.verify()

        with Image.open(io.BytesIO(raw_bytes)) as opened:
            opened.load()
            img = ImageOps.exif_transpose(opened)
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupted image file.") from exc

    mime, ext = FORMAT_TO_MIME[img_format]

    # Resize only if larger than 1280px on either side.
    if max(img.size) > MAX_IMAGE_SIDE:
        img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)

    if img_format == "JPEG" and img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    elif img.mode == "P":
        img = img.convert("RGBA" if "transparency" in img.info else "RGB")

    # Rebuild from raw pixel bytes so EXIF and embedded metadata are stripped before saving.
    clean_img = Image.frombytes(img.mode, img.size, img.tobytes())

    buf = io.BytesIO()
    save_kwargs = {"quality": 90} if img_format in ("JPEG", "WEBP") else {}
    clean_img.save(buf, format=img_format, **save_kwargs)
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
    current_user: dict | None = Depends(get_optional_user),
) -> dict:
    """Validate and resize an uploaded image, run perception, and persist to SQLite."""
    if image.content_type and image.content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images are allowed.")

    raw_bytes = image.file.read(MAX_IMAGE_BYTES + 1)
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

    user_id = current_user["id"] if isinstance(current_user, dict) else None
    insert_item(
        item_id=item_id,
        session_id=resolved_session_id,
        image_path=f"uploads/{file_name}",
        condition_json=condition.model_dump_json(),
        hazard_json=hazard.model_dump_json(),
        user_id=user_id,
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


class IdeasRequest(BaseModel):
    """Request body for POST /api/ideas."""

    item_id: str
    profile: UserProfile


@router.post("/ideas")
def generate_ideas(req: IdeasRequest) -> dict:
    """Run hazard check, hybrid retrieval, ideation, and PFAR ranking for an analyzed item."""
    try:
        return pipeline.run_ideas(req.item_id, req.profile)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        # Raised when Gemini JSON output fails schema validation even after single repair retry.
        raise HTTPException(
            status_code=502,
            detail=f"Model returned invalid structured JSON: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ideation failed: {exc}") from exc


class PlanRequest(BaseModel):
    """Request body for POST /api/plan."""

    item_id: str
    idea_id: str
    profile: UserProfile
    language: str = "en"


@router.post("/plan", response_model=Plan)
def create_plan(req: PlanRequest) -> Plan:
    """Load item and chosen idea from SQLite, build grounded Plan, save, and return it."""
    item_row = get_item(req.item_id)
    if item_row is None:
        raise HTTPException(status_code=404, detail=f"Item '{req.item_id}' not found.")

    idea_rows = get_ideas(req.item_id)
    chosen_idea: Idea | None = None
    for row in idea_rows:
        candidate = Idea.model_validate_json(row["idea_json"])
        if candidate.id == req.idea_id:
            chosen_idea = candidate
            break

    if chosen_idea is None:
        raise HTTPException(
            status_code=404,
            detail=f"Idea '{req.idea_id}' not found for item '{req.item_id}'.",
        )

    report = ConditionReport.model_validate_json(item_row["condition_json"])
    try:
        plan = make_plan(report, chosen_idea, req.profile, language=req.language)
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Model returned invalid structured JSON: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Planning failed: {exc}") from exc

    plan_id = str(uuid.uuid4())
    save_plan(plan_id, req.item_id, req.idea_id, plan)
    return plan


class FeedbackRequest(BaseModel):
    """Request body for POST /api/feedback."""

    session_id: str = ""
    item_id: str
    idea_id: str
    rating: int = Field(ge=1, le=5)
    built: bool = False
    comment: str = ""


@router.post("/feedback")
def submit_feedback(req: FeedbackRequest) -> dict:
    """Save feedback, update session PFAR weights via exponentiated gradient, and return them."""
    resolved_session_id = req.session_id.strip()
    if not resolved_session_id:
        item_row = get_item(req.item_id)
        resolved_session_id = (item_row.get("session_id") if item_row else "") or "default"

    current_weights = get_user_weights(resolved_session_id) or dict(pfar.DEFAULT_WEIGHTS)
    mean_rating = get_session_mean_rating(resolved_session_id)
    save_feedback(
        feedback_id=str(uuid.uuid4()),
        session_id=resolved_session_id,
        item_id=req.item_id,
        idea_id=req.idea_id,
        rating=req.rating,
        built=req.built,
        comment=req.comment,
    )

    idea_features = get_idea_features(req.item_id, req.idea_id)
    new_weights = pfar.update_weights(
        weights=current_weights,
        features_of_rated_idea=idea_features,
        rating=req.rating,
        mean_rating=mean_rating,
        eta=0.1,
    )
    save_user_weights(resolved_session_id, new_weights)

    return {
        "status": "ok",
        "session_id": resolved_session_id,
        "mean_rating": mean_rating,
        "weights": new_weights,
        "updated_weights": new_weights,
    }


@router.get("/history")
def read_history(
    session_id: str | None = None,
    limit: int = 50,
    current_user: dict | None = Depends(get_optional_user),
) -> dict:
    """Return analyzed items, plan totals, and (when logged in) listings."""
    user_id = current_user["id"] if isinstance(current_user, dict) else None
    return get_history(session_id=session_id, limit=limit, user_id=user_id)


@router.get("/metrics")
def read_metrics() -> dict:
    """Return average LLM latency and call counts per agent from llm_calls."""
    return get_llm_metrics()


class RefineRequest(BaseModel):
    """Request body for POST /api/refine."""

    item_id: str
    message: str
    profile: UserProfile
    session_id: str = ""


@router.post("/refine")
def refine_ideas(req: RefineRequest) -> dict:
    """Apply chat refinement to UserProfile and re-rank cached ideas via PFAR."""
    try:
        return pipeline.run_refine(req.item_id, req.message, req.profile, session_id=req.session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Model returned invalid structured JSON: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Refinement failed: {exc}") from exc
