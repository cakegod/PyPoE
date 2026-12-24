"""Capture or replay exactly the eligible revisions in a saved refresh plan.

No discovery, login, wiki writes or inferred deletions. A newer or incomplete
response holds the entire refresh; successful artifacts retain raw API bytes.
"""

import argparse
import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import cast
lazy from collections.abc import Callable

from pypoe.support.invalid import invalid
from tools.wiki_archive import (
    HIDDEN,
    MAX_PAGE,
    MAX_SHARD,
    MAX_SHARDS,
    MAX_TOTAL,
    SITE,
    integer_field,
    sha_pin,
    strict_object,
    string_field,
    valid_model,
    valid_title,
    write_json,
)

PLAN_MAX = 16 * 1024**2
BATCH_PAGES = 20
MAX_TASKS = 100_000
CAPTURE_FORMAT = "maintainer.refresh_capture.v1"


@dataclass(frozen=True, slots=True)
class RefreshTarget:
    pageid: int
    title: str
    namespace: int
    revision: int
    timestamp: str


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        invalid("Expected object")
    result = cast("dict[str, object]", value)
    if HIDDEN.intersection(result):
        raise ValueError("Hidden or missing capture")
    return result


def _list(value: object) -> list[object]:
    if not isinstance(value, list):
        invalid("Expected array")
    return cast("list[object]", value)


def _positive(row: dict[str, object], key: str) -> int:
    result = integer_field(row, key)
    if not 0 < result < 2**63:
        raise ValueError(f"Invalid positive ID: {key}")
    return result


def _stamp(value: object) -> str:
    if (
        not isinstance(value, str)
        or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is None
    ):
        raise ValueError("Invalid UTC timestamp")
    _ = datetime.fromisoformat(value)
    return value


def _read(path: Path, limit: int) -> bytes:
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError(f"Invalid bounded source: {path}")
    return raw


@dataclass(frozen=True, slots=True)
class _Window:
    start: str
    end: str
    rcid: int


def _plan_scope(p: dict[str, object]) -> tuple[_Window, list[object]]:
    fixed = {
        "format": "maintainer.refresh_discovery.v1",
        "site": SITE,
        "site_binding": "declared",
        "retention_continuity": "not_established",
        "complete_namespace_claim": False,
        "publish_authorized": False,
        "window_gap": False,
        "older_window": False,
    }
    for key, value in fixed.items():
        if type(p.get(key)) is not type(value) or p[key] != value:
            raise ValueError(f"Refresh plan held: {key}")
    start = _stamp(p.get("window_start"))
    end = _stamp(p.get("window_end"))
    prior = _object(p.get("prior_cursor"))
    nxt = _object(p.get("next_cursor"))
    through = _stamp(prior.get("through"))
    prev_rcid = integer_field(prior, "rcid")
    next_rcid = integer_field(nxt, "rcid")
    if not start <= through <= end or nxt.get("through") != end or not 0 <= prev_rcid <= next_rcid:
        raise ValueError("Inconsistent refresh cursors")
    pins = [sha_pin(pin) for pin in _list(p.get("capture_sha256"))]
    if not 1 <= len(pins) <= MAX_SHARDS or len(pins) != len(set(pins)):
        raise ValueError("Invalid discovery pins")
    coverage = _object(p.get("coverage"))
    rows = _list(p.get("tasks"))
    if (
        coverage.get("terminal_response") is not True
        or integer_field(coverage, "omitted_tasks") != 0
        or integer_field(coverage, "included_tasks") != len(rows)
        or len(rows) > MAX_TASKS
    ):
        raise ValueError("Discovery incomplete")
    return _Window(start, end, next_rcid), rows


def _prior_revision(row: dict[str, object], t: RefreshTarget) -> int:
    keys = (
        "prior_pageid",
        "prior_revision",
        "prior_namespace",
        "prior_title",
        "prior_content_sha256",
    )
    if all(key in row and row[key] is None for key in keys):
        return 0
    old_revision = _positive(row, "prior_revision")
    if (
        _positive(row, "prior_pageid") != t.pageid
        or integer_field(row, "prior_namespace") != t.namespace
        or string_field(row, "prior_title") != t.title
    ):
        raise ValueError("Prior identity mismatch")
    _ = sha_pin(row.get("prior_content_sha256"))
    return old_revision


def _task_time(row: dict[str, object], scope: _Window, when: str) -> None:
    first = _stamp(row.get("first_observed_timestamp"))
    last = _stamp(row.get("last_observed_timestamp"))
    low_id = _positive(row, "first_rcid")
    high_id = _positive(row, "last_rcid")
    if not scope.start <= first <= when <= last <= scope.end or not low_id <= high_id <= scope.rcid:
        raise ValueError("Held or conflicting refresh task")


