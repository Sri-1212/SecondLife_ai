"""API routes for SecondLife AI."""

from fastapi import APIRouter, HTTPException

from app.config import settings
from app.llm import generate_text

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/llm-test")
def llm_test() -> dict[str, str | bool]:
    """Temporary endpoint to verify Gemini text generation or mock mode."""
    try:
        reply = generate_text("Say hello in one short sentence", agent="llm_test")
        return {"reply": reply, "mock": settings.MOCK_LLM}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
