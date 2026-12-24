"""Capture/replay only the exact, bounded native dependency frontier.

Every raw response remains pinned. Mixed missing/normalized/duplicate responses
are never masqueraded as ordinary visible revision batches: only their exact
still-current visible revisions may be recaptured for the source specification.
No redirect following, namespace enumeration, login, wiki writes or inferred
absence; the caller explicitly initiates each acquisition round.
"""

import argparse
import hashlib
import os
import tempfile
from dataclasses import dataclass, field
from operator import itemgetter
from pathlib import Path
from typing import cast
from urllib.parse import urlencode
lazy from collections.abc import Callable, Iterator

from pypoe.support.invalid import invalid
from tools.wiki_archive import (
    HIDDEN,
    MAX_SHARD,
    MAX_TOTAL,
    SITE,
    integer_field,
    sha_pin,
    strict_object,
    string_field,
    valid_title,
    write_json,
)
from tools.wiki_refresh import (
    BATCH_PAGES,
    PLAN_MAX,
    CapturedRevision,
    capture_list,
    capture_object,
    current_revision,
    positive_id,
    read_bounded,
    read_request,
    replay_response,
    response_query,
    revision_request,
    validate_response,
)

PLAN_FORMAT = "maintainer.dependency_plan.v1"
CAPTURE_FORMAT = "maintainer.dependency_capture.v1"
MAX_FRONTIER = 100
MAX_DEPTH = 6
MAX_QUERIES = 32
MAX_URL = 6000
SCOPE = "supplied_revisions_and_explicit_literal_frontier"
AUTO_NS = {0, 8, 10, 12, 14, 274, 828, *range(10000, 10017, 2)}
AUTO_RELATIONS = {
    "transcludes",
    "invokes",
    "requires",
    "loads_data",
    "loads_json_data",
    "redirects",
    "calls function",
    "passes parameter",
    "declared_by",
    "populated_by",
    "styled_by",
    "links",
}

CANDIDATE_STRUCTURAL = {
    "transcludes",
    "invokes",
    "requires",
    "loads_data",
    "loads_json_data",
    "calls function",
    "passes parameter",
}
RANGE_FIELDS = ("first_line", "last_line", "revision", "content_sha256")


@dataclass(frozen=True, slots=True)
class DependencyTarget:
    index: int
    entity: str
    selector: str
    key: str
    ns: int = -1
    basis: str = "explicit_seed"

    @property
    def scope_key(self) -> str:
        return ("Page:" if self.selector == "titles" else "PageId:") + self.key


def _entity_title(entity: str) -> str:
    kind, _, value = entity.partition(":")
    if kind == "Page":
        return value
    owner, marker, name = value.partition("#")
    if not marker or not name:
        return ""
    if kind == "TemplateParam" and owner.startswith("Template:"):
        return owner
    return owner if kind == "LuaFunction" and owner.startswith("Module:") else ""


def _range_scope(seed: dict[str, object], why: dict[str, object], depth: int) -> None:
    if not any(k in seed for k in RANGE_FIELDS):
        return
    first = positive_id(seed, "first_line")
    last = positive_id(seed, "last_line")
    revision = positive_id(seed, "revision")
    pin = sha_pin(seed.get("content_sha256"))
    if last < first or depth == 0:
        raise ValueError("Invalid pinned dependency line scope")
    if depth == 1:
        owner = string_field(seed, "entity")
        if (
            owner not in {f"Page:{why.get('page')}", f"PageId:{why.get('pageid')}"}
            or why.get("revision") != revision
            or why.get("content_sha256") != pin
        ):
            raise ValueError("Dependency root source differs from pinned line scope")
        if not first <= positive_id(why, "line") <= last:
            raise ValueError("Dependency root line outside pinned scope")


