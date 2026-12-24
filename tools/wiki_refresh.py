"""Capture or replay exactly the eligible revisions in a saved refresh plan.

No discovery, login, wiki writes or inferred deletions. A newer or incomplete
response holds the entire refresh; successful artifacts retain raw API bytes.
"""

import argparse
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol, cast
lazy from collections.abc import Callable

from pypoe.support.invalid import invalid
from tools.wiki_archive import (
    HIDDEN,
    MAX_PAGE,
    MAX_SHARD,
    MAX_SHARDS,
    MAX_TOTAL,
    SITE,
    fresh_stage,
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


def capture_object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        invalid("Expected object")
    result = cast("dict[str, object]", value)
    if HIDDEN.intersection(result):
        raise ValueError("Hidden or missing capture")
    return result


def capture_list(value: object) -> list[object]:
    if not isinstance(value, list):
        invalid("Expected array")
    return cast("list[object]", value)


def positive_id(row: dict[str, object], key: str) -> int:
    result = integer_field(row, key)
    if not 0 < result < 2**63:
        raise ValueError(f"Invalid positive ID: {key}")
    return result


def capture_timestamp(value: object) -> str:
    if (
        not isinstance(value, str)
        or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is None
    ):
        raise ValueError("Invalid UTC timestamp")
    _ = datetime.fromisoformat(value)
    return value


def read_bounded(path: Path, limit: int) -> bytes:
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
    start = capture_timestamp(p.get("window_start"))
    end = capture_timestamp(p.get("window_end"))
    prior = capture_object(p.get("prior_cursor"))
    nxt = capture_object(p.get("next_cursor"))
    through = capture_timestamp(prior.get("through"))
    prev_rcid = integer_field(prior, "rcid")
    next_rcid = integer_field(nxt, "rcid")
    if not start <= through <= end or nxt.get("through") != end or not 0 <= prev_rcid <= next_rcid:
        raise ValueError("Inconsistent refresh cursors")
    pins = [sha_pin(pin) for pin in capture_list(p.get("capture_sha256"))]
    if not 1 <= len(pins) <= MAX_SHARDS or len(pins) != len(set(pins)):
        raise ValueError("Invalid discovery pins")
    coverage = capture_object(p.get("coverage"))
    rows = capture_list(p.get("tasks"))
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
    old_revision = positive_id(row, "prior_revision")
    if (
        positive_id(row, "prior_pageid") != t.pageid
        or integer_field(row, "prior_namespace") != t.namespace
        or string_field(row, "prior_title") != t.title
    ):
        raise ValueError("Prior identity mismatch")
    _ = sha_pin(row.get("prior_content_sha256"))
    return old_revision


def _task_time(row: dict[str, object], scope: _Window, when: str) -> None:
    first = capture_timestamp(row.get("first_observed_timestamp"))
    last = capture_timestamp(row.get("last_observed_timestamp"))
    low_id = positive_id(row, "first_rcid")
    high_id = positive_id(row, "last_rcid")
    if not scope.start <= first <= when <= last <= scope.end or not low_id <= high_id <= scope.rcid:
        raise ValueError("Held or conflicting refresh task")


def _task_target(row: dict[str, object], scope: _Window) -> tuple[RefreshTarget, bool]:
    t = RefreshTarget(
        positive_id(row, "pageid"),
        string_field(row, "last_observed_title"),
        integer_field(row, "last_observed_namespace"),
        positive_id(row, "highest_observed_revision"),
        capture_timestamp(row.get("highest_revision_timestamp")),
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
    kinds = capture_list(row.get("event_kinds"))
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
    scope, rows = _plan_scope(capture_object(strict_object(raw)))
    ids: set[int] = set()
    revisions: set[int] = set()
    titles: set[str] = set()
    result: list[RefreshTarget] = []
    for item in rows:
        target, capture = _task_target(capture_object(item), scope)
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


def read_request(selector: str, values: str) -> dict[str, str | int]:
    return {
        "action": "query",
        "prop": "info|revisions",
        selector: values,
        "rvprop": "ids|content|contentmodel|timestamp",
        "rvslots": "main",
        "curtimestamp": 1,
        "format": "json",
        "formatversion": "2",
        "maxlag": 5,
    }


def revision_request(targets: list[RefreshTarget]) -> dict[str, str | int]:
    return read_request("revids", "|".join(str(t.revision) for t in targets))


@dataclass(frozen=True, slots=True)
class CapturedRevision:
    target: RefreshTarget
    model: str
    content_sha256: str


def current_revision(page: dict[str, object], server: str) -> CapturedRevision:
    title = string_field(page, "title")
    ns = integer_field(page, "ns")
    if not valid_title(title, ns):
        raise ValueError("Invalid current captured title or namespace")
    pid = positive_id(page, "pageid")
    revisions = capture_list(page.get("revisions"))
    if len(revisions) != 1:
        raise ValueError("Expected one exact visible revision")
    rev = capture_object(revisions[0])
    revid = positive_id(rev, "revid")
    when = capture_timestamp(rev.get("timestamp"))
    if positive_id(page, "lastrevid") != revid or when > server:
        raise ValueError("Revision timestamp or ID differs from plan")
    main = capture_object(capture_object(rev.get("slots")).get("main"))
    model = string_field(main, "contentmodel")
    text = string_field(main, "content").encode("utf-8")
    if (
        not valid_model(model)
        or len(text) > MAX_PAGE
        or ("contentmodel" in page and page["contentmodel"] != model)
    ):
        raise ValueError("Invalid captured model or content bound")
    return CapturedRevision(
        RefreshTarget(pid, title, ns, revid, when), model, hashlib.sha256(text).hexdigest()
    )


def _validate_page(page: dict[str, object], target: RefreshTarget, server: str) -> CapturedRevision:
    if (
        page.get("title") != target.title
        or integer_field(page, "ns") != target.namespace
        or positive_id(page, "lastrevid") != target.revision
    ):
        raise ValueError("Revision is stale, moved or ahead of the plan")
    current = current_revision(page, server)
    if current.target != target:
        raise ValueError("Revision timestamp or ID differs from plan")
    return current


def response_query(raw: bytes) -> tuple[str, dict[str, object]]:
    if not raw or len(raw) > MAX_SHARD:
        raise ValueError("Invalid bounded API response")
    root = capture_object(strict_object(raw))
    if root.get("batchcomplete") is not True or any(
        key in root for key in ("continue", "error", "errors", "warning", "warnings")
    ):
        raise ValueError("Incomplete or failed API capture")
    return capture_timestamp(root.get("curtimestamp")), capture_object(root.get("query"))


def validated_revisions(raw: bytes, targets: list[RefreshTarget]) -> list[CapturedRevision]:
    server, query = response_query(raw)
    if any(key in query for key in ("badrevids", "normalized", "redirects", "converted")):
        raise ValueError("Unexpected revision identity remapping")
    expected = {target.pageid: target for target in targets}
    result: list[CapturedRevision] = []
    for value in capture_list(query.get("pages")):
        page = capture_object(value)
        target = expected.pop(positive_id(page, "pageid"), None)
        if target is None:
            raise ValueError("Extra or repeated page in capture")
        result.append(_validate_page(page, target, server))
    if expected:
        raise ValueError("Missing requested revision")
    return result


def validate_response(raw: bytes, targets: list[RefreshTarget]) -> None:
    _ = validated_revisions(raw, targets)


def replay_entries(
    replay: Path | None, plan_sha: str, format_name: str, error: str
) -> list[object]:
    if replay is None:
        return []
    old = capture_object(strict_object(read_bounded(replay, PLAN_MAX)))
    if (
        old.get("format") != format_name
        or old.get("site") != SITE
        or old.get("plan_sha256") != plan_sha
        or old.get("publish_authorized") is not False
    ):
        raise ValueError(error)
    return capture_list(old.get("requests"))


def replay_response(replay: Path, value: object, params: dict[str, str | int]) -> bytes:
    entry = capture_object(value)
    digest = sha_pin(entry.get("sha256"))
    name = f"{digest}.api.json"
    if entry.get("request") != params or entry.get("response") != name:
        raise ValueError("Replay request does not match plan")
    path = replay.parent / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Replay source must be a regular immutable file")
    raw = read_bounded(path, MAX_SHARD)
    if integer_field(entry, "bytes") != len(raw) or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Replay bytes differ from pinned response")
    return raw


@dataclass(slots=True)
class CaptureRecorder:
    """Shared exact raw response ledger; validation order is capture-specific."""

    stage: Path
    destination: Path
    transport: Callable[[dict[str, str | int]], bytes] | None
    replay: Path | None
    prior: list[object]
    requests: list[dict[str, object]] = field(default_factory=list)
    total: int = 0

    def read(
        self, params: dict[str, str | int], targets: list[RefreshTarget] | None = None
    ) -> tuple[bytes, str]:
        refresh = targets is not None
        if self.replay is not None:
            if len(self.requests) >= len(self.prior):
                raise ValueError("Incomplete replay request ledger")
            raw = replay_response(self.replay, self.prior[len(self.requests)], params)
        elif self.transport is not None:
            raw = self.transport(params)
        else:
            raise ValueError(
                "Missing dependency read transport" if not refresh else "Missing capture transport"
            )
        # Refresh validates exact current revisions before aggregate accounting;
        # dependency capture retains bounded raw bytes before inspecting the
        # possibly mixed response. Both stage privately until the whole batch.
        if targets is not None:
            validate_response(raw, targets)
        if not raw or len(raw) > MAX_SHARD or self.total > MAX_TOTAL - len(raw):
            raise ValueError(
                "Capture exceeds aggregate byte bound"
                if refresh
                else "Dependency capture exceeds byte bound"
            )
        self.total += len(raw)
        digest = hashlib.sha256(raw).hexdigest()
        name = f"{digest}.api.json"
        path = self.stage / name
        if refresh or not path.exists():
            with path.open("xb") as f:
                if f.write(raw) != len(raw):
                    raise OSError(
                        "Incomplete response write"
                        if refresh
                        else "Incomplete raw dependency response"
                    )
        self.requests.append(
            {"request": params, "response": name, "bytes": len(raw), "sha256": digest}
        )
        return raw, digest

    def source(self, pin: str) -> dict[str, object]:
        return {"path": str(self.destination / f"{pin}.api.json"), "format": "api", "sha256": pin}


def capture_refresh(
    plan: Path,
    destination: Path,
    transport: Callable[[dict[str, str | int]], bytes] | None = None,
    replay: Path | None = None,
) -> Path:
    if (transport is None) == (replay is None):
        raise ValueError("Choose exact replay or explicit read transport")
    plan_raw = read_bounded(plan, PLAN_MAX)
    targets = plan_targets(plan_raw)
    plan_sha = hashlib.sha256(plan_raw).hexdigest()
    batches = [targets[i : i + BATCH_PAGES] for i in range(0, len(targets), BATCH_PAGES)]
    if len(batches) > MAX_SHARDS:
        raise ValueError("Too many capture requests")
    prior = replay_entries(
        replay, plan_sha, CAPTURE_FORMAT, "Replay does not match exact declared plan"
    )
    if replay is not None and len(prior) != len(batches):
        raise ValueError("Incomplete replay requests")
    with fresh_stage(destination, ".wiki-refresh-") as (stage, published):
        recorder = CaptureRecorder(stage, published, transport, replay, prior)
        sources: list[dict[str, object]] = []
        for batch in batches:
            _, digest = recorder.read(revision_request(batch), batch)
            sources.append(recorder.source(digest))
        capture = {
            "format": CAPTURE_FORMAT,
            "site": SITE,
            "plan_sha256": plan_sha,
            "publish_authorized": False,
            "source": "replay" if replay is not None else "declared_read",
            "requests": recorder.requests,
            "scope": "exact_requested_current_revisions_only",
            "complete_namespace_claim": False,
            "retention_continuity": "not_established",
        }
        write_json(stage / "capture.json", capture)
        write_json(stage / "source-spec.json", {"site": SITE, "batches": sources})
    return published / "source-spec.json"


class CaptureCommand(Protocol):
    def __call__(
        self,
        plan: Path,
        destination: Path,
        transport: Callable[[dict[str, str | int]], bytes] | None = None,
        *,
        replay: Path | None = None,
    ) -> Path: ...


def _anonymous_capture(operation: CaptureCommand, plan: Path, destination: Path) -> Path:
    from pypoe.wiki.api import WikiAPI

    api = WikiAPI()
    api.session.trust_env = False

    def transport(values: dict[str, str | int]) -> bytes:
        return (
            api.capture_revision_bytes(values)
            if "revids" in values
            else api.capture_dependency_bytes(values)
        )

    try:
        return operation(plan, destination, transport)
    finally:
        api.session.close()


class _Options(argparse.Namespace):
    plan: Path = Path()
    destination: Path = Path()
    replay: Path | None = None


def capture_cli(
    description: str | None,
    operation: CaptureCommand,
    live_help: str,
    errors: tuple[type[Exception], ...],
) -> None:
    parser = argparse.ArgumentParser(description=description)
    _ = parser.add_argument("plan", type=Path)
    _ = parser.add_argument("destination", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    _ = mode.add_argument("--replay", type=Path)
    _ = mode.add_argument("--live", action="store_true", help=live_help)
    args = parser.parse_args(namespace=_Options())
    try:
        result = (
            operation(args.plan, args.destination, replay=args.replay)
            if args.replay is not None
            else _anonymous_capture(operation, args.plan, args.destination)
        )
    except errors as exc:
        parser.error(str(exc))
    print(result)


def main() -> None:
    capture_cli(
        __doc__,
        capture_refresh,
        "Explicit anonymous read-only revision capture",
        (OSError, EOFError, ValueError, UnicodeError),
    )


if __name__ == "__main__":
    main()
