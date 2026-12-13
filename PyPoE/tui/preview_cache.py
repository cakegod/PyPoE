"""Disposable TUI cache. Never used for CLI exports, verification, or writes."""

import hashlib
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path


def _path() -> Path:
    return Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "pypoe" / "tui.sqlite3"


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def get(key: str, *, days: int = 7) -> bytes | None:
    try:
        path = _path()
        if not path.is_file():
            return None
        with closing(
            sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.1)
        ) as db:
            row = db.execute(
                "SELECT value,digest FROM previews WHERE key=? AND stored>? AND length(value)<=4194304",
                (_digest(key), int(time.time()) - days * 86400),
            ).fetchone()
            if row and isinstance(row[0], bytes) and hashlib.sha256(row[0]).digest() == row[1]:
                return row[0]
    except (OSError, sqlite3.Error):
        pass
    return None


def put(key: str, value: bytes) -> None:
    if not value or len(value) > 4194304:
        return
    try:
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(sqlite3.connect(path, timeout=0.3)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS previews (key TEXT PRIMARY KEY, stored INTEGER,value BLOB,digest BLOB)"
            )
            db.execute(
                "INSERT OR REPLACE INTO previews VALUES (?,?,?,?)",
                (_digest(key), int(time.time()), value, hashlib.sha256(value).digest()),
            )
            # Keep the most recent 128 MiB at most. SQLite reuses freed pages.
            db.execute(
                "DELETE FROM previews WHERE rowid IN (SELECT id FROM (SELECT rowid AS id, SUM(length(value)) OVER (ORDER BY rowid DESC) AS bytes FROM previews) WHERE bytes>134217728)"
            )
    except (OSError, sqlite3.Error):
        pass
