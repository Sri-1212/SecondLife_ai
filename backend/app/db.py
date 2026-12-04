"""SQLite database connection and schema helpers."""

from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parents[1] / "secondlife.db"


def get_connection() -> sqlite3.Connection:
    """Open a SQLite connection to backend/secondlife.db with dict-like rows."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create all SecondLife AI SQLite tables if they do not exist."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                image_path TEXT NOT NULL,
                condition_json TEXT NOT NULL,
                hazard_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS ideas (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                idea_json TEXT NOT NULL,
                score REAL NOT NULL DEFAULT 0.0,
                selected INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS plans (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                idea_id TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                cost_lo REAL NOT NULL DEFAULT 0.0,
                cost_hi REAL NOT NULL DEFAULT 0.0,
                co2e_saved_kg REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS feedback (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                idea_id TEXT NOT NULL,
                rating INTEGER NOT NULL,
                comment TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS user_weights (
                id TEXT PRIMARY KEY,
                weights_json TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS llm_calls (
                id TEXT PRIMARY KEY,
                stage TEXT NOT NULL,
                model TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                latency_ms REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )


def insert_item(
    item_id: str,
    session_id: str,
    image_path: str,
    condition_json: str,
    hazard_json: str = "{}",
) -> None:
    """Insert an analyzed object record into the items table."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO items (id, session_id, image_path, condition_json, hazard_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (item_id, session_id, image_path, condition_json, hazard_json),
        )


def get_item(item_id: str) -> dict | None:
    """Fetch an item row by ID from SQLite, or return None if missing."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row is not None else None


def save_ideas(item_id: str, ideas: list, scores: list[float] | None = None) -> None:
    """Replace and store candidate ideas for an item in the ideas table."""
    with get_connection() as conn:
        conn.execute("DELETE FROM ideas WHERE item_id = ?", (item_id,))
        for idx, idea in enumerate(ideas):
            score = scores[idx] if scores and idx < len(scores) else 0.0
            row_id = f"{item_id}__{idea.id}"
            conn.execute(
                """
                INSERT INTO ideas (id, item_id, idea_json, score, selected)
                VALUES (?, ?, ?, ?, 0)
                """,
                (row_id, item_id, idea.model_dump_json(), float(score)),
            )