def _task_target(row: dict[str, object], scope: _Window) -> tuple[RefreshTarget, bool]:
    t = RefreshTarget(
        _positive(row, "pageid"),
        string_field(row, "last_observed_title"),
        integer_field(row, "last_observed_namespace"),
        _positive(row, "highest_observed_revision"),
        _stamp(row.get("highest_revision_timestamp")),
    )
    if (
        not valid_title(t.title, t.namespace)
        or row.get("review_only") is not True
        or row.get("generation_chain_ok") is not True
        or any(
            k not in row or row[k] is not None
            for k in ("last_observed_move_target", "move_target_namespace")
        )
    ):
        raise ValueError("Held or conflicting refresh task")
    _task_time(row, scope, t.timestamp)
    kinds = _list(row.get("event_kinds"))
    allowed = {"edit", "new"}
    if (
        not kinds
        or len(kinds) > len(allowed)
        or any(not isinstance(k, str) or k not in allowed for k in kinds)
    ):
        raise ValueError("Held or conflicting refresh task")
    if kinds in (["edit", "edit"], ["new", "new"]):
        raise ValueError("Held or conflicting refresh task")
    old_revision = _prior_revision(row, t)
    if row.get("status") == "observed_revision_already_captured_or_newer":
        if (
            not old_revision
            or t.revision > old_revision
            or row.get("generation_eligible") is not False
        ):
            raise ValueError("Invalid no-op task")
        return t, False
    if (
        row.get("status") != "refresh_revision"
        or row.get("generation_eligible") is not True
        or t.revision <= old_revision
        or (not old_revision and "new" not in kinds)
    ):
        raise ValueError("Refresh task is not eligible")
    return t, True


def plan_targets(raw: bytes) -> list[RefreshTarget]:
    if len(raw) > PLAN_MAX:
        raise ValueError("Plan exceeds byte limit")
    scope, rows = _plan_scope(_object(strict_object(raw)))
    ids: set[int] = set()
    revisions: set[int] = set()
    titles: set[str] = set()
    result: list[RefreshTarget] = []
    for item in rows:
        target, capture = _task_target(_object(item), scope)
        if target.pageid in ids or target.title in titles or target.revision in revisions:
            raise ValueError("Held or conflicting refresh task")
        ids.add(target.pageid)
        revisions.add(target.revision)
        titles.add(target.title)
        if capture:
            result.append(target)
    if not result:
        raise ValueError("No changed revisions to capture")
    return result


def revision_request(targets: list[RefreshTarget]) -> dict[str, str | int]:
    return {
        "action": "query",
        "prop": "info|revisions",
        "revids": "|".join(str(t.revision) for t in targets),
        "rvprop": "ids|content|contentmodel|timestamp",
        "rvslots": "main",
        "curtimestamp": 1,
        "format": "json",
        "formatversion": "2",
        "maxlag": 5,
    }


def _validate_page(page: dict[str, object], target: RefreshTarget, server: str) -> None:
    if (
        page.get("title") != target.title
        or integer_field(page, "ns") != target.namespace
        or _positive(page, "lastrevid") != target.revision
    ):
        raise ValueError("Revision is stale, moved or ahead of the plan")
    revisions = _list(page.get("revisions"))
    if len(revisions) != 1:
        raise ValueError("Expected one exact visible revision")
    revision = _object(revisions[0])
    if (
        _positive(revision, "revid") != target.revision
        or _stamp(revision.get("timestamp")) != target.timestamp
        or target.timestamp > server
    ):
        raise ValueError("Revision timestamp or ID differs from plan")
    slots = _object(revision.get("slots"))
    main = _object(slots.get("main"))
    model = string_field(main, "contentmodel")
    text = string_field(main, "content")
    if (
        not valid_model(model)
        or len(text.encode("utf-8")) > MAX_PAGE
        or ("contentmodel" in page and page["contentmodel"] != model)
    ):
        raise ValueError("Invalid captured model or content bound")


def validate_response(raw: bytes, targets: list[RefreshTarget]) -> None:
    if not raw or len(raw) > MAX_SHARD:
        raise ValueError("Invalid bounded API response")
    root = _object(strict_object(raw))
    if root.get("batchcomplete") is not True or any(
        key in root for key in ("continue", "error", "errors", "warning", "warnings")
    ):
        raise ValueError("Incomplete or failed API capture")
    server = _stamp(root.get("curtimestamp"))
    query = _object(root.get("query"))
    if any(key in query for key in ("badrevids", "normalized", "redirects", "converted")):
        raise ValueError("Unexpected revision identity remapping")
    expected = {target.pageid: target for target in targets}
    for value in _list(query.get("pages")):
        page = _object(value)
        target = expected.pop(_positive(page, "pageid"), None)
        if target is None:
            raise ValueError("Extra or repeated page in capture")
        _validate_page(page, target, server)
    if expected:
        raise ValueError("Missing requested revision")


