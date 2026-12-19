"""Short-lived, preview-only indexes. Never substitute them for publish checks."""

import sqlite3
from collections.abc import Mapping, Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Protocol, TypeGuard, cast

import msgspec


class _RequestAPI(Protocol):
    def request(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]: ...


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


ROW_COLUMNS = 3


def _is_three_tuple(value: object) -> TypeGuard[tuple[object, object, object]]:
    return isinstance(value, tuple) and len(cast("tuple[object, ...]", value)) == ROW_COLUMNS


class PreviewCache:
    """Avoid relisting thousands of titles when a complete change feed is quiet."""

    path: Path
    owner: str
    reused: list[int]

    def __init__(self, path: Path, account: str) -> None:
        self.path = path
        self.owner = sha256(account.encode()).hexdigest()
        self.reused = []

    def store(self, ns: int, timestamp: str, data: Mapping[str, object] | Sequence[object]) -> None:
        # Save only after the whole paginated read. The timestamp precedes
        # the first batch, so changes during pagination also invalidate it.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = msgspec.json.encode(data)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS preview_indexes (
                ns INTEGER PRIMARY KEY, owner TEXT, timestamp TEXT, digest TEXT, data BLOB
            )""").close()
            db.execute(
                "INSERT OR REPLACE INTO preview_indexes VALUES(?,?,?,?,?)",
                (ns, self.owner, timestamp, sha256(payload).hexdigest(), payload),
            ).close()

    def load(
        self, api: _RequestAPI, ns: int
    ) -> tuple[Mapping[str, object] | Sequence[object], str] | None:
        if not self.path.is_file():
            return None
        with closing(sqlite3.connect(self.path)) as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='preview_indexes'"
            ).fetchone():
                return None
            raw_row: object = cast(
                "object",
                db.execute(
                    "SELECT timestamp, digest, data FROM preview_indexes WHERE ns=? AND owner=?",
                    (ns, self.owner),
                ).fetchone(),
            )
        if not _is_three_tuple(raw_row):
            return None
        timestamp, digest, payload = raw_row
        if not isinstance(timestamp, str) or not isinstance(digest, str):
            return None
        if not isinstance(payload, bytes) or sha256(payload).hexdigest() != digest:
            return None
        try:
            start = datetime.fromisoformat(timestamp)
            if start.tzinfo is None or datetime.now(UTC) - start > timedelta(minutes=15):
                return None
            data = msgspec.json.decode(payload, type=dict[str, object] | list[object])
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
        raw_query = result.get("query")
        raw_changes = raw_query.get("recentchanges") if _is_mapping(raw_query) else None
        try:
            age = datetime.fromisoformat(now) - start
        except (ValueError, TypeError):
            return None
        if (
            not timedelta(0) <= age <= timedelta(minutes=15)
            or result.get("batchcomplete") is not True
            or "continue" in result
            or result.get("warnings")
            or not _is_list(raw_changes)
            or any(
                not _is_mapping(change)
                or change.get("type") not in {"edit", "new"}
                or type(change.get("ns")) is not int
                or change["ns"] == ns
                for change in raw_changes
            )
        ):
            return None
        self.reused.append(ns)
        return data, now
