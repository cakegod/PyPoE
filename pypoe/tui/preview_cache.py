"""Disposable TUI cache. Never used for CLI exports, verification, or writes."""

import asyncio
import hashlib
import os
import sqlite3
import time
from collections import OrderedDict
from contextlib import closing, suppress
from pathlib import Path
from typing import cast, final

_MAX_CACHE_BYTES = 4 * 1024 * 1024
_MAX_ENTRIES = 16
_CACHE_FIELDS = 2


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
            row = cast(
                "tuple[object, ...] | None",
                db.execute(
                    "SELECT value,digest FROM previews WHERE key=? AND stored>? AND length(value)<=4194304",
                    (_digest(key), int(time.time()) - days * 86400),
                ).fetchone(),
            )
            if (
                bool(row)
                and len(row) >= _CACHE_FIELDS
                and isinstance(row[0], bytes)
                and isinstance(row[1], bytes)
                and hashlib.sha256(row[0]).digest() == row[1]
            ):
                return row[0]
    except OSError, sqlite3.Error:
        pass
    return None


def _write(path: Path, key: str, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(path, timeout=0.3)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS previews (key TEXT PRIMARY KEY, stored INTEGER,value BLOB,digest BLOB)"
        ).close()
        db.execute(
            "INSERT OR REPLACE INTO previews VALUES (?,?,?,?)",
            (_digest(key), int(time.time()), value, hashlib.sha256(value).digest()),
        ).close()
        # Keep the most recent 128 MiB at most. SQLite reuses freed pages.
        db.execute(
            "DELETE FROM previews WHERE rowid IN (SELECT id FROM (SELECT rowid AS id, SUM(length(value)) OVER (ORDER BY rowid DESC) AS bytes FROM previews) WHERE bytes>134217728)"
        ).close()


def put(key: str, value: bytes) -> None:
    if not bool(value) or len(value) > _MAX_CACHE_BYTES:
        return
    with suppress(OSError, sqlite3.Error):
        _write(_path(), key, value)


@final
class Writer:
    """One writer per session. A busy cache may drop old, unstarted writes."""

    def __init__(self) -> None:
        self.queue: OrderedDict[str, bytes] = OrderedDict()
        self.task: asyncio.Task[None] | None = None

    def submit(self, key: str, data: bytes) -> None:
        if not bool(data) or len(data) > _MAX_CACHE_BYTES:
            return
        self.queue[key] = data
        self.queue.move_to_end(key)
        if len(self.queue) > _MAX_ENTRIES:
            del self.queue[next(iter(self.queue))]
        if not bool(self.task) or self.task.done():
            self.task = asyncio.create_task(self._flush())

    async def _flush(self) -> None:
        while bool(self.queue):
            key, data = self.queue.popitem(last=False)
            await asyncio.to_thread(put, key, data)

    async def close(self) -> None:
        if bool(self.task):
            await self.task