def _replay_entries(replay: Path, plan_sha: str, count: int) -> list[object]:
    old = _object(strict_object(_read(replay, PLAN_MAX)))
    if (
        old.get("format") != CAPTURE_FORMAT
        or old.get("site") != SITE
        or old.get("plan_sha256") != plan_sha
        or old.get("publish_authorized") is not False
    ):
        raise ValueError("Replay does not match exact declared plan")
    entries = _list(old.get("requests"))
    if len(entries) != count:
        raise ValueError("Incomplete replay requests")
    return entries


def _replay_response(replay: Path, value: object, params: dict[str, str | int]) -> bytes:
    entry = _object(value)
    digest = sha_pin(entry.get("sha256"))
    name = f"{digest}.api.json"
    if entry.get("request") != params or entry.get("response") != name:
        raise ValueError("Replay request does not match plan")
    path = replay.parent / name
    if path.is_symlink():
        raise ValueError("Replay source must be a regular immutable file")
    raw = _read(path, MAX_SHARD)
    if integer_field(entry, "bytes") != len(raw) or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Replay bytes differ from pinned response")
    return raw


@dataclass(slots=True)
class _CaptureWriter:
    stage: Path
    destination: Path

    def write(
        self,
        batches: list[list[RefreshTarget]],
        transport: Callable[[dict[str, str | int]], bytes],
        plan_sha: str,
        *,
        replay: bool,
    ) -> None:
        entries: list[dict[str, object]] = []
        sources: list[dict[str, object]] = []
        total = 0
        for batch in batches:
            params = revision_request(batch)
            raw = transport(params)
            validate_response(raw, batch)
            total += len(raw)
            if total > MAX_TOTAL:
                raise ValueError("Capture exceeds aggregate byte bound")
            digest = hashlib.sha256(raw).hexdigest()
            name = f"{digest}.api.json"
            with (self.stage / name).open("xb") as f:
                if f.write(raw) != len(raw):
                    raise OSError("Incomplete response write")
            entries.append(
                {"request": params, "response": name, "bytes": len(raw), "sha256": digest}
            )
            sources.append(
                {"path": str(self.destination / name), "format": "api", "sha256": digest}
            )
        capture = {
            "format": CAPTURE_FORMAT,
            "site": SITE,
            "plan_sha256": plan_sha,
            "publish_authorized": False,
            "source": "replay" if replay else "declared_read",
            "requests": entries,
            "scope": "exact_requested_current_revisions_only",
            "complete_namespace_claim": False,
            "retention_continuity": "not_established",
        }
        write_json(self.stage / "capture.json", capture)
        write_json(self.stage / "source-spec.json", {"site": SITE, "batches": sources})


def capture_refresh(
    plan: Path,
    destination: Path,
    transport: Callable[[dict[str, str | int]], bytes] | None = None,
    replay: Path | None = None,
) -> Path:
    if (transport is None) == (replay is None):
        raise ValueError("Choose exact replay or explicit read transport")
    plan_raw = _read(plan, PLAN_MAX)
    targets = plan_targets(plan_raw)
    plan_sha = hashlib.sha256(plan_raw).hexdigest()
    batches = [targets[i : i + BATCH_PAGES] for i in range(0, len(targets), BATCH_PAGES)]
    if len(batches) > MAX_SHARDS:
        raise ValueError("Too many capture requests")
    if replay is not None:
        entries = iter(_replay_entries(replay, plan_sha, len(batches)))
        path = replay

        def replay_transport(values: dict[str, str | int]) -> bytes:
            return _replay_response(path, next(entries), values)

        transport = replay_transport
    if transport is None:
        raise ValueError("Missing capture transport")
    destination = destination.absolute()
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(prefix=".wiki-refresh-", dir=destination.parent) as temp:
        stage = Path(temp)
        _CaptureWriter(stage, destination).write(
            batches, transport, plan_sha, replay=replay is not None
        )
        if os.path.lexists(destination):
            raise FileExistsError(destination)
        _ = stage.rename(destination)
    return destination / "source-spec.json"


def _live_capture(plan: Path, destination: Path) -> Path:
    from pypoe.wiki.api import WikiAPI

    api = WikiAPI()
    api.session.trust_env = False
    try:
        return capture_refresh(plan, destination, api.capture_revision_bytes)
    finally:
        api.session.close()


class _Options(argparse.Namespace):
    plan: Path = Path()
    destination: Path = Path()
    replay: Path | None = None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("plan", type=Path)
    _ = parser.add_argument("destination", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    _ = mode.add_argument("--replay", type=Path)
    _ = mode.add_argument(
        "--live", action="store_true", help="Explicit anonymous read-only revision capture"
    )
    args = parser.parse_args(namespace=_Options())
    try:
        result = (
            capture_refresh(args.plan, args.destination, replay=args.replay)
            if args.replay is not None
            else _live_capture(args.plan, args.destination)
        )
    except (OSError, EOFError, ValueError, UnicodeError) as exc:
        parser.error(str(exc))
    print(result)


if __name__ == "__main__":
    main()
