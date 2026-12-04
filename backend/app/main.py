"""FastAPI entrypoint for the SecondLife AI backend."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.api import router as api_router

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="SecondLife AI")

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
