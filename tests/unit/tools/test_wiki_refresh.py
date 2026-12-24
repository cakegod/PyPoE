"""Offline exact refresh tests using injected byte transport and replay."""

import hashlib
import json
from pathlib import Path
from typing import cast

import pytest

from tools import wiki_refresh
from tools.wiki_archive import SITE, strict_object
from tools.wiki_refresh import capture_refresh, plan_targets, validate_response

START = "2026-01-01T00:00:00Z"
WHEN = "2026-01-01T01:00:00Z"
END = "2026-01-01T02:00:00Z"
TWO_BATCHES = 2


def wire(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False) + "\n").encode()


def task(i: int = 1, *, noop: bool = False, new: bool = False) -> dict[str, object]:
    revision = 100 + i
    return {
        "pageid": i,
        "prior_pageid": None if new else i,
        "prior_revision": None if new else revision - (0 if noop else 1),
        "prior_namespace": None if new else 0,
        "prior_title": None if new else f"Page {i}",
        "prior_content_sha256": None if new else "1" * 64,
        "last_observed_title": f"Page {i}",
        "last_observed_namespace": 0,
        "last_observed_move_target": None,
        "move_target_namespace": None,
        "highest_observed_revision": revision,
        "highest_revision_timestamp": WHEN,
        "first_observed_timestamp": WHEN,
        "last_observed_timestamp": WHEN,
        "first_rcid": i + 10,
        "last_rcid": i + 10,
        "event_kinds": ["new" if new else "edit"],
        "status": "observed_revision_already_captured_or_newer" if noop else "refresh_revision",
        "generation_eligible": not noop,
        "generation_chain_ok": True,
        "review_only": True,
    }


def plan(tasks: list[dict[str, object]]) -> dict[str, object]:
    return {
        "format": "maintainer.refresh_discovery.v1",
        "site": SITE,
        "site_binding": "declared",
        "retention_continuity": "not_established",
        "complete_namespace_claim": False,
        "publish_authorized": False,
        "window_gap": False,
        "older_window": False,
        "window_start": START,
        "window_end": END,
        "prior_cursor": {"through": START, "rcid": 10},
        "next_cursor": {"through": END, "rcid": 10 + len(tasks)},
        "capture_sha256": ["0" * 64],
        "coverage": {"terminal_response": True, "included_tasks": len(tasks), "omitted_tasks": 0},
        "tasks": tasks,
    }


def page(i: int = 1) -> dict[str, object]:
    return {
        "pageid": i,
        "ns": 0,
        "title": f"Page {i}",
        "lastrevid": 100 + i,
        "revisions": [
            {
                "revid": 100 + i,
                "timestamp": WHEN,
                "slots": {"main": {"contentmodel": "wikitext", "content": "[[Cold]] é"}},
            }
        ],
    }


def response(pages: list[dict[str, object]]) -> dict[str, object]:
    return {"batchcomplete": True, "curtimestamp": END, "query": {"pages": pages}}


def transport(values: dict[str, str | int]) -> bytes:
    ids = str(values["revids"]).split("|")
    return wire(response([page(int(rid) - 100) for rid in ids]))


def test_exact_pinned_replay_and_noop(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.json"
    dest = tmp_path / "capture"
    _ = plan_path.write_bytes(wire(plan([task(), task(2, new=True), task(3, noop=True)])))
    calls: list[dict[str, str | int]] = []

    def recorded(values: dict[str, str | int]) -> bytes:
        calls.append(values)
        return transport(values)

    result = capture_refresh(plan_path, dest, recorded)
    assert len(calls) == 1
    assert calls[0]["revids"] == "101|102"
    assert calls[0]["action"] == "query"
    assert "assert" not in calls[0]
    spec = strict_object(result.read_bytes())
    batch = cast("list[dict[str,str]]", spec["batches"])[0]
    raw_path = Path(batch["path"])
    raw = raw_path.read_bytes()
    assert raw == transport(calls[0])
    assert batch["sha256"] == hashlib.sha256(raw).hexdigest()
    replay = dest / "capture.json"
    second = tmp_path / "replay"
    assert capture_refresh(plan_path, second, replay=replay).is_file()
    assert (second / raw_path.name).read_bytes() == raw
    manifest = strict_object(replay.read_bytes())
    assert manifest["complete_namespace_claim"] is False
    assert manifest["scope"] == "exact_requested_current_revisions_only"
    _ = raw_path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="Replay bytes differ from pinned response"):
        _ = capture_refresh(plan_path, tmp_path / "bad-replay", replay=replay)
    assert not (tmp_path / "bad-replay").exists()


