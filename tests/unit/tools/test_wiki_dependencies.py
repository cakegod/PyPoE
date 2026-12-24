"""Bounded acquisition uses exact saved response bytes; never calls the wiki."""

import hashlib
import json
from pathlib import Path
from typing import cast

import pytest

from tools import wiki_dependencies, wiki_refresh
from tools.wiki_archive import SITE, strict_object
from tools.wiki_dependencies import (
    PLAN_FORMAT,
    SCOPE,
    capture_dependencies,
    dependency_targets,
    inspect_response,
)

WHEN = "2026-01-01T01:00:00Z"
NOW = "2026-01-01T02:00:00Z"
TWO = 2
FOUR = 4


def wire(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False) + "\n").encode()


def target(
    entity: str, index: int, *, depth: int = 0, reason: dict[str, object] | None = None
) -> dict[str, object]:
    row: dict[str, object] = {
        "entity": entity,
        "seed": index,
        "depth": depth,
        "status": "not_in_supplied_sources",
        "reason": reason or {"kind": "explicit_seed"},
    }
    if entity.startswith("PageId:"):
        row.update(kind="pageid", pageid=int(entity[7:]))
    else:
        title = entity.split(":", 1)[1]
        if entity.startswith(("TemplateParam:", "LuaFunction:")):
            title = title.split("#", 1)[0]
        ns = 10 if title.startswith("Template:") else 828 if title.startswith("Module:") else 0
        row.update(kind="title", title=title, ns=ns)
    return row


def plan(entities: list[str]) -> dict[str, object]:
    return {
        "format": PLAN_FORMAT,
        "site": SITE,
        "scope": SCOPE,
        "publish_authorized": False,
        "complete_namespace_claim": False,
        "depth_limit": 4,
        "page_limit": 100,
        "queries": [{"entity": e, "intent": "code"} for e in entities],
        "frontier": [target(e, i + 1) for i, e in enumerate(entities)],
        "coverage": {"frontier": len(entities)},
    }


def page(
    title: str, pid: int, *, text: str = "{{Example}} é", ns: int = 0, last: int | None = None
) -> dict[str, object]:
    return {
        "title": title,
        "pageid": pid,
        "ns": ns,
        "lastrevid": 100 + pid if last is None else last,
        "revisions": [
            {
                "revid": 100 + pid,
                "timestamp": WHEN,
                "slots": {"main": {"contentmodel": "wikitext", "content": text}},
            }
        ],
    }


def response(pages: list[dict[str, object]], **query: object) -> bytes:
    return wire({"batchcomplete": True, "curtimestamp": NOW, "query": {"pages": pages, **query}})


def test_exact_visible_reuses_raw_batch_and_replay(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(wire(plan(["Page:Article", "Page:Template:Logic"])))
    raw = response([page("Template:Logic", 2, ns=10), page("Article", 1)])
    calls: list[dict[str, str | int]] = []

    def transport(values: dict[str, str | int]) -> bytes:
        calls.append(values)
        return raw

    path = capture_dependencies(plan_path, tmp_path / "capture", transport)
    assert len(calls) == 1
    assert calls[0]["titles"] == "Article|Template:Logic"
    assert calls[0]["action"] == "query"
    assert "redirects" not in calls[0]
    assert "assert" not in calls[0]
    ledger = strict_object(path.read_bytes())
    assert ledger["new_sources"] == 1
    assert ledger["acquired_unique_pages"] == TWO
    spec = strict_object((path.parent / "source-spec.json").read_bytes())
    batch = cast("list[dict[str,str]]", spec["batches"])[0]
    assert batch["sha256"] == hashlib.sha256(raw).hexdigest()
    raw_path = Path(batch["path"])
    assert raw_path.read_bytes() == raw
    replay = capture_dependencies(plan_path, tmp_path / "replay", replay=path)
    assert strict_object(replay.read_bytes())["results"] == ledger["results"]
    _ = raw_path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="Replay bytes differ"):
        _ = capture_dependencies(plan_path, tmp_path / "corrupted", replay=path)
    assert not (tmp_path / "corrupted").exists()