def _source_reason(row: dict[str, object], seed: dict[str, object], depth: int, entity: str) -> str:
    why = capture_object(row.get("reason"))
    _range_scope(seed, why, depth)
    if why.get("kind") == "explicit_seed":
        if depth != 0 or seed.get("entity") != entity:
            raise ValueError("Explicit dependency seed differs from plan")
        return "explicit_seed"
    confidence = string_field(why, "claim_confidence")
    if (
        why.get("kind") != "lexical_observation"
        or depth == 0
        or confidence not in {"direct", "candidate"}
        or why.get("target") != entity
    ):
        raise ValueError("Dependency is not an explicit or directly observed target")
    role = string_field(why, "predicate")
    if role not in AUTO_RELATIONS and not role.startswith("passes function argument:"):
        raise ValueError("Unexpected acquisition predicate")
    if (
        confidence == "candidate"
        and role not in CANDIDATE_STRUCTURAL
        and not role.startswith("passes function argument:")
    ):
        raise ValueError("Candidate acquisition requires a literal structural target")
    if role == "links" and string_field(seed, "intent") not in {"links", "link", "navigation"}:
        raise ValueError("Ordinary links require an explicit links intent")
    _ = string_field(why, "source")
    _ = string_field(why, "page")
    _ = positive_id(why, "pageid")
    _ = positive_id(why, "revision")
    _ = positive_id(why, "line")
    _ = sha_pin(why.get("source_sha256"))
    _ = sha_pin(why.get("content_sha256"))
    return "direct_lexical" if confidence == "direct" else "candidate_literal"


def _target(
    row: dict[str, object], seeds: list[object], max_depth: int, index: int
) -> DependencyTarget:
    entity = string_field(row, "entity")
    seed = positive_id(row, "seed")
    depth = integer_field(row, "depth")
    if seed > len(seeds) or not 0 <= depth <= max_depth:
        raise ValueError("Invalid dependency frontier scope")
    basis = _source_reason(row, capture_object(seeds[seed - 1]), depth, entity)
    explicit = basis == "explicit_seed"
    status = (
        "candidate_literal_not_in_supplied_sources"
        if basis == "candidate_literal"
        else "not_in_supplied_sources"
    )
    if row.get("status") != status:
        raise ValueError("Dependency status differs from observation confidence")
    if row.get("kind") == "pageid":
        pid = positive_id(row, "pageid")
        if not explicit or entity != f"PageId:{pid}":
            raise ValueError("PageId acquisition requires an exact explicit seed")
        return DependencyTarget(index, entity, "pageids", str(pid))
    title = string_field(row, "title")
    ns = integer_field(row, "ns")
    if row.get("kind") != "title" or _entity_title(entity) != title or not valid_title(title, ns):
        raise ValueError("Invalid canonical dependency title")
    if not explicit and (
        ns not in AUTO_NS
        or title == "Template:Documentation"
        or title.endswith(("/doc", "/sandbox", "/testcases"))
    ):
        raise ValueError("Auxiliary or namespace dependency needs explicit scope")
    return DependencyTarget(index, entity, "titles", title, ns, basis)


def dependency_targets(raw: bytes) -> list[DependencyTarget]:
    plan = capture_object(strict_object(raw))
    if (
        plan.get("format") != PLAN_FORMAT
        or plan.get("site") != SITE
        or plan.get("scope") != SCOPE
        or plan.get("publish_authorized") is not False
        or plan.get("complete_namespace_claim") is not False
    ):
        raise ValueError("Expected bounded read-only dependency plan")
    seeds = capture_list(plan.get("queries"))
    depth = integer_field(plan, "depth_limit")
    limit = integer_field(plan, "page_limit")
    rows = capture_list(plan.get("frontier"))
    if (
        not 1 <= len(seeds) <= MAX_QUERIES
        or not 0 <= depth <= MAX_DEPTH
        or not 1 <= len(rows) <= limit <= MAX_FRONTIER
    ):
        raise ValueError("No bounded acquisition frontier")
    if integer_field(capture_object(plan.get("coverage")), "frontier") != len(rows):
        raise ValueError("Frontier count mismatch")
    result = [_target(capture_object(row), seeds, depth, i + 1) for i, row in enumerate(rows)]
    if len({t.scope_key for t in result}) != len(result):
        raise ValueError("Repeated acquisition target")
    return result


