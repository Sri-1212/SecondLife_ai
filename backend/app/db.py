"""SQLite database connection and schema helpers."""

import json
import logging
from pathlib import Path
import sqlite3
import uuid

logger = logging.getLogger("secondlife.db")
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
                user_id TEXT,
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
                features_json TEXT NOT NULL DEFAULT '{}',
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
                session_id TEXT NOT NULL DEFAULT '',
                item_id TEXT NOT NULL,
                idea_id TEXT NOT NULL,
                rating INTEGER NOT NULL,
                built INTEGER NOT NULL DEFAULT 0,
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
                agent TEXT NOT NULL DEFAULT '',
                model TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                latency_ms REAL NOT NULL DEFAULT 0.0,
                ok INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('citizen', 'partner')),
                org_name TEXT,
                org_type TEXT CHECK(org_type IN ('ngo', 'recycler', 'buyer') OR org_type IS NULL),
                city TEXT NOT NULL DEFAULT '',
                verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS listings (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                item_id TEXT NOT NULL,
                path TEXT NOT NULL CHECK(path IN ('donate', 'sell', 'recycle')),
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                city TEXT NOT NULL,
                price_expected_inr REAL,
                co2e_saved_kg REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'claimed', 'completed', 'cancelled')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS offers (
                id TEXT PRIMARY KEY,
                listing_id TEXT NOT NULL,
                partner_id TEXT NOT NULL,
                message TEXT NOT NULL DEFAULT '',
                offer_price_inr REAL,
                contact_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'rejected')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        # Add columns cleanly if upgrading an existing local secondlife.db.
        item_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(items)").fetchall()
        }
        if "user_id" not in item_cols:
            conn.execute("ALTER TABLE items ADD COLUMN user_id TEXT")
        idea_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(ideas)").fetchall()
        }
        if "features_json" not in idea_cols:
            conn.execute(
                "ALTER TABLE ideas ADD COLUMN features_json TEXT NOT NULL DEFAULT '{}'"
            )

        feedback_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(feedback)").fetchall()
        }
        if "session_id" not in feedback_cols:
            conn.execute(
                "ALTER TABLE feedback ADD COLUMN session_id TEXT NOT NULL DEFAULT ''"
            )
        if "built" not in feedback_cols:
            conn.execute(
                "ALTER TABLE feedback ADD COLUMN built INTEGER NOT NULL DEFAULT 0"
            )

        llm_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(llm_calls)").fetchall()
        }
        if "agent" not in llm_cols:
            conn.execute(
                "ALTER TABLE llm_calls ADD COLUMN agent TEXT NOT NULL DEFAULT ''"
            )
        if "ok" not in llm_cols:
            conn.execute(
                "ALTER TABLE llm_calls ADD COLUMN ok INTEGER NOT NULL DEFAULT 1"
            )


def insert_item(
    item_id: str,
    session_id: str,
    image_path: str,
    condition_json: str,
    hazard_json: str = "{}",
    user_id: str | None = None,
) -> None:
    """Insert an analyzed object record into the items table."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO items (id, session_id, user_id, image_path, condition_json, hazard_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (item_id, session_id, user_id, image_path, condition_json, hazard_json),
        )


def create_user(
    email: str,
    password_hash: str,
    role: str,
    city: str = "",
    org_name: str | None = None,
    org_type: str | None = None,
    verified: int | bool = 0,
    user_id: str | None = None,
) -> dict:
    """Insert a citizen or partner user row and return the created record."""
    uid = user_id or str(uuid.uuid4())
    normalized_email = email.strip().lower()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (id, email, password_hash, role, org_name, org_type, city, verified)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                normalized_email,
                password_hash,
                role,
                org_name.strip() if isinstance(org_name, str) and org_name.strip() else None,
                org_type,
                city.strip(),
                1 if verified else 0,
            ),
        )
    created = get_user(uid)
    assert created is not None
    return created


def get_user_by_email(email: str) -> dict | None:
    """Fetch a user row by normalized email, or return None if not found."""
    normalized_email = email.strip().lower()
    if not normalized_email:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = ?",
            (normalized_email,),
        ).fetchone()
    return dict(row) if row is not None else None


def get_user(user_id: str) -> dict | None:
    """Fetch a user row by ID, or return None if not found."""
    if not user_id or not user_id.strip():
        return None
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id.strip(),)).fetchone()
    return dict(row) if row is not None else None


def set_user_verified(email: str, verified: bool = True) -> dict | None:
    """Update a user's verified flag by email and return the updated record."""
    normalized_email = email.strip().lower()
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET verified = ? WHERE LOWER(email) = ?",
            (1 if verified else 0, normalized_email),
        )
    return get_user_by_email(normalized_email)


