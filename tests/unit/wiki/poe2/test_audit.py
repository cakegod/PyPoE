import gzip
import json
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.wiki.poe2.publishing import audit
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiAPI, WikiRefusal
from PyPoE.wiki.poe2.publishing.wiki_snapshot import SnapshotWiki, import_wiki, read_snapshot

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
    assert main_cli(["wiki", "audit", "--live", "--output-dir", str(output)]) == 0
    stats = json.loads((output / "report.json").read_text())
    assert stats["topics"] == {"gems": 1, "redirects": 1}
    assert stats["issues"]["Wantedpages"] == 1 and len(stats["unavailable"]) == 1
    snapshot = output / "pages.jsonl.gz"
    assert list(read_snapshot(snapshot)) == [GEM, ALIAS]
    monkeypatch.setattr(audit, "WikiAPI", lambda: pytest.fail("No network for a replay"))
    other = tmp_path / "offline"
    assert (
        main_cli(["wiki", "audit", "--wiki-snapshot", str(snapshot), "--output-dir", str(other)])
        == 0
    )
    report = json.loads((other / "report.json").read_text())
    assert (
        report["topics"] == stats["topics"] and report["missing_fields"] == stats["missing_fields"]
    )


@pytest.mark.parametrize("suffix", [".jsonl", ".jsonl.gz"])
def test_interrupted_audit_cannot_leave_a_replayable_prefix(
    tmp_path, exporter_cli, monkeypatch, suffix
):
    monkeypatch.setattr(audit, "WikiAPI", lambda: pytest.fail("No network for a replay"))
    source = tmp_path / f"capture{suffix}"
    output = tmp_path / "audit"
    records = [replace(GEM, text="Éditorial\n{{Todo|verify}}"), ALIAS]
    raw = "".join(json.dumps(asdict(p), ensure_ascii=False) + "\n" for p in records).encode()
    # The first page is valid. Even gzip's final checksum can fail after yielding pages.
    complete = gzip.compress(raw) if suffix == ".jsonl.gz" else raw
    broken = complete[:-8]
    source.write_bytes(broken)
    args = ("wiki", "audit", "--wiki-snapshot", source, "--output-dir", output)
    failed = exporter_cli(*args)
    assert failed.returncode == 1 and not failed.stdout
    assert not list(output.iterdir())
    assert source.name in failed.stderr and source.read_bytes() == broken

    source.write_bytes(complete)
    assert exporter_cli(*args).returncode == 0
    assert list(read_snapshot(output / "pages.jsonl.gz")) == records
    assert json.loads((output / "report.json").read_text())["pages"] == 2
    assert json.loads((output / "issues.jsonl").read_text())["line"] == 2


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
    now = "t1"
    pages = [GEM, ALIAS]
    reads = []

    def query(method, **params):
        assert method == "GET"
        rows = []
        if "pageids" in params:
            reads.append(params["pageids"])
        for page in pages:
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
        return {"query": {"pages": rows}, "curtimestamp": now}

    api = WikiAPI()
    monkeypatch.setattr(api, "_request", query)

    def refresh():
        return list(import_wiki(api, tmp_path / "db", [0]))

    assert refresh() == [replace(GEM, server_time="t1"), replace(ALIAS, server_time="t1")]
    now = "t2"
    assert refresh()[0].server_time == "t2"
    pages = [replace(GEM, title="Moved", revision=555)]
    assert refresh() == [replace(pages[0], server_time="t2")]
    assert reads == ["10|11", "10"]


def test_no_publish_from_an_archive(tmp_path, capsys):
    path = tmp_path / "saved.jsonl"
    path.write_text(json.dumps(asdict(GEM)))
    args = [
        "release",
        "preview",
        "--topic",
        "todo",
        "--wiki-snapshot",
        str(path),
        "--state-dir",
        str(tmp_path / "out"),
    ]
    assert main_cli(args) == 0
    preview = capsys.readouterr()
    assert "Snapshot preview only" in preview.out and "--publish" not in preview.out
    with pytest.raises(SystemExit) as exc:
        main_cli(["release", "publish", "--patch", "1.0.0.1", "--limit", "2", *args[2:]])
    assert exc.value.code == 2 and "--wiki-snapshot" in capsys.readouterr().err

    path.write_text("{")
    assert main_cli(args) == 1
    failed = capsys.readouterr()
    assert "line 1" in failed.err and "--publish" not in failed.out


