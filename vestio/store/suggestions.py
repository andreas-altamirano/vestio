"""
The suggestions store: where recommendations live so taste can accumulate.

Every time the agent suggests something, we can save it here. You thumb it up or
down. Over time this becomes a record of what actually lands with you - which
later queries read back so the agent stops re-pitching things you rejected and
leans toward what you liked. This is the seed of a taste model (the full version
is roadmapped as v2).

Stored in the same SQLite file as the wardrobe, separate table.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone


class Suggestions:
    def __init__(self, db_path: str = "wardrobe.db"):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS suggestions (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at  TEXT NOT NULL,
                    source      TEXT,        -- which query produced it: gaps/discover/...
                    item_type   TEXT,
                    color       TEXT,
                    brand       TEXT,
                    rationale   TEXT,        -- why the agent suggested it
                    feedback    TEXT DEFAULT 'none'  -- 'up' | 'down' | 'none'
                )
                """
            )

    def add(self, source: str, item_type: str, color: str = "",
            brand: str = "", rationale: str = "") -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO suggestions
                   (created_at, source, item_type, color, brand, rationale)
                   VALUES (?,?,?,?,?,?)""",
                (datetime.now(timezone.utc).isoformat(), source, item_type,
                 color, brand, rationale),
            )
            return cur.lastrowid

    def set_feedback(self, suggestion_id: int, feedback: str) -> bool:
        """feedback: 'up' or 'down'."""
        if feedback not in {"up", "down"}:
            raise ValueError("feedback must be 'up' or 'down'")
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE suggestions SET feedback = ? WHERE id = ?",
                (feedback, suggestion_id),
            )
            return cur.rowcount > 0

    def liked(self) -> list[dict]:
        return self._by_feedback("up")

    def disliked(self) -> list[dict]:
        return self._by_feedback("down")

    def _by_feedback(self, feedback: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM suggestions WHERE feedback = ? ORDER BY created_at DESC",
                (feedback,),
            ).fetchall()
            return [dict(r) for r in rows]

    def recent(self, limit: int = 20) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM suggestions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def taste_hint(self) -> str:
        """
        A compact summary of liked/disliked items to feed back into prompts, so
        future suggestions respect past feedback. Empty string if no feedback yet.
        """
        likes = self.liked()
        dislikes = self.disliked()
        if not likes and not dislikes:
            return ""
        parts = []
        if likes:
            parts.append("Previously liked: " +
                         ", ".join(f"{s['color']} {s['brand']} {s['item_type']}".strip()
                                   for s in likes[:10]))
        if dislikes:
            parts.append("Previously rejected (avoid re-pitching): " +
                         ", ".join(f"{s['color']} {s['brand']} {s['item_type']}".strip()
                                   for s in dislikes[:10]))
        return ". ".join(parts)