def test_mixed_missing_and_normalization_only_recaptures_new_visible_rows(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(
        wire(plan(["Page:Article", "Page:Missing", "Page:Old title", "PageId:1", "PageId:3"]))
    )
    calls: list[dict[str, str | int]] = []
    initial = response(
        [page("Article", 1), {"title": "Missing", "ns": 0, "missing": True}, page("Canonical", 2)],
        normalized=[{"from": "Old title", "to": "Canonical"}],
    )
    raw1 = response([page("Article", 1)])
    id_response = response([page("Different", 3), page("Article", 1)])
    raw3 = response([page("Different", 3)])

    def transport(values: dict[str, str | int]) -> bytes:
        calls.append(values)
        if values.get("titles") == "Article|Missing|Old title":
            return initial
        if values.get("pageids") == "1|3":
            return id_response
        if values.get("revids") == "101":
            return raw1
        if values.get("revids") == "103":
            return raw3
        raise AssertionError(f"Unrequested query: {values}")

    path = capture_dependencies(plan_path, tmp_path / "capture", transport)
    assert len(calls) == FOUR
    ledger = strict_object(path.read_bytes())
    assert ledger["new_sources"] == TWO
    assert ledger["acquired_unique_pages"] == TWO
    assert ledger["excluded_for_next_round"] == ["Page:Missing", "Page:Old title"]
    results = cast("list[dict[str,object]]", ledger["results"])
    assert [r["status"] for r in results] == [
        "captured_current_revision",
        "missing_recorded",
        "normalization_held",
        "already_acquired",
        "captured_current_revision",
    ]
    assert results[2]["normalized_title"] == "Canonical"
    spec = strict_object((path.parent / "source-spec.json").read_bytes())
    batches = cast("list[dict[str,str]]", spec["batches"])
    assert [Path(b["path"]).read_bytes() for b in batches] == [raw1, raw3]
    assert (
        results[0]["source_sha256"]
        == results[3]["source_sha256"]
        == hashlib.sha256(raw1).hexdigest()
    )
    assert (path.parent / f"{hashlib.sha256(initial).hexdigest()}.api.json").read_bytes() == initial
    replay = capture_dependencies(plan_path, tmp_path / "replay", replay=path)
    assert strict_object(replay.read_bytes())["results"] == results


def test_changed_recapture_aborts_publication(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(wire(plan(["Page:Present", "Page:Missing"])))

    def transport(values: dict[str, str | int]) -> bytes:
        return (
            response([page("Present", 1), {"title": "Missing", "ns": 0, "missing": True}])
            if "titles" in values
            else response([page("Present", 1, text="Changed bytes")])
        )

    with pytest.raises(ValueError, match="Exact recapture differs"):
        _ = capture_dependencies(plan_path, tmp_path / "capture", transport)
    assert set(tmp_path.iterdir()) == {plan_path}


def test_missing_or_remapped_pageid_is_only_a_hold() -> None:
    t = dependency_targets(wire(plan(["PageId:4"])))
    observed = inspect_response(response([{"pageid": 4, "missing": True}]), t)
    assert observed[0].status == "missing_recorded"
    assert observed[0].current is None
    observed = inspect_response(response([], interwiki=[{"title": "extern:Foo"}]), t)
    assert observed[0].status == "identity_remapping_held"


def test_dependency_plan_rejects_unscoped_or_forged_target() -> None:
    def make(entity: str, role: str) -> dict[str, object]:
        p = plan(["Page:Article"])
        why: dict[str, object] = {
            "kind": "lexical_observation",
            "source": "Page:Article",
            "predicate": role,
            "target": entity,
            "page": "Article",
            "pageid": 1,
            "revision": 101,
            "line": 1,
            "claim_confidence": "direct",
            "source_sha256": "0" * 64,
            "content_sha256": "1" * 64,
        }
        p["frontier"] = [target(entity, 1, depth=1, reason=why)]
        return p

    assert (
        dependency_targets(wire(make("LuaFunction:Module:Library#read", "calls function")))[0].key
        == "Module:Library"
    )
    bad = [
        ("Page:Module:Library/sandbox", "requires", "explicit scope"),
        ("Page:Template:Documentation", "transcludes", "explicit scope"),
        ("Page:Noise", "links", "links intent"),
        ("Page:Noise", "external", "Unexpected acquisition predicate"),
        ("PageId:4", "requires", "explicit seed"),
    ]
    for entity, role, match in bad:
        with pytest.raises(ValueError, match=match):
            _ = dependency_targets(wire(make(entity, role)))
    with pytest.raises(ValueError, match="Repeated acquisition target"):
        _ = dependency_targets(wire(plan(["Page:A", "Page:A"])))


@pytest.mark.parametrize(
    ("rows", "match"),
    [
        ([], "Incomplete dependency response"),
        ([page("Other", 1)], "Unexpected or repeated dependency response"),
        ([page("Article", 1, last=102)], "Revision timestamp or ID differs"),
        ([{**page("Article", 1), "revidhidden": False}], "Hidden dependency response"),
        ([{**page("Article", 1), "missing": True}], "Contradictory missing or invalid"),
        ([{"title": "Article", "ns": 1, "missing": True}], "different namespace"),
        (
            [{"title": "Article", "ns": 0, "missing": True, "invalid": False}],
            "Contradictory missing or invalid",
        ),
    ],
)
def test_invalid_response_rejected(rows: list[dict[str, object]], match: str) -> None:
    targets = dependency_targets(wire(plan(["Page:Article"])))
    with pytest.raises(ValueError, match=match):
        _ = inspect_response(response(rows), targets)


def test_literal_candidate_acquisition_keeps_confidence_and_pinned_scope(tmp_path: Path) -> None:
    p = plan(["Page:Template:Table"])
    seed = {
        "entity": "Page:Template:Table",
        "intent": "code",
        "first_line": 5,
        "last_line": 8,
        "revision": 101,
        "content_sha256": "1" * 64,
    }
    p["queries"] = [seed]
    why: dict[str, object] = {
        "kind": "lexical_observation",
        "source": "Page:Template:Table",
        "predicate": "invokes",
        "target": "Page:Module:Library",
        "page": "Template:Table",
        "pageid": 1,
        "revision": 101,
        "line": 6,
        "claim_confidence": "candidate",
        "source_sha256": "0" * 64,
        "content_sha256": "1" * 64,
    }
    row = target("Page:Module:Library", 1, depth=1, reason=why)
    row["status"] = "candidate_literal_not_in_supplied_sources"
    p["frontier"] = [row]
    t = dependency_targets(wire(p))[0]
    assert t.basis == "candidate_literal"
    assert t.key == "Module:Library"
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(wire(p))

    def transport(values: dict[str, str | int]) -> bytes:
        assert values["titles"] == "Module:Library"
        return response([page("Module:Library", 11, ns=828)])

    result = capture_dependencies(plan_path, tmp_path / "capture", transport)
    ledger = strict_object(result.read_bytes())
    row_result = cast("list[dict[str,object]]", ledger["results"])[0]
    assert row_result["request_basis"] == "candidate_literal"
    assert ledger["plan_witness_validation"] == "declared_metadata_not_reextracted"
    why["line"] = 9
    with pytest.raises(ValueError, match="outside pinned scope"):
        _ = dependency_targets(wire(p))
    why["line"] = 6
    why["content_sha256"] = "2" * 64
    with pytest.raises(ValueError, match="differs from pinned line scope"):
        _ = dependency_targets(wire(p))
    why["content_sha256"] = "1" * 64
    why["predicate"] = "links"
    with pytest.raises(ValueError, match="literal structural target"):
        _ = dependency_targets(wire(p))


def test_dependency_bound_precedes_semantic_inspection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(wire(plan(["Page:Article"])))
    monkeypatch.setattr(wiki_refresh, "MAX_TOTAL", 1)
    with pytest.raises(ValueError, match="Dependency capture exceeds byte bound"):
        _ = capture_dependencies(plan_path, tmp_path / "malformed", lambda _: b"{}")
    assert set(tmp_path.iterdir()) == {plan_path}


def test_mixed_recapture_decodes_each_response_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_path = tmp_path / "plan.json"
    _ = plan_path.write_bytes(wire(plan(["Page:Article", "Page:Missing"])))
    body = response([page("Article", 1)])
    initial = response([page("Article", 1), {"title": "Missing", "ns": 0, "missing": True}])
    decoded: list[bytes] = []
    original = wiki_refresh.response_query

    def counted(raw: bytes) -> tuple[str, dict[str, object]]:
        decoded.append(raw)
        return original(raw)

    monkeypatch.setattr(wiki_refresh, "response_query", counted)
    monkeypatch.setattr(wiki_dependencies, "response_query", counted)
    result = capture_dependencies(
        plan_path, tmp_path / "capture", lambda values: initial if "titles" in values else body
    )
    assert result.is_file()
    assert decoded == [initial, body]
