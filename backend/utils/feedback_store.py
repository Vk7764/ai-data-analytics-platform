# backend/utils/feedback_store.py
import datetime
import sqlite3
from typing import Any, Dict, List

from backend.database.dataset_store import DB_PATH, configure_sqlite_connection


def _get_connection() -> sqlite3.Connection:
    conn = configure_sqlite_connection(sqlite3.connect(DB_PATH, timeout=30))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS feedback ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, category TEXT, "
        "message TEXT, page TEXT, created_at TEXT)"
    )
    return conn


def save_feedback(user_id: str, category: str, message: str, page: str) -> None:
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat()
    conn = _get_connection()
    try:
        conn.execute(
            "INSERT INTO feedback (user_id, category, message, page, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, category, message, page, now),
        )
        conn.commit()
    finally:
        conn.close()


def list_feedback(limit: int = 100) -> List[Dict[str, Any]]:
    conn = _get_connection()
    try:
        rows = conn.execute(
            "SELECT id, user_id, category, message, page, created_at FROM feedback ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [
            {"id": r[0], "user_id": r[1], "category": r[2], "message": r[3], "page": r[4], "created_at": r[5]}
            for r in rows
        ]
    finally:
        conn.close()