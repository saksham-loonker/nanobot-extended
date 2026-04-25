"""SQLite-backed memory store for persistent facts."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nanobot.utils.helpers import ensure_dir


DEFAULT_MEMORY_DB = Path.home() / ".nanobot" / "memory" / "store.db"


@dataclass
class MemoryItem:
    key: str
    value: str
    tags: str


class MemoryDB:
    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or DEFAULT_MEMORY_DB
        ensure_dir(self.db_path.parent)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    tags TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_tags ON memories(tags)"
            )

    def remember(self, key: str, value: str, tags: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO memories (key, value, tags)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value=excluded.value,
                    tags=excluded.tags,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (key, value, tags),
            )

    def recall(self, key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM memories WHERE key = ?", (key,)).fetchone()
        return dict(row) if row else None

    def forget(self, key: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE key = ?", (key,))
        return cur.rowcount > 0

    def search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        like = f"%{query}%"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM memories
                WHERE key LIKE ? OR value LIKE ? OR tags LIKE ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (like, like, like, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_all(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