def _request(targets: list[DependencyTarget]) -> dict[str, str | int]:
    return read_request(targets[0].selector, "|".join(t.key for t in targets))


def _batches(targets: list[DependencyTarget]) -> Iterator[list[DependencyTarget]]:
    for selector in ("titles", "pageids"):
        batch: list[DependencyTarget] = []
        for target in targets:
            if target.selector != selector:
                continue
            if batch and (
                len(batch) >= BATCH_PAGES
                or len(SITE) + len(urlencode(_request([*batch, target]))) + 1 > MAX_URL
            ):
                yield batch
                batch = []
            batch.append(target)
        if batch:
            yield batch


@dataclass(frozen=True, slots=True)
class Observation:
    target: DependencyTarget
    status: str
    current: CapturedRevision | None = None
    normalized: str = ""


def _page_object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        invalid("Expected page object")
    row = cast("dict[str,object]", value)
    if (HIDDEN - {"missing", "invalid"}).intersection(row):
        raise ValueError("Hidden dependency response")
    return row


def _normalization(
    query: dict[str, object], expected: dict[str, DependencyTarget]
) -> dict[str, str]:
    result: dict[str, str] = {}
    if "normalized" not in query:
        return result
    for value in capture_list(query["normalized"]):
        row = capture_object(value)
        original = string_field(row, "from")
        canonical = string_field(row, "to")
        if original not in expected or original in result or not canonical or canonical == original:
            raise ValueError("Unbound dependency normalization")
        result[original] = canonical
    return result


def _observe(
    row: dict[str, object], t: DependencyTarget, server: str, normalized: str
) -> Observation:
    if normalized:
        return Observation(t, "normalization_held", normalized=normalized)
    if "missing" in row or "invalid" in row:
        flag = "missing" if "missing" in row else "invalid"
        other = "invalid" if flag == "missing" else "missing"
        if row.get(flag) is not True or other in row or "revisions" in row or "content" in row:
            raise ValueError("Contradictory missing or invalid dependency record")
        if flag == "missing" and t.selector == "titles" and integer_field(row, "ns") != t.ns:
            raise ValueError("Missing dependency record has a different namespace")
        return Observation(t, "missing_recorded" if flag == "missing" else "invalid_recorded")
    current = current_revision(capture_object(row), server)
    if t.selector == "titles" and (
        t.key != current.target.title or t.ns != current.target.namespace
    ):
        raise ValueError("Captured dependency title or namespace differs from request")
    if t.selector == "pageids" and t.key != str(current.target.pageid):
        raise ValueError("Captured dependency pageid differs from request")
    return Observation(t, "captured_current_revision", current)


def inspect_response(raw: bytes, targets: list[DependencyTarget]) -> list[Observation]:
    server, query = response_query(raw)
    if any(key in query for key in ("redirects", "converted", "interwiki", "badrevids")):
        return [Observation(t, "identity_remapping_held") for t in targets]
    expected = {t.key: t for t in targets}
    normalized = _normalization(query, expected) if targets[0].selector == "titles" else {}
    if "normalized" in query and targets[0].selector != "titles":
        return [Observation(t, "identity_remapping_held") for t in targets]
    response_keys = {normalized.get(k, k): t for k, t in expected.items()}
    if len(response_keys) != len(targets):
        return [Observation(t, "identity_remapping_held") for t in targets]
    observations: list[Observation] = []
    for value in capture_list(query.get("pages")):
        row = _page_object(value)
        key = (
            string_field(row, "title")
            if targets[0].selector == "titles"
            else str(positive_id(row, "pageid"))
        )
        t = response_keys.pop(key, None)
        if t is None:
            raise ValueError("Unexpected or repeated dependency response")
        observations.append(_observe(row, t, server, normalized.get(t.key, "")))
    if response_keys:
        raise ValueError("Incomplete dependency response")
    return observations


