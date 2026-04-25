"""SQLite-backed email store for Gmail integration."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nanobot.utils.helpers import ensure_dir


DEFAULT_DB_PATH = Path.home() / ".nanobot" / "gmail" / "store.db"


@dataclass
class EmailRecord:
    id: str
    thread_id: str
    subject: str
    sender: str
    recipient: str
    date: str
    snippet: str
    body: str
    labels: list[str]
    category: str
    message_id_header: str
    references: str
    in_reply_to: str
    internal_date: str
    raw: dict[str, Any]


class EmailStore:
    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or DEFAULT_DB_PATH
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
                CREATE TABLE IF NOT EXISTS emails (
                    id TEXT PRIMARY KEY,
                    thread_id TEXT,
                    subject TEXT,
                    sender TEXT,
                    recipient TEXT,
                    date TEXT,
                    snippet TEXT,
                    body TEXT,
                    labels TEXT,
                    category TEXT,
                    message_id_header TEXT,
                    "references" TEXT,
                    in_reply_to TEXT,
                    internal_date TEXT,
                    raw_json TEXT,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_emails_category ON emails(category)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_emails_thread ON emails(thread_id)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS drafts (
                    draft_id TEXT PRIMARY KEY,
                    message_id TEXT,
                    thread_id TEXT,
                    to_addr TEXT,
                    subject TEXT,
                    body TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def upsert_email(self, record: EmailRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO emails (
                    id, thread_id, subject, sender, recipient, date, snippet, body,
                    labels, category, message_id_header, "references", in_reply_to,
                    internal_date, raw_json, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                    thread_id=excluded.thread_id,
                    subject=excluded.subject,
                    sender=excluded.sender,
                    recipient=excluded.recipient,
                    date=excluded.date,
                    snippet=excluded.snippet,
                    body=excluded.body,
                    labels=excluded.labels,
                    category=excluded.category,
                    message_id_header=excluded.message_id_header,
                    "references"=excluded."references",
                    in_reply_to=excluded.in_reply_to,
                    internal_date=excluded.internal_date,
                    raw_json=excluded.raw_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    record.id,
                    record.thread_id,
                    record.subject,
                    record.sender,
                    record.recipient,
                    record.date,
                    record.snippet,
                    record.body,
                    json.dumps(record.labels),
                    record.category,
                    record.message_id_header,
                    record.references,
                    record.in_reply_to,
                    record.internal_date,
                    json.dumps(record.raw),
                ),
            )

    def has_message(self, message_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM emails WHERE id = ?", (message_id,)).fetchone()
        return row is not None

    def get_email(self, message_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM emails WHERE id = ?", (message_id,)).fetchone()
        return dict(row) if row else None

    def list_emails(
        self,
        category: str | None = None,
        limit: int = 50,
        offset: int = 0,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM emails"
        params: list[Any] = []
        clauses = []
        if category:
            clauses.append("category = ?")
            params.append(category)
        if search:
            clauses.append("(subject LIKE ? OR sender LIKE ? OR snippet LIKE ?)")
            like = f"%{search}%"
            params.extend([like, like, like])
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY internal_date DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def list_categories(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT category, COUNT(*) as count FROM emails GROUP BY category"
            ).fetchall()
        return [dict(r) for r in rows]

    def save_draft(self, draft_id: str, message_id: str, thread_id: str, to_addr: str, subject: str, body: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO drafts (draft_id, message_id, thread_id, to_addr, subject, body)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(draft_id) DO UPDATE SET
                    message_id=excluded.message_id,
                    thread_id=excluded.thread_id,
                    to_addr=excluded.to_addr,
                    subject=excluded.subject,
                    body=excluded.body
                """,
                (draft_id, message_id, thread_id, to_addr, subject, body),
            )

    def list_drafts(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM drafts ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
