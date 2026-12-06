"""FastAPI entrypoint for the SecondLife AI backend."""

from collections import defaultdict, deque
from contextlib import asynccontextmanager
from http import HTTPStatus
import json
import logging
import threading
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.db import init_db
from app.routers.api import router as api_router
from app.routers.auth import router as auth_router
from app.routers.impact import router as impact_router
from app.routers.listings import router as listings_router
from app.routers.market import router as market_router
from app.routers.paths import router as paths_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("secondlife.startup")

RATE_LIMIT_MAX_REQUESTS = 30
AUTH_RATE_LIMIT_MAX_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60.0
_rate_lock = threading.Lock()
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limiter() -> None:
    """Clear in-memory rate-limit counters (used by tests)."""
    with _rate_lock:
        _rate_buckets.clear()


def _client_ip(request: Request) -> str:
    """Extract client IP from X-Forwarded-For or the underlying socket."""
    forwarded_for = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return forwarded_for or (request.client.host if request.client else "unknown")


async def _rate_limit_key(request: Request) -> str:
    """Resolve rate-limit key from session_id (query/header/JSON) or client IP."""
    sid = (request.query_params.get("session_id") or request.headers.get("x-session-id") or "").strip()
    if not sid and "application/json" in (request.headers.get("content-type") or "").lower():
        try:
            body = await request.body()
            if body and len(body) <= 65536:
                payload = json.loads(body)
                if isinstance(payload, dict):
                    raw_sid = payload.get("session_id")
                    if isinstance(raw_sid, str) and raw_sid.strip():
                        sid = raw_sid.strip()
        except Exception:
            sid = ""

    if sid:
        return f"session:{sid}"

    return f"ip:{_client_ip(request)}"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize SQLite tables and log startup configuration safely."""
    init_db()
    key = settings.GEMINI_API_KEY.strip()
    key_set = bool(key and key != "paste_your_key_here")
    logger.info("GEMINI_API_KEY set: %s", key_set)
    yield


app = FastAPI(title="SecondLife AI", lifespan=lifespan)

# Allow configured frontend origins (defaults to http://localhost:5173).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def api_rate_limit_middleware(request: Request, call_next):
    """Enforce 10 req/min per IP on /api/auth/* and 30 req/min on other /api/* endpoints."""
    path = request.url.path
    if path.startswith("/api/"):
        if path.startswith("/api/auth/"):
            key = f"auth_ip:{_client_ip(request)}"
            limit = AUTH_RATE_LIMIT_MAX_REQUESTS
        else:
            key = await _rate_limit_key(request)
            limit = RATE_LIMIT_MAX_REQUESTS

        now = time.monotonic()
        cutoff = now - RATE_LIMIT_WINDOW_SECONDS

        with _rate_lock:
            bucket = _rate_buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": "Too many requests",
                        "detail": f"Rate limit exceeded ({limit} requests/min). Please try again in a minute.",
                    },
                )
            bucket.append(now)

    return await call_next(request)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Return HTTP errors as clean {error, detail} JSON with no stack traces."""
    try:
        error_title = HTTPStatus(exc.status_code).phrase
    except ValueError:
        error_title = "Request error"
    detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": error_title, "detail": detail},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return Pydantic/FastAPI validation errors as clean {error, detail} JSON."""
    messages: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
        msg = err.get("msg", "Invalid value")
        messages.append(f"{loc}: {msg}" if loc else msg)
    detail = "; ".join(messages) or "Invalid request payload."
    return JSONResponse(
        status_code=422,
        content={"error": "Validation error", "detail": detail},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch any unhandled exception and return clean JSON without leaking stack traces."""
    logger.exception("Unhandled exception on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": "An unexpected error occurred.",
        },
    )


app.include_router(api_router)
app.include_router(auth_router)
app.include_router(paths_router)
app.include_router(listings_router)
app.include_router(market_router)
app.include_router(impact_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Simple health probe to verify the backend server is running."""
    return {"status": "ok"}