def test_item_discovery_rechecks_revisions_and_only_downloads_changes(tmp_path, monkeypatch):
    api = WikiAPI()
    rows = {i: {"title": f"Item {i}", "ns": 0, "pageid": i, "lastrevid": i} for i in range(1, 502)}
    calls = []
    now = "first"

    def query(method, **params):
        calls.append(params)
        assert method == "GET" and params["curtimestamp"] == 1
        result = {"curtimestamp": now}
        if "pageids" in params:
            pages = []
            for key in params["pageids"].split("|"):
                row = rows[int(key)]
                revision = row["lastrevid"]
                slot = {"contentmodel": "wikitext", "content": f"version {revision}"}
                pages.append(row | {"revisions": [{"revid": revision, "slots": {"main": slot}}]})
        else:
            assert params["generator"] == "embeddedin" and params["prop"] == "info"
            assert params["geititle"] == "Template:Item" and params["geinamespace"] == 0
            assert params["geifilterredir"] == "nonredirects" and params["geilimit"] == 500
            pages = list(rows.values())
            if "geicontinue" in params:
                assert params["continue"] == "-||"
                pages = pages[500:]
            elif len(pages) > 500:
                result["continue"] = {"geicontinue": "next", "continue": "-||"}
                pages = pages[:500]
        return result | {"query": {"pages": pages}}

    monkeypatch.setattr(api, "_request", query)

    def refresh():
        calls.clear()
        return {p.page_id: p for p in import_wiki(api, tmp_path / "db", [0], items_only=True)}

    assert len(refresh()) == 501
    assert len(calls) == 13  # two index reads plus eleven batches of content
    now = "second"
    assert refresh()[501].server_time == now
    assert len(calls) == 2
    del rows[2]
    rows[501]["lastrevid"] = 502
    pages = refresh()
    assert len(calls) == 2 and calls[-1]["pageids"] == "501"
    assert 2 not in pages and pages[501].text == "version 502"


def test_dump_seed_validates_live_revisions_and_never_feeds_publish(tmp_path, monkeypatch):
    from PyPoE.wiki.poe2.publishing.wiki_dump import seed_dump

    dump = tmp_path / "dump.xml.gz"
    cache = tmp_path / "wiki.sqlite3"
    xml = b"""<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">
    <siteinfo><base>https://www.poe2wiki.net/wiki/Main_Page</base></siteinfo>
    <page><title>One</title><ns>0</ns><id>1</id><revision><id>4</id><text>Seed</text></revision></page>
    <page><title>Two</title><ns>0</ns><id>2</id><revision><id>2</id><text>Stale</text></revision></page>
    </mediawiki>"""
    dump.write_bytes(gzip.compress(xml))
    assert seed_dump(dump, cache) == 2
    for damaged in (
        xml.replace(b"www.poe2wiki.net", b"example.org"),
        xml[:-20],
        b"<!DOCTYPE test>" + xml,
    ):
        dump.write_bytes(gzip.compress(damaged))
        with pytest.raises(ValueError, match=r"PoE2Wiki|XML dump|DTDForbidden"):
            seed_dump(dump, cache)

    api = WikiAPI()
    downloads = []

    def request(method, **params):
        rows: list[dict] = [
            {"title": name, "ns": 0, "pageid": key, "lastrevid": 4}
            for key, name in enumerate(("One", "Two"), 1)
        ]
        if "pageids" in params:
            downloads.append(params["pageids"])
            rows = [r for r in rows if str(r["pageid"]) in params["pageids"].split("|")]
            for row in rows:
                row["revisions"] = [
                    {"revid": 4, "slots": {"main": {"content": "Live", "contentmodel": "wikitext"}}}
                ]
        return {"query": {"pages": rows}, "curtimestamp": "now"}

    monkeypatch.setattr(api, "_request", request)
    pages = {p.title: p for p in import_wiki(api, cache, [0], preview=True)}
    assert pages["One"].text == "Seed" and pages["One"].server_time == "now"
    assert pages["Two"].text == "Live" and downloads == ["2"]
    assert [p.text for p in import_wiki(api, cache, [0])] == ["Live", "Live"]
    assert downloads == ["2", "1"]


def test_authenticated_audit_reuses_read_limits_without_an_edit_token(monkeypatch, tmp_path):
    api = Mock(title_limit=500, list_limit=5000)
    api.listings.return_value = []
    monkeypatch.setattr(audit, "WikiAPI", lambda: api)
    monkeypatch.setattr(audit, "import_wiki", lambda *args: iter([GEM]))
    monkeypatch.setenv("PYPOE_READ_USER", "Test@Read")
    monkeypatch.setenv("PYPOE_READ_PASSWORD", "test-only")
    args = ["wiki", "audit", "--live", "--login-reader", "--output-dir", str(tmp_path)]
    assert main_cli(args) == 0
    api.login_reader.assert_called_once_with("Test@Read", "test-only")
    assert not api.enable_edits.called and not api.login.called
    assert api.listings.call_args.kwargs["qplimit"] == 5000
    assert json.loads((tmp_path / "report.json").read_text())["read_batch_limit"] == 500
