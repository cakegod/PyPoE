import json
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.wiki.poe2 import audit
from PyPoE.wiki.poe2.update_api import Snapshot, WikiAPI, WikiRefusal
from PyPoE.wiki.poe2.wiki_snapshot import SnapshotWiki, import_wiki, read_snapshot

GEM = Snapshot(
    "Falling Thunder",
    10,
    123,
    (Path(__file__).parent / "fixtures" / "falling_thunder_legacy.wiki").read_text(
        encoding="utf-8"
    ),
    "now",
)
ALIAS = Snapshot("Thunder", 11, 124, "#REDIRECT [[Falling Thunder]]", "now", redirect=True)


def test_reports_real_legacy_gem_shape_and_maintenance_markers():
    result = audit.review(GEM)
    assert result.topic == "gems" and "gem_effect_id" in result.missing
    assert "format" in result.reason
    text = "Prose\n{{Update|reason=Check {{il|Bow}}}} {{Stub}}\n<!-- TODO: add map -->"
    assert list(audit.tasks(text)) == [
        (2, "{{Update|reason=Check {{il|Bow}}}}"),
        (2, "{{Stub}}"),
        (3, "<!-- TODO: add map -->"),
    ]
    assert (
        audit.review(replace(GEM, text="{{Historical content}}\n" + GEM.text)).topic == "historical"
    )
    assert audit.review(replace(GEM, text="{{MonsterBox|name=Bear}}")).reason
    assert audit.review(replace(GEM, namespace=10004, text="{{Mod|id=abc}}")).missing == ()


def test_audit_captures_wanted_reports_and_round_trips_offline(monkeypatch, tmp_path):
    api = Mock()
    api.listings.side_effect = [
        [{"title": "Equipped", "value": "370"}],
        [],
        WikiRefusal("disabled", "Unavailable"),
    ]
    monkeypatch.setattr(audit, "WikiAPI", lambda: api)
    monkeypatch.setattr(audit, "import_wiki", lambda *args: iter([GEM, ALIAS]))
    output = tmp_path / "live"
    assert main_cli(["update", "audit", "-o", str(output)]) == 0
    stats = json.loads((output / "report.json").read_text())
    assert stats["topics"] == {"gems": 1, "redirects": 1}
    assert stats["issues"]["Wantedpages"] == 1 and len(stats["unavailable"]) == 1
    snapshot = output / "pages.jsonl.gz"
    assert list(read_snapshot(snapshot)) == [GEM, ALIAS]
    monkeypatch.setattr(audit, "WikiAPI", lambda: pytest.fail("No network for a replay"))
    other = tmp_path / "offline"
    assert main_cli(["update", "audit", "--snapshot", str(snapshot), "-o", str(other)]) == 0
    report = json.loads((other / "report.json").read_text())
    assert (
        report["topics"] == stats["topics"] and report["missing_fields"] == stats["missing_fields"]
    )


def test_snapshot_resolves_redirects_loops_and_namespace_titles():
    bad = replace(ALIAS, title="Bad", text="#redirect [[Bad]]")
    pages = SnapshotWiki(
        [GEM, ALIAS, bad, replace(ALIAS, title="Gone", text="#REDIRECT [[Missing]]")]
    )
    result = pages.snapshots(["Thunder", "falling_Thunder", "Bad", "Gone", "modifier:fire"])
    assert result["Thunder"] == result["falling_Thunder"] == GEM
    assert result["Bad"] is result["Gone"] is None
    assert result["modifier:fire"] == Snapshot("Modifier:Fire", 0, 0, "", "now", 10004)
    assert list(pages.listings("allpages", apnamespace=0)) == [{"title": "Falling Thunder"}]
    with pytest.raises(ValueError, match="read-only"):
        pages.login("unknown", "unused")


def test_revision_cache_resumes_without_reusing_deleted_rows(monkeypatch, tmp_path):
    state = {"now": "t1", "pages": [GEM, ALIAS]}
    reads = []

    def query(method, **params):
        assert method == "GET"
        rows = []
        if "pageids" in params:
            reads.append(params["pageids"])
        for page in state["pages"]:
            row = {
                "pageid": page.page_id,
                "ns": page.namespace,
                "title": page.title,
                "redirect": page.redirect,
                "lastrevid": page.revision,
            }
            if "pageids" in params:
                if str(page.page_id) not in params["pageids"].split("|"):
                    continue
                row["revisions"] = [
                    {
                        "revid": page.revision,
                        "slots": {"main": {"content": page.text, "contentmodel": page.model}},
                    }
                ]
            rows.append(row)
        return {"query": {"pages": rows}, "curtimestamp": state["now"]}

    api = WikiAPI()
    monkeypatch.setattr(api, "_request", query)

    def refresh():
        return list(import_wiki(api, tmp_path / "db", [0]))

    assert refresh() == [replace(GEM, server_time="t1"), replace(ALIAS, server_time="t1")]
    state["now"] = "t2"
    assert refresh()[0].server_time == "t2"
    state["pages"] = [replace(GEM, title="Moved", revision=555)]
    assert refresh() == [replace(state["pages"][0], server_time="t2")]
    assert reads == ["10|11", "10"]


def test_no_publish_from_an_archive(tmp_path):
    path = tmp_path / "saved.jsonl"
    path.write_text(json.dumps(asdict(GEM)))
    args = [
        "update",
        "run",
        "--only",
        "todos",
        "--snapshot",
        str(path),
        "-o",
        str(tmp_path / "out"),
    ]
    assert main_cli(args) == 0
    assert main_cli([*args, "--publish"]) != 0
