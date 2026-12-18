"""SQLite connection and tables."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

# How long a writer waits for another one before "database is locked".
BUSY_TIMEOUT_SECONDS = 5.0


@contextmanager
def connect(db_path: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path, timeout=BUSY_TIMEOUT_SECONDS)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: str) -> None:
    with connect(db_path) as conn:
        # Readers of /results do not block /events and the other way round; the mode is stored in the file.
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS experiments (
                numeric_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                variants TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS assignments (
                experiment_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                variant TEXT NOT NULL,
                assigned_at TEXT NOT NULL,
                PRIMARY KEY (experiment_id, user_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        # /results looks events up by experiment and user; without the index it reads every event there is.
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_events_lookup "
            "ON events (experiment_id, event_type, user_id, created_at)"
        )
