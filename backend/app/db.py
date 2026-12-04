"""SQLite database connection and schema helpers."""

import json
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


def get_ideas(item_id: str) -> list[dict]:
    """Fetch stored candidate idea rows for an item."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM ideas WHERE item_id = ? ORDER BY score DESC, rowid ASC",
            (item_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_plan(plan_id: str, item_id: str, idea_id: str, plan) -> None:
    """Persist a generated Plan and mark its idea as selected in the ideas table."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO plans (id, item_id, idea_id, plan_json, cost_lo, cost_hi, co2e_saved_kg)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id,
                item_id,
                idea_id,
                plan.model_dump_json(),
                float(plan.cost_lo),
                float(plan.cost_hi),
                float(plan.co2e_saved_kg),
            ),
        )
        conn.execute("UPDATE ideas SET selected = 0 WHERE item_id = ?", (item_id,))
        conn.execute(
            "UPDATE ideas SET selected = 1 WHERE id = ? AND item_id = ?",
            (f"{item_id}__{idea_id}", item_id),
        )


def get_history(session_id: str | None = None, limit: int = 50) -> dict:
    """Return session items (id, object, date, chosen idea title) and plan impact totals."""
    with get_connection() as conn:
        if session_id and session_id.strip():
            sid = session_id.strip()
            item_rows = conn.execute(
                """
                SELECT id, condition_json, created_at
                FROM items
                WHERE session_id = ?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (sid, limit),
            ).fetchall()
            totals_row = conn.execute(
                """
                SELECT
                    COUNT(p.id) AS plans_count,
                    COALESCE(SUM(p.co2e_saved_kg), 0.0) AS total_co2e,
                    COALESCE(SUM(p.cost_hi), 0.0) AS total_cost_hi
                FROM plans p
                INNER JOIN items i ON p.item_id = i.id
                WHERE i.session_id = ?
                """,
                (sid,),
            ).fetchone()
        else:
            item_rows = conn.execute(
                """
                SELECT id, condition_json, created_at
                FROM items
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            totals_row = conn.execute(
                """
                SELECT
                    COUNT(id) AS plans_count,
                    COALESCE(SUM(co2e_saved_kg), 0.0) AS total_co2e,
                    COALESCE(SUM(cost_hi), 0.0) AS total_cost_hi
                FROM plans
                """
            ).fetchone()

        items_out: list[dict] = []
        for row in item_rows:
            cond = json.loads(row["condition_json"])
            chosen_row = conn.execute(
                """
                SELECT idea_json
                FROM ideas
                WHERE item_id = ? AND selected = 1
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (row["id"],),
            ).fetchone()
            chosen_title = None
            if chosen_row is not None:
                chosen_title = json.loads(chosen_row["idea_json"]).get("title")

            items_out.append(
                {
                    "id": row["id"],
                    "object": cond.get("object", ""),
                    "date": row["created_at"],
                    "chosen_idea_title": chosen_title,
                }
            )

    return {
        "session_id": session_id,
        "items": items_out,
        "totals": {
            "plans": int(totals_row["plans_count"]) if totals_row else 0,
            "co2e_saved_kg": round(float(totals_row["total_co2e"]), 2) if totals_row else 0.0,
            "cost_hi": round(float(totals_row["total_cost_hi"]), 2) if totals_row else 0.0,
        },
    }