def get_item(item_id: str) -> dict | None:
    """Fetch an item row by ID from SQLite, or return None if missing."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row is not None else None


def save_ideas(
    item_id: str,
    ideas: list,
    scores: list[float] | None = None,
    features_list: list[dict[str, float]] | None = None,
) -> None:
    """Replace and store candidate ideas, scores, and PFAR features for an item."""
    with get_connection() as conn:
        conn.execute("DELETE FROM ideas WHERE item_id = ?", (item_id,))
        for idx, idea in enumerate(ideas):
            score = scores[idx] if scores and idx < len(scores) else 0.0
            feats = features_list[idx] if features_list and idx < len(features_list) else {}
            row_id = f"{item_id}__{idea.id}"
            conn.execute(
                """
                INSERT INTO ideas (id, item_id, idea_json, score, features_json, selected)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (row_id, item_id, idea.model_dump_json(), float(score), json.dumps(feats)),
            )


def get_idea_features(item_id: str, idea_id: str) -> dict[str, float]:
    """Return stored PFAR feature_scores dict for a candidate idea, or {} if missing."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT features_json FROM ideas WHERE id = ? AND item_id = ?",
            (f"{item_id}__{idea_id}", item_id),
        ).fetchone()
    if row is None or not row["features_json"]:
        return {}
    data = json.loads(row["features_json"])
    return data if isinstance(data, dict) else {}


def get_user_weights(session_id: str) -> dict[str, float] | None:
    """Load saved PFAR weights for a session from user_weights, or None if not set."""
    if not session_id or not session_id.strip():
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT weights_json FROM user_weights WHERE id = ?",
            (session_id.strip(),),
        ).fetchone()
    if row is None or not row["weights_json"]:
        return None
    data = json.loads(row["weights_json"])
    return {str(k): float(v) for k, v in data.items()} if isinstance(data, dict) else None


def save_user_weights(session_id: str, weights: dict[str, float]) -> None:
    """Insert or update learned PFAR weights for a session in user_weights."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO user_weights (id, weights_json, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                weights_json = excluded.weights_json,
                updated_at = CURRENT_TIMESTAMP
            """,
            (session_id.strip(), json.dumps(weights)),
        )


def get_session_mean_rating(session_id: str) -> float:
    """Return the running mean rating for a session, or 3.0 if no prior ratings exist."""
    if not session_id or not session_id.strip():
        return 3.0
    with get_connection() as conn:
        row = conn.execute(
            "SELECT AVG(rating) AS avg_rating, COUNT(*) AS cnt FROM feedback WHERE session_id = ?",
            (session_id.strip(),),
        ).fetchone()
    if row is None or int(row["cnt"] or 0) == 0 or row["avg_rating"] is None:
        return 3.0
    return float(row["avg_rating"])


def save_feedback(
    feedback_id: str,
    session_id: str,
    item_id: str,
    idea_id: str,
    rating: int,
    built: bool = False,
    comment: str = "",
) -> None:
    """Persist a user rating and built flag in the feedback table."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO feedback (id, session_id, item_id, idea_id, rating, built, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (feedback_id, session_id.strip(), item_id, idea_id, int(rating), int(bool(built)), comment),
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


def log_llm_call(
    agent: str,
    model: str,
    latency_ms: float,
    ok: bool,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> None:
    """Persist an LLM call record (agent, latency, ok) to the llm_calls table."""
    resolved_agent = (agent or "unknown").strip() or "unknown"
    params = (
        str(uuid.uuid4()),
        resolved_agent,
        resolved_agent,
        model,
        int(prompt_tokens),
        int(completion_tokens),
        round(float(latency_ms), 3),
        1 if ok else 0,
    )
    sql = """
        INSERT INTO llm_calls (id, stage, agent, model, prompt_tokens, completion_tokens, latency_ms, ok)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    try:
        with get_connection() as conn:
            conn.execute(sql, params)
    except sqlite3.OperationalError:
        try:
            init_db()
            with get_connection() as conn:
                conn.execute(sql, params)
        except sqlite3.Error as exc:
            logger.warning("Failed to log llm_call to SQLite: %s", exc)
    except sqlite3.Error as exc:
        logger.warning("Failed to log llm_call to SQLite: %s", exc)


def get_llm_metrics() -> dict:
    """Return average latency and call counts per agent from the llm_calls table."""
    sql = """
        SELECT
            COALESCE(NULLIF(agent, ''), stage) AS agent_name,
            COUNT(*) AS calls,
            SUM(CASE WHEN ok = 1 THEN 1 ELSE 0 END) AS ok_calls,
            ROUND(AVG(latency_ms), 2) AS avg_latency_ms
        FROM llm_calls
        GROUP BY COALESCE(NULLIF(agent, ''), stage)
        ORDER BY agent_name ASC
    """
    try:
        with get_connection() as conn:
            rows = conn.execute(sql).fetchall()
    except sqlite3.OperationalError:
        init_db()
        with get_connection() as conn:
            rows = conn.execute(sql).fetchall()

    agents = [
        {
            "agent": row["agent_name"],
            "calls": int(row["calls"]),
            "ok_calls": int(row["ok_calls"] or 0),
            "avg_latency_ms": round(float(row["avg_latency_ms"] or 0.0), 2),
        }
        for row in rows
    ]
    return {
        "agents": agents,
        "avg_latency_ms": {item["agent"]: item["avg_latency_ms"] for item in agents},
    }