@dataclass(slots=True)
class _Recorder:
    stage: Path
    destination: Path
    transport: Callable[[dict[str, str | int]], bytes] | None
    replay: Path | None
    prior: list[object]
    requests: list[dict[str, object]] = field(default_factory=list)
    total: int = 0

    def read(self, params: dict[str, str | int]) -> tuple[bytes, str]:
        if self.replay is not None:
            if len(self.requests) >= len(self.prior):
                raise ValueError("Incomplete replay request ledger")
            raw = replay_response(self.replay, self.prior[len(self.requests)], params)
        elif self.transport is not None:
            raw = self.transport(params)
        else:
            raise ValueError("Missing dependency read transport")
        if not raw or len(raw) > MAX_SHARD or self.total > MAX_TOTAL - len(raw):
            raise ValueError("Dependency capture exceeds byte bound")
        self.total += len(raw)
        digest = hashlib.sha256(raw).hexdigest()
        name = f"{digest}.api.json"
        path = self.stage / name
        if not path.exists():
            with path.open("xb") as f:
                if f.write(raw) != len(raw):
                    raise OSError("Incomplete raw dependency response")
        self.requests.append(
            {"request": params, "response": name, "bytes": len(raw), "sha256": digest}
        )
        return raw, digest


@dataclass(slots=True)
class _Acquired:
    revisions: dict[int, CapturedRevision] = field(default_factory=dict)
    titles: set[str] = field(default_factory=set)
    ids: set[int] = field(default_factory=set)
    source_pins: dict[int, str] = field(default_factory=dict)
    batches: list[dict[str, object]] = field(default_factory=list)
    reports: list[tuple[int, dict[str, object]]] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)

    def admit(self, row: CapturedRevision) -> bool:
        key = row.target
        old = self.revisions.get(key.pageid)
        if old is not None:
            if old != row:
                raise ValueError("Captured dependency changed between requests")
            return False
        if key.title in self.titles or key.revision in self.ids:
            raise ValueError("Conflicting captured title or revision identity")
        self.revisions[key.pageid] = row
        self.titles.add(key.title)
        self.ids.add(key.revision)
        return True

    def source(self, rows: list[CapturedRevision], pin: str, destination: Path) -> None:
        self.batches.append(
            {"path": str(destination / f"{pin}.api.json"), "format": "api", "sha256": pin}
        )
        for row in rows:
            self.source_pins[row.target.pageid] = pin

    def report(self, observation: Observation, raw_pin: str, *, added: bool) -> None:
        t = observation.target
        row: dict[str, object] = {
            "entity": t.scope_key,
            "request_basis": t.basis,
            "status": observation.status,
            "response_sha256": raw_pin,
        }
        if observation.current is not None:
            current = observation.current
            target = current.target
            row.update(
                {
                    "pageid": target.pageid,
                    "title": target.title,
                    "ns": target.namespace,
                    "revision": target.revision,
                    "timestamp": target.timestamp,
                    "model": current.model,
                    "content_sha256": current.content_sha256,
                    "source_sha256": self.source_pins[target.pageid],
                    "status": "captured_current_revision" if added else "already_acquired",
                }
            )
        else:
            self.exclusions.append(t.scope_key)
            if observation.normalized:
                row["normalized_title"] = observation.normalized
        self.reports.append((t.index, row))


def _exact_recapture(recorder: _Recorder, rows: list[CapturedRevision]) -> str:
    targets = [r.target for r in rows]
    raw, pin = recorder.read(revision_request(targets))
    validate_response(raw, targets)
    server, query = response_query(raw)
    original = {r.target.pageid: r for r in rows}
    for p in capture_list(query.get("pages")):
        row = current_revision(capture_object(p), server)
        if original.get(row.target.pageid) != row:
            raise ValueError("Exact recapture differs from first observation")
    return pin


