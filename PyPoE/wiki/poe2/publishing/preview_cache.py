"""Short-lived, preview-only indexes. Never substitute them for publish checks."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PyPoE.wiki.poe2.publishing.update_api import WikiAPI


class PreviewCache:
    """Avoid relisting thousands of titles when a complete change feed is quiet."""

    def __init__(self, path: Path, account: str) -> None:
        self.path = path
        self.owner = sha256(account.encode()).hexdigest()
        self.reused: list[int] = []

    def store(self, ns: int, timestamp: str, data: dict | list) -> None:
        # Save only after the whole paginated read. The timestamp precedes
        # the first batch, so changes during pagination also invalidate it.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False).encode()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS preview_indexes (
                ns INTEGER PRIMARY KEY, owner TEXT, timestamp TEXT, digest TEXT, data BLOB
            )""")
            db.execute(
                "INSERT OR REPLACE INTO preview_indexes VALUES(?,?,?,?,?)",
                (ns, self.owner, timestamp, sha256(payload).hexdigest(), payload),
            )

    def load(self, api: "WikiAPI", ns: int) -> tuple[dict | list, str] | None:
        if not self.path.is_file():
            return None
        with closing(sqlite3.connect(self.path)) as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='preview_indexes'"
            ).fetchone():
                return None
            row = db.execute(
                "SELECT timestamp, digest, data FROM preview_indexes WHERE ns=? AND owner=?",
                (ns, self.owner),
            ).fetchone()
        if not row:
            return None
        timestamp, digest, payload = row
        if not isinstance(payload, bytes) or sha256(payload).hexdigest() != digest:
            return None
        try:
            start = datetime.fromisoformat(timestamp)
            if start.tzinfo is None or datetime.now(UTC) - start > timedelta(minutes=15):
                return None
            data = json.loads(payload)
        except (ValueError, TypeError):
            return None
        # Do not filter by namespace on the server: a move into the namespace
        # can be logged under its old title. Hidden and unknown events invalidate.
        result = api._request(
            "GET",
            action="query",
            list="recentchanges",
            rcend=timestamp,
            rcdir="older",
            rcprop="title|timestamp",
            rclimit=500,
            curtimestamp=1,
        )
        now = result.get("curtimestamp")
        if not isinstance(now, str):
            return None
        changes = result.get("query", {}).get("recentchanges")
        try:
            age = datetime.fromisoformat(now) - start
        except (ValueError, TypeError):
            return None
        if (
            not timedelta(0) <= age <= timedelta(minutes=15)
            or result.get("batchcomplete") is not True
            or "continue" in result
            or result.get("warnings")
            or not isinstance(changes, list)
            or any(
                not isinstance(change, dict)
                or change.get("type") not in {"edit", "new"}
                or type(change.get("ns")) is not int
                or change["ns"] == ns
                for change in changes
            )
        ):
            return None
        self.reused.append(ns)
        return data, now
