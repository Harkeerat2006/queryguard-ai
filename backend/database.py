"""SQLite connection helpers with strict read-only URI mode for agent queries."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from urllib.parse import quote

from backend.config import DB_PATH


def get_readonly_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open SQLite in strict read-only URI mode so mutations are impossible at the engine level."""
    target = (db_path or DB_PATH).resolve()
    encoded = quote(target.as_posix(), safe="/:")
    uri = f"file:{encoded}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def get_readwrite_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open SQLite for seeding and incident state updates only (never exposed to agent SQL tool)."""
    target = (db_path or DB_PATH).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn
