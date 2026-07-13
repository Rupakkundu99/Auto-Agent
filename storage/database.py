"""SQLite persistence for processed emails, tasks, and scrapes.

Uses the stdlib ``sqlite3`` module (no ORM) for zero extra dependencies.
The schema is created lazily on first use via :meth:`Database.init_schema`.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from auto.logging_config import get_logger
from auto.storage.models import ActionItem

logger = get_logger(__name__)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Thin wrapper around a SQLite connection."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        # check_same_thread=False so Streamlit (multi-thread) can share it.
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.init_schema()

    # ------------------------------------------------------------------ #
    # Schema
    # ------------------------------------------------------------------ #
    def init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS processed_emails (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                uid         TEXT UNIQUE,
                sender      TEXT,
                subject     TEXT,
                summary     TEXT,
                status      TEXT DEFAULT 'todo',
                processed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                source      TEXT,          -- 'email' | 'scrape' | 'manual'
                source_ref  TEXT,          -- e.g. email uid / url
                title       TEXT NOT NULL,
                description TEXT,
                due_date    TEXT,
                priority    TEXT,
                status      TEXT,
                backend     TEXT,          -- 'todoist' | 'notion' | 'local'
                external_id TEXT,          -- id returned by the backend
                created_at  TEXT
            );

            CREATE TABLE IF NOT EXISTS scrapes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                url         TEXT,
                instructions TEXT,
                summary     TEXT,
                row_count   INTEGER,
                csv_path    TEXT,
                created_at  TEXT
            );

            CREATE TABLE IF NOT EXISTS scrape_rows (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                scrape_id   INTEGER,
                data_json   TEXT,
                FOREIGN KEY (scrape_id) REFERENCES scrapes (id)
            );
            """
        )
        self.conn.commit()

    # ------------------------------------------------------------------ #
    # Processed emails
    # ------------------------------------------------------------------ #
    def email_already_processed(self, uid: str) -> bool:
        cur = self.conn.execute(
            "SELECT 1 FROM processed_emails WHERE uid = ?", (uid,)
        )
        return cur.fetchone() is not None

    def record_email(
        self, *, uid: str, sender: str, subject: str, summary: str,
        status: str = "todo",
    ) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO processed_emails (uid, sender, subject, summary, status, processed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(uid) DO UPDATE SET
                summary=excluded.summary, status=excluded.status,
                processed_at=excluded.processed_at
            """,
            (uid, sender, subject, summary, status, _utcnow()),
        )
        self.conn.commit()
        return cur.lastrowid or 0

    # ------------------------------------------------------------------ #
    # Tasks
    # ------------------------------------------------------------------ #
    def record_task(
        self,
        item: ActionItem,
        *,
        source: str,
        source_ref: str,
        backend: str,
        external_id: Optional[str] = None,
    ) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO tasks
                (source, source_ref, title, description, due_date, priority,
                 status, backend, external_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                source,
                source_ref,
                item.title,
                item.description,
                item.due_date,
                item.priority.value,
                item.status.value,
                backend,
                external_id,
                _utcnow(),
            ),
        )
        self.conn.commit()
        return cur.lastrowid or 0

    def update_task_status(self, task_id: int, status: str) -> None:
        self.conn.execute(
            "UPDATE tasks SET status = ? WHERE id = ?", (status, task_id)
        )
        self.conn.commit()

    # ------------------------------------------------------------------ #
    # Scrapes
    # ------------------------------------------------------------------ #
    def record_scrape(
        self,
        *,
        url: str,
        instructions: str,
        summary: str,
        rows: Iterable[dict[str, Any]],
        csv_path: Optional[str] = None,
    ) -> int:
        rows = list(rows)
        cur = self.conn.execute(
            """
            INSERT INTO scrapes (url, instructions, summary, row_count, csv_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (url, instructions, summary, len(rows), csv_path, _utcnow()),
        )
        scrape_id = cur.lastrowid or 0
        self.conn.executemany(
            "INSERT INTO scrape_rows (scrape_id, data_json) VALUES (?, ?)",
            [(scrape_id, json.dumps(row, ensure_ascii=False)) for row in rows],
        )
        self.conn.commit()
        return scrape_id

    # ------------------------------------------------------------------ #
    # Generic read helpers (used by the dashboard / CLI listings)
    # ------------------------------------------------------------------ #
    def fetch_all(self, query: str, params: tuple = ()) -> list[dict[str, Any]]:
        cur = self.conn.execute(query, params)
        return [dict(row) for row in cur.fetchall()]

    def close(self) -> None:
        self.conn.close()