def _acquire_batch(recorder: _Recorder, state: _Acquired, targets: list[DependencyTarget]) -> None:
    raw, pin = recorder.read(_request(targets))
    observations = inspect_response(raw, targets)
    added: set[int] = set()
    fresh: list[CapturedRevision] = []
    for item in observations:
        if item.current is not None and state.admit(item.current):
            added.add(item.target.index)
            fresh.append(item.current)
    if fresh:
        source_pin = pin if len(fresh) == len(targets) else _exact_recapture(recorder, fresh)
        state.source(fresh, source_pin, recorder.destination)
    for item in observations:
        state.report(item, pin, added=item.target.index in added)


def _replay_ledger(path: Path | None, plan_sha: str) -> list[object]:
    if path is None:
        return []
    prior = capture_object(strict_object(read_bounded(path, PLAN_MAX)))
    if (
        prior.get("format") != CAPTURE_FORMAT
        or prior.get("site") != SITE
        or prior.get("plan_sha256") != plan_sha
        or prior.get("publish_authorized") is not False
    ):
        raise ValueError("Replay does not bind to exact dependency plan")
    return capture_list(prior.get("requests"))


def capture_dependencies(
    plan: Path,
    destination: Path,
    transport: Callable[[dict[str, str | int]], bytes] | None = None,
    *,
    replay: Path | None = None,
) -> Path:
    if (transport is None) == (replay is None):
        raise ValueError("Choose exact replay or explicit read transport")
    raw = read_bounded(plan, PLAN_MAX)
    targets = dependency_targets(raw)
    pin = hashlib.sha256(raw).hexdigest()
    prior = _replay_ledger(replay, pin)
    destination = destination.absolute()
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(prefix=".wiki-dependencies-", dir=destination.parent) as temp:
        stage = Path(temp)
        recorder = _Recorder(stage, destination, transport, replay, prior)
        state = _Acquired()
        for batch in _batches(targets):
            _acquire_batch(recorder, state, batch)
        if replay is not None and len(prior) != len(recorder.requests):
            raise ValueError("Replay contains unrequested response records")
        ledger = {
            "format": CAPTURE_FORMAT,
            "site": SITE,
            "plan_sha256": pin,
            "publish_authorized": False,
            "complete_namespace_claim": False,
            "plan_witness_validation": "declared_metadata_not_reextracted",
            "source": "replay" if replay is not None else "declared_read",
            "requests": recorder.requests,
            "results": [r for _, r in sorted(state.reports, key=itemgetter(0))],
            "acquired_unique_pages": len(state.revisions),
            "new_sources": len(state.batches),
            "excluded_for_next_round": state.exclusions,
        }
        write_json(stage / "capture.json", ledger)
        write_json(stage / "source-spec.json", {"site": SITE, "batches": state.batches})
        if os.path.lexists(destination):
            raise FileExistsError(destination)
        _ = stage.rename(destination)
    return destination / "capture.json"


def _live_capture(plan: Path, destination: Path) -> Path:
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
        return capture_dependencies(plan, destination, transport)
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
    modes = parser.add_mutually_exclusive_group(required=True)
    _ = modes.add_argument("--replay", type=Path)
    _ = modes.add_argument(
        "--live", action="store_true", help="Explicit anonymous exact frontier read"
    )
    args = parser.parse_args(namespace=_Options())
    try:
        result = (
            capture_dependencies(args.plan, args.destination, replay=args.replay)
            if args.replay is not None
            else _live_capture(args.plan, args.destination)
        )
    except (OSError, ValueError, UnicodeError) as exc:
        parser.error(str(exc))
    print(result)


if __name__ == "__main__":
    main()
