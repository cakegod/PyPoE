import gzip
import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, cast

import msgspec
import pytest

from pypoe.cli.frontend import main_cli
from pypoe.wiki import audit
from pypoe.wiki.api import Snapshot, WikiAPI, WikiRefusalError
from pypoe.wiki.audit_text import tasks
from pypoe.wiki.sites import POE2, Site
from pypoe.wiki.snapshot import SnapshotWiki, import_wiki, read_snapshot
lazy from tests._native import Native
lazy from tests.conftest import CliResult

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text
from ._spy import Spy, VoidSpy

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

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


TWO = 2
THIRTEEN = 13
PAGE_LIMIT = 500
SHARD_LIMIT = 501
LIST_LIMIT = 5000


def _json_dict(path: Path) -> dict[str, object]:
    return msgspec.json.decode(path.read_bytes(), type=dict[str, object])


class _ClosingSession:
    def close(self) -> None:
        del self


class _FakeAuditAPI:
    site: Site = POE2
    title_limit: int = 500
    list_limit: int = 5000

    session: _ClosingSession

    def __init__(self) -> None:
        self.listings: Spy[Iterable[dict[str, object]]] = Spy(return_value=iter(()))
        self.login_reader: Spy[frozenset[str]] = Spy(return_value=frozenset())
        self.login: VoidSpy = VoidSpy()
        self.enable_edits: VoidSpy = VoidSpy()
        self.session = _ClosingSession()


