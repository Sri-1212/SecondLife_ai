"""FastAPI entrypoint for the SecondLife AI backend."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import init_db
from app.routers.api import router as api_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("secondlife.startup")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize SQLite tables and log startup configuration safely."""
    init_db()
    key = settings.GEMINI_API_KEY.strip()
    key_set = bool(key and key != "paste_your_key_here")
    logger.info("GEMINI_API_KEY set: %s", key_set)
    yield


app = FastAPI(title="SecondLife AI", lifespan=lifespan)

# Allow the Vite React frontend to call this API during local development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Simple health probe to verify the backend server is running."""
    return {"status": "ok"}