def test_held_plan_rejected_before_fetch() -> None:
    cases: list[tuple[dict[str, object], str]] = [
        ({"status": "review_move_log"}, "Refresh task is not eligible"),
        ({"generation_chain_ok": False}, "Held or conflicting refresh task"),
        ({"event_kinds": ["edit", "edit"]}, "Held or conflicting refresh task"),
        ({"event_kinds": ["log"]}, "Held or conflicting refresh task"),
        ({"generation_eligible": False}, "Refresh task is not eligible"),
        ({"prior_title": "Other"}, "Prior identity mismatch"),
        ({"last_observed_move_target": "Other"}, "Held or conflicting refresh task"),
        ({"suppressed": False}, "Hidden or missing capture"),
        ({"highest_revision_timestamp": START}, "Held or conflicting refresh task"),
    ]
    for change, match in cases:
        row = task()
        row.update(change)
        with pytest.raises(ValueError, match=match):
            _ = plan_targets(wire(plan([row])))
    row = task()
    del row["move_target_namespace"]
    with pytest.raises(ValueError, match="Held or conflicting refresh task"):
        _ = plan_targets(wire(plan([row])))
    for key in ("window_gap", "older_window", "publish_authorized"):
        p = plan([task()])
        p[key] = True
        with pytest.raises(ValueError, match="Refresh plan held"):
            _ = plan_targets(wire(p))
    with pytest.raises(ValueError, match="Held or conflicting refresh task"):
        _ = plan_targets(wire(plan([task(), task()])))
    with pytest.raises(ValueError, match="No changed revisions to capture"):
        _ = plan_targets(wire(plan([task(noop=True)])))


def test_response_stale_hidden_remapped_or_incomplete() -> None:
    targets = plan_targets(wire(plan([task()])))
    valid = response([page()])
    validate_response(wire(valid), targets)
    overrides: list[tuple[dict[str, object], str]] = [
        ({"lastrevid": 102}, "Revision is stale"),
        ({"lastrevid": 100}, "Revision is stale"),
        ({"title": "Other"}, "Revision is stale"),
        ({"pageid": 2}, "Extra or repeated page"),
        ({"ns": 10}, "Revision is stale"),
        ({"missing": False}, "Hidden or missing capture"),
        ({"suppressed": False}, "Hidden or missing capture"),
    ]
    for override, match in overrides:
        row = page()
        row.update(override)
        with pytest.raises(ValueError, match=match):
            validate_response(wire(response([row])), targets)
    failures: dict[str, object] = {
        "continue": {},
        "warnings": {},
        "batchcomplete": False,
        "curtimestamp": START,
    }
    for key, value in failures.items():
        result = dict(valid)
        result[key] = value
        with pytest.raises(
            ValueError,
            match="Revision timestamp or ID differs"
            if key == "curtimestamp"
            else "Incomplete or failed API capture",
        ):
            validate_response(wire(result), targets)
    for result, match in (
        (response([]), "Missing requested revision"),
        (response([page(), page()]), "Extra or repeated page"),
        (response([page(), page(2)]), "Extra or repeated page"),
        (
            {**valid, "query": {"redirects": [], "pages": [page()]}},
            "Unexpected revision identity remapping",
        ),
    ):
        with pytest.raises(ValueError, match=match):
            validate_response(wire(result), targets)
    with pytest.raises(ValueError, match="Duplicate JSON member"):
        validate_response(
            wire(valid).replace(b'"revid": 101', b'"revid": 101, "revid": 101'), targets
        )
    with pytest.raises(ValueError, match="Hidden or missing capture"):
        validate_response(
            wire(valid).replace(b'"revid": 101', b'"revid": 101, "revidhidden": false'), targets
        )
    with pytest.raises(ValueError, match="Revision timestamp or ID differs"):
        validate_response(wire(valid).replace(WHEN.encode(), START.encode()), targets)


def test_late_batch_failure_is_atomic(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(wire(plan([task(i) for i in range(1, 23)])))
    calls = 0

    def recorded(values: dict[str, str | int]) -> bytes:
        nonlocal calls
        calls += 1
        return transport(values) if calls == 1 else b"{}"

    with pytest.raises(ValueError, match="Incomplete or failed API capture"):
        _ = capture_refresh(plan_path, tmp_path / "capture", recorded)
    assert calls == TWO_BATCHES
    assert set(tmp_path.iterdir()) == {plan_path}


def test_refresh_validation_precedes_shared_recorder_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(wire(plan([task()])))
    monkeypatch.setattr(wiki_refresh, "MAX_TOTAL", 1)
    with pytest.raises(ValueError, match="Incomplete or failed API capture"):
        _ = capture_refresh(plan_path, tmp_path / "malformed", lambda _: b"{}")
    with pytest.raises(ValueError, match="Capture exceeds aggregate byte bound"):
        _ = capture_refresh(plan_path, tmp_path / "bounded", transport)
    assert set(tmp_path.iterdir()) == {plan_path}