@pytest.mark.shared_native
def test_reports_real_legacy_gem_shape_and_maintenance_markers(native: Native | None) -> None:
    result = audit.review(GEM)
    assert result.topic == "gems"
    assert "gem_effect_id" in result.missing
    assert "format" in result.reason
    text = "Prose\n{{Update|reason=Check {{il|Bow}}}} {{Stub}}\n<!-- TODO: add map -->"
    assert list(tasks(text)) == [
        (2, "{{Update|reason=Check {{il|Bow}}}}"),
        (2, "{{Stub}}"),
        (3, "<!-- TODO: add map -->"),
    ]
    assert (
        audit.review(replace(GEM, text="{{Historical content}}\n" + GEM.text)).topic == "historical"
    )
    assert audit.review(replace(GEM, text="{{MonsterBox|name=Bear}}")).reason
    assert audit.review(replace(GEM, namespace=10004, text="{{Mod|id=abc}}")).missing == ()
    if native is not None:
        assert native("audit.tasks", text) == [list(v) for v in tasks(text)]
        for page in (
            GEM,
            replace(GEM, text="{{Historical content}}\n" + GEM.text),
            replace(GEM, text="{{MonsterBox|name=Bear}}"),
            replace(GEM, namespace=10004, text="{{Mod|id=abc}}"),
        ):
            review = audit.review(page)
            assert native("audit.review", 2, page) == [
                review.topic,
                list(review.missing),
                review.reason,
            ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("audit_cli")
def test_audit_captures_wanted_reports_and_round_trips_offline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    api = _FakeAuditAPI()
    api.listings.side_effect = [
        [{"title": "Equipped", "value": "370"}],
        [],
        WikiRefusalError("disabled", "Unavailable"),
    ]

    def api_factory(_game: int = TWO) -> _FakeAuditAPI:
        return api

    def imported_gems(*_args: object) -> Iterable[Snapshot]:
        return iter([GEM, ALIAS])

    monkeypatch.setattr(audit, "WikiAPI", api_factory)
    monkeypatch.setattr(audit, "import_wiki", imported_gems)
    output = tmp_path / "live"
    assert main_cli(["wiki", "audit", "--live", "--output-dir", str(output)]) == 0
    stats = _json_dict(output / "report.json")
    assert stats["topics"] == {"gems": 1, "redirects": 1}
    assert cast("dict[str, object]", stats["issues"])["Wantedpages"] == 1
    assert len(cast("list[object]", stats["unavailable"])) == 1
    snapshot = output / "pages.jsonl.gz"
    assert list(read_snapshot(snapshot)) == [GEM, ALIAS]

    def no_api() -> NoReturn:
        pytest.fail("No network for a replay")

    monkeypatch.setattr(audit, "WikiAPI", no_api)
    other = tmp_path / "offline"
    assert (
        main_cli(["wiki", "audit", "--wiki-snapshot", str(snapshot), "--output-dir", str(other)])
        == 0
    )
    report = _json_dict(other / "report.json")
    assert report["topics"] == stats["topics"]
    assert report["missing_fields"] == stats["missing_fields"]


@pytest.mark.parametrize("suffix", [".jsonl", ".jsonl.gz"])
@pytest.mark.shared_cli
def test_interrupted_audit_cannot_leave_a_replayable_prefix(
    tmp_path: Path,
    exporter_cli: Callable[..., CliResult],
    monkeypatch: pytest.MonkeyPatch,
    suffix: str,
) -> None:
    def no_api() -> NoReturn:
        pytest.fail("No network for a replay")

    monkeypatch.setattr(audit, "WikiAPI", no_api)
    source = tmp_path / f"capture{suffix}"
    output = tmp_path / "audit"
    records = [replace(GEM, text="Éditorial\n{{Todo|verify}}"), ALIAS]
    raw = "".join(json.dumps(asdict(p), ensure_ascii=False) + "\n" for p in records).encode()
    # The first page is valid. Even gzip's final checksum can fail after yielding pages.
    complete = gzip.compress(raw) if suffix == ".jsonl.gz" else raw
    broken = complete[:-8]
    _write_bytes(source, broken)
    args = ("wiki", "audit", "--wiki-snapshot", source, "--output-dir", output)
    failed = exporter_cli(*args)
    assert failed.returncode == 1
    assert not failed.stdout
    assert not list(output.iterdir())
    assert source.name in failed.stderr
    assert source.read_bytes() == broken

    _write_bytes(source, complete)
    assert exporter_cli(*args).returncode == 0
    assert list(read_snapshot(output / "pages.jsonl.gz")) == records
    assert json.loads((output / "report.json").read_text())["pages"] == TWO
    assert json.loads((output / "issues.jsonl").read_text())["line"] == TWO


@pytest.mark.shared_native
def test_snapshot_resolves_redirects_loops_and_namespace_titles(native: Native | None) -> None:
    bad = replace(ALIAS, title="Bad", text="#redirect [[Bad]]")
    pages = SnapshotWiki(
        [GEM, ALIAS, bad, replace(ALIAS, title="Gone", text="#REDIRECT [[Missing]]")]
    )
    result = pages.snapshots(["Thunder", "falling_Thunder", "Bad", "Gone", "modifier:fire"])
    assert result["Thunder"] == result["falling_Thunder"] == GEM
    assert result["Bad"] is result["Gone"] is None
    assert result["modifier:fire"] is None
    result = SnapshotWiki([GEM], complete=[10004]).snapshots(["modifier:fire"])
    assert result["modifier:fire"] == Snapshot("Modifier:Fire", 0, 0, "", "now", 10004)
    assert list(pages.listings("allpages", apnamespace=0)) == [{"title": "Falling Thunder"}]
    with pytest.raises(ValueError, match="read-only"):
        pages.login("unknown", "unused")
    if native is not None:
        from tests._native import _transport

        queries = ["Thunder", "falling_Thunder", "Bad", "Gone", "modifier:fire"]
        assert native(
            "snapshot.resolve",
            2,
            [GEM, ALIAS, bad, replace(ALIAS, title="Gone", text="#REDIRECT [[Missing]]")],
            [],
            queries,
            0,
        ) == _transport([pages.snapshots(queries), [{"title": "Falling Thunder"}]])
        assert native("snapshot.resolve", 2, [GEM], [10004], ["modifier:fire"], 0) == _transport(
            [result, [{"title": "Falling Thunder"}]]
        )
        assert "read-only" in native.reject("snapshot.login", 2, [GEM])


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_revision_cache_resumes_without_reusing_deleted_rows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    now = "t1"
    pages = [GEM, ALIAS]
    reads: list[object] = []

    def query(method: str, **params: object) -> dict[str, object]:
        assert method == "GET"
        rows: list[dict[str, object]] = []
        pageids = params.get("pageids")
        if isinstance(pageids, str):
            reads.append(pageids)
        for page in pages:
            row: dict[str, object] = {
                "pageid": page.page_id,
                "ns": page.namespace,
                "title": page.title,
                "redirect": page.redirect,
                "lastrevid": page.revision,
            }
            if isinstance(pageids, str):
                if str(page.page_id) not in pageids.split("|"):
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

    def refresh() -> list[Snapshot]:
        return list(import_wiki(api, tmp_path / "db", [0]))

    assert refresh() == [replace(GEM, server_time="t1"), replace(ALIAS, server_time="t1")]
    now = "t2"
    assert refresh()[0].server_time == "t2"
    pages = [replace(GEM, title="Moved", revision=555)]
    assert refresh() == [replace(pages[0], server_time="t2")]
    assert reads == ["10|11", "10"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("audit_cli")
def test_no_publish_from_an_archive(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "saved.jsonl"
    _write_text(path, json.dumps(asdict(GEM)))
    args = [
        "wiki",
        "compare",
        "--topic",
        "todo",
        "--wiki-snapshot",
        str(path),
        "--state-dir",
        str(tmp_path / "out"),
    ]
    assert main_cli(args) == 0
    preview = capsys.readouterr()
    assert "Snapshot preview only" in preview.out
    assert "--publish" not in preview.out
    with pytest.raises(SystemExit) as exc:
        expect_result(
            main_cli(
                [
                    "wiki",
                    "publish",
                    "approved.json",
                    "--sha256",
                    "a" * 64,
                    "--wiki-snapshot",
                    str(path),
                ]
            )
        )
    assert exc.value.code == TWO
    assert "--wiki-snapshot" in capsys.readouterr().err

    _write_text(path, "{")
    assert main_cli(args) == 1
    failed = capsys.readouterr()
    assert "line 1" in failed.err
    assert "--publish" not in failed.out


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_item_discovery_rechecks_revisions_and_only_downloads_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = WikiAPI()
    rows: dict[int, dict[str, object]] = {
        i: {"title": f"Item {i}", "ns": 0, "pageid": i, "lastrevid": i} for i in range(1, 502)
    }
    calls: list[dict[str, object]] = []
    now = "first"

    def query(method: str, **params: object) -> dict[str, object]:
        calls.append(params)
        assert method == "GET"
        assert params["curtimestamp"] == 1
        result: dict[str, object] = {"curtimestamp": now}
        if "pageids" in params:
            pageids = params["pageids"]
            assert isinstance(pageids, str)
            pages: list[dict[str, object]] = []
            for key in pageids.split("|"):
                row = rows[int(key)]
                revision = row["lastrevid"]
                slot = {"contentmodel": "wikitext", "content": f"version {revision}"}
                pages.append(row | {"revisions": [{"revid": revision, "slots": {"main": slot}}]})
        else:
            assert params["generator"] == "embeddedin"
            assert params["prop"] == "info"
            assert params["geititle"] == "Template:Item"
            assert params["geinamespace"] == 0
            assert params["geifilterredir"] == "nonredirects"
            assert params["geilimit"] == PAGE_LIMIT
            pages = list(rows.values())
            if "geicontinue" in params:
                assert params["continue"] == "-||"
                pages = pages[500:]
            elif len(pages) > PAGE_LIMIT:
                result["continue"] = {"geicontinue": "next", "continue": "-||"}
                pages = pages[:500]
        return result | {"query": {"pages": pages}}

    monkeypatch.setattr(api, "_request", query)

    def refresh() -> dict[int, Snapshot]:
        calls.clear()
        return {p.page_id: p for p in import_wiki(api, tmp_path / "db", [0], items_only=True)}

    assert len(refresh()) == SHARD_LIMIT
    assert len(calls) == THIRTEEN  # two index reads plus eleven batches of content
    now = "second"
    assert refresh()[501].server_time == now
    assert len(calls) == TWO
    del rows[2]
    rows[501]["lastrevid"] = 502
    pages = refresh()
    assert len(calls) == TWO
    assert calls[-1]["pageids"] == "501"
    assert TWO not in pages
    assert pages[501].text == "version 502"


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_dump_seed_validates_live_revisions_and_never_feeds_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki.poe2.publishing.wiki_dump import seed_dump

    dump = tmp_path / "dump.xml.gz"
    cache = tmp_path / "wiki.sqlite3"
    xml = b"""<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">
    <siteinfo><base>https://www.poe2wiki.net/wiki/Main_Page</base></siteinfo>
    <page><title>One</title><ns>0</ns><id>1</id><revision><id>4</id><text>Seed</text></revision></page>
    <page><title>Two</title><ns>0</ns><id>2</id><revision><id>2</id><text>Stale</text></revision></page>
    </mediawiki>"""
    _write_bytes(dump, gzip.compress(xml))
    assert seed_dump(dump, cache) == TWO
    for damaged in (
        xml.replace(b"www.poe2wiki.net", b"example.org"),
        xml[:-20],
        b"<!DOCTYPE test>" + xml,
    ):
        _write_bytes(dump, gzip.compress(damaged))
        with pytest.raises(ValueError, match=r"PoE2Wiki|XML dump|DTDForbidden"):
            expect_result(seed_dump(dump, cache))

    api = WikiAPI()
    downloads: list[object] = []

    def request(_method: str, **params: object) -> dict[str, object]:
        rows: list[dict[str, object]] = [
            {"title": name, "ns": 0, "pageid": key, "lastrevid": 4}
            for key, name in enumerate(("One", "Two"), 1)
        ]
        pageids = params.get("pageids")
        if isinstance(pageids, str):
            downloads.append(pageids)
            rows = [r for r in rows if str(r["pageid"]) in pageids.split("|")]
            for row in rows:
                row["revisions"] = [
                    {"revid": 4, "slots": {"main": {"content": "Live", "contentmodel": "wikitext"}}}
                ]
        return {"query": {"pages": rows}, "curtimestamp": "now"}

    monkeypatch.setattr(api, "_request", request)
    pages = {p.title: p for p in import_wiki(api, cache, [0], preview=True)}
    assert pages["One"].text == "Seed"
    assert pages["One"].server_time == "now"
    assert pages["Two"].text == "Live"
    assert downloads == ["2"]
    assert [p.text for p in import_wiki(api, cache, [0])] == ["Live", "Live"]
    assert downloads == ["2", "1"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("audit_cli")
def test_authenticated_audit_reuses_read_limits_without_an_edit_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    api = _FakeAuditAPI()
    api.listings.return_value = iter(())

    def api_factory(_game: int = TWO) -> _FakeAuditAPI:
        return api

    def imported_gem(*_args: object) -> Iterable[Snapshot]:
        return iter([GEM])

    monkeypatch.setattr(audit, "WikiAPI", api_factory)
    monkeypatch.setattr(audit, "import_wiki", imported_gem)
    monkeypatch.setenv("PYPOE_READ_USER", "Test@Read")
    monkeypatch.setenv("PYPOE_READ_PASSWORD", "test-only")
    args = ["wiki", "audit", "--live", "--login-reader", "--output-dir", str(tmp_path)]
    assert main_cli(args) == 0
    api.login_reader.assert_called_once_with("Test@Read", "test-only")
    assert not api.enable_edits.called
    assert not api.login.called
    assert api.listings.call_args is not None
    assert api.listings.call_args.kwargs["qplimit"] == LIST_LIMIT
    assert json.loads((tmp_path / "report.json").read_text())["read_batch_limit"] == PAGE_LIMIT


@pytest.mark.parametrize(
    "problem",
    [
        "warnings",
        "no pages",
        "empty index",
        "missing ID",
        "bool ID",
        "duplicate ID",
        "duplicate title",
        "stuck",
        "bad token",
        "extra page",
        "missing content",
        "stale revision",
        "different text",
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_incomplete_or_contradictory_item_index_stops_the_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: str
) -> None:
    api = WikiAPI()
    row: dict[str, object] = {"pageid": 1, "ns": 0, "title": "One", "lastrevid": 7}
    slot: dict[str, object] = {"contentmodel": "wikitext", "content": "{{Item}}"}
    page: dict[str, object] = row | {"revisions": [{"revid": 7, "slots": {"main": slot}}]}

    def response(*rows: dict[str, object]) -> dict[str, object]:
        return {"query": {"pages": list(rows)}, "curtimestamp": "now"}

    invalid: dict[str, list[dict[str, object]]] = {
        "warnings": [response(row) | {"warnings": {"truncated": True}}],
        "no pages": [{"query": {}, "curtimestamp": "now"}],
        "empty index": [response()],
        "missing ID": [response({"title": "One"})],
        "bool ID": [response(row | {"pageid": True})],
        "duplicate ID": [response(row, row | {"title": "Other"})],
        "duplicate title": [response(row, row | {"pageid": 2})],
        "stuck": [response() | {"continue": {"geicontinue": "a"}}] * 2,
        "bad token": [response(row) | {"continue": {}}],
        "extra page": [response(row), response(page, page | {"pageid": 2})],
        "missing content": [response(row), response(row)],
        "stale revision": [
            response(row),
            response(page | {"lastrevid": 8, "revisions": [{"revid": 8, "slots": {"main": slot}}]}),
        ],
        "different text": [
            response(row),
            response(page) | {"continue": {"rvcontinue": "next"}},
            response(
                page | {"revisions": [{"revid": 7, "slots": {"main": slot | {"content": "other"}}}]}
            ),
        ],
    }
    request = Spy[dict[str, object]](side_effect=invalid[problem] + [response(page)])
    monkeypatch.setattr(api, "_request", request)
    cache = tmp_path / "pages.db"
    with pytest.raises(ValueError, match=r"[Ww]iki|changed"):
        expect_result(list(import_wiki(api, cache, [0], items_only=True)))
    request.side_effect = [response(row), response(page)]
    [restored] = import_wiki(api, cache, [0], items_only=True)
    assert restored.text == "{{Item}}"
    assert request.call_args is not None
    assert request.call_args.kwargs["pageids"] == "1"


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_empty_allpages_namespace_is_not_an_incomplete_item_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = WikiAPI()
    empty: dict[str, object] = {"batchcomplete": True, "curtimestamp": "now"}
    monkeypatch.setattr(api, "_request", Spy[dict[str, object]](return_value=empty))
    assert not list(import_wiki(api, tmp_path / "db", [0]))
    with pytest.raises(ValueError, match="Incomplete wiki"):
        expect_result(list(import_wiki(api, tmp_path / "db", [0], items_only=True)))


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_cached_body_must_still_match_the_indexed_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sqlite3
    from contextlib import closing

    api = WikiAPI()
    info = {"pageid": 10, "ns": 0, "title": GEM.title, "lastrevid": GEM.revision}
    slot = {"contentmodel": "wikitext", "content": GEM.text}
    page = info | {"revisions": [{"revid": GEM.revision, "slots": {"main": slot}}]}
    rows = (info, page, info)
    request = Spy[dict[str, object]](
        side_effect=[{"query": {"pages": [r]}, "curtimestamp": "now"} for r in rows]
    )
    monkeypatch.setattr(api, "_request", request)
    cache = tmp_path / "pages.db"
    assert list(import_wiki(api, cache, [0], items_only=True)) == [GEM]
    with closing(sqlite3.connect(cache)) as db, db:
        expect_result(db.execute("UPDATE wiki SET data=?", (json.dumps(asdict(ALIAS)),)))
    with pytest.raises(ValueError, match="cache mismatch"):
        expect_result(list(import_wiki(api, cache, [0], items_only=True)))
