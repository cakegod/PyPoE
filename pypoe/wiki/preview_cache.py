"""Short-lived, preview-only indexes. Never substitute them for publish checks."""

import sqlite3
from collections.abc import Mapping, Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import TypeGuard, cast
lazy from pathlib import Path

import msgspec

from pypoe.support.guards import is_object_tuple
from pypoe.wiki.request_api import send_request


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


ROW_COLUMNS = 3


def _is_three_tuple(value: object) -> TypeGuard[tuple[object, object, object]]:
    return is_object_tuple(value) and len(value) == ROW_COLUMNS


def _cached_row(path: Path, ns: int, owner: str) -> tuple[object, object, object] | None:
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path)) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='preview_indexes'"
        ).fetchone():
            return None
        raw_row: object = cast(
            "object",
            db.execute(
                "SELECT timestamp, digest, data FROM preview_indexes WHERE ns=? AND owner=?",
                (ns, owner),
            ).fetchone(),
        )
    return raw_row if _is_three_tuple(raw_row) else None


def _decode_payload(
    timestamp: str, payload: bytes
) -> tuple[dict[str, object] | list[object], datetime] | None:
    try:
        start = datetime.fromisoformat(timestamp)
        if start.tzinfo is None or datetime.now(UTC) - start > timedelta(minutes=15):
            return None
        data = msgspec.json.decode(payload, type=dict[str, object] | list[object])
    except ValueError, TypeError:
        return None
    return data, start


def _valid_payload(
    timestamp: object, digest: object, payload: object
) -> tuple[dict[str, object] | list[object], datetime, str] | None:
    if not isinstance(timestamp, str) or not isinstance(digest, str):
        return None
    if not isinstance(payload, bytes) or sha256(payload).hexdigest() != digest:
        return None
    decoded = _decode_payload(timestamp, payload)
    return None if decoded is None else (*decoded, timestamp)


def _quiet_change(change: object, ns: int) -> bool:
    return (
        _is_mapping(change)
        and change.get("type") in {"edit", "new"}
        and type(change.get("ns")) is int
        and change["ns"] != ns
    )


def _age_ok(now: str, start: datetime) -> bool:
    try:
        age = datetime.fromisoformat(now) - start
    except ValueError, TypeError:
        return False
    return timedelta(0) <= age <= timedelta(minutes=15)


def _quiet_result(result: Mapping[object, object], raw_changes: object) -> bool:
    return (
        result.get("batchcomplete") is True
        and "continue" not in result
        and not result.get("warnings")
        and _is_list(raw_changes)
    )


def _quiet_changes(raw_changes: object, ns: int) -> bool:
    return _is_list(raw_changes) and all(_quiet_change(change, ns) for change in raw_changes)


def _validate_response(result: object, start: datetime, ns: int) -> str | None:
    if not _is_mapping(result):
        return None
    now = result.get("curtimestamp")
    if not isinstance(now, str):
        return None
    raw_query = result.get("query")
    raw_changes = raw_query.get("recentchanges") if _is_mapping(raw_query) else None
    if (
        not _age_ok(now, start)
        or not _quiet_result(result, raw_changes)
        or not _quiet_changes(raw_changes, ns)
    ):
        return None
    return now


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
        self, api: object, ns: int
    ) -> tuple[Mapping[str, object] | Sequence[object], str] | None:
        raw_row = _cached_row(self.path, ns, self.owner)
        if raw_row is None:
            return None
        timestamp, digest, payload = raw_row
        decoded = _valid_payload(timestamp, digest, payload)
        if decoded is None:
            return None
        data, start, cached_timestamp = decoded
        # Do not filter by namespace on the server: a move into the namespace
        # can be logged under its old title. Hidden and unknown events invalidate.
        result = send_request(
            api,
            "GET",
            action="query",
            list="recentchanges",
            rcend=cached_timestamp,
            rcdir="older",
            rcprop="title|timestamp",
            rclimit=500,
            curtimestamp=1,
        )
        now = _validate_response(result, start, ns)
        if now is None:
            return None
        self.reused.append(ns)
        return data, now
