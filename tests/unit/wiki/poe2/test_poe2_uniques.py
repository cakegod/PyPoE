"""Fast tests for the offline unique page builder."""

import json
import os
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import ClassVar, Protocol, cast

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.wiki.poe2.uniques import UniquesParser
from tools.release import fetch_unique_snapshot as snapshot
from tools.release.fetch_unique_snapshot import fetch, parse_item, parse_list
lazy from tests._native import Native

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

FIXTURE = Path(__file__).parent / "fixtures" / "poe2db_uniques.json"
HTML_FIXTURES = Path(__file__).parent / "fixtures" / "poe2db"


TWO = 2
THREE = 3
REQUIRED_INTELLIGENCE = 14


def _args(path: str | Path = FIXTURE, names: list[str] | None = None) -> BuilderOptions:
    return BuilderOptions(format="template", unique_file=Path(path), name=tuple(names or []))


def _load_json(data: str | bytes) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(data))


@pytest.mark.shared_native
def test_unique_pages_use_base_mods_flavour_and_drop_info(native: Native | None) -> None:
    parser = UniquesParser(None, _args())
    rows = parser.all(_args())

    assert len(rows) == TWO
    widowhail = " ".join(rows[0].text.split())
    assert "|rarity_id = unique" in widowhail
    assert "|name = Widowhail" in widowhail
    assert "jewel_limit" not in widowhail
    assert "|class_id = Bow" in widowhail
    assert "|base_item = Crude Bow" in widowhail
    assert "|explicit1_text = (150-250)% increased bonuses gained from Equipped Quiver" in widowhail
    assert '|flavour_text = "A volley of arrows were loosed<br>from my bow"' in widowhail

    atziri = " ".join(rows[1].text.split())
    assert "|implicit1_text = Grants Skill: Level 16 Mirror of Refraction" in atziri
    assert "|drop_text = Dropped by Fate of the Vaal" in atziri
    assert "|explicit2_text = +(3-5) to Level of all Corrupted Spell Skill Gems" in atziri
    if native is not None:
        assert native("unique.pages", str(FIXTURE), []) == [[row.title, row.text] for row in rows]


@pytest.mark.shared_native
def test_unique_name_filter(native: Native | None) -> None:
    parser = UniquesParser(None, _args())
    rows = parser.all(_args(names=["Widowhail"]))

    assert [row.title for row in rows] == ["Widowhail"]
    if native is not None:
        assert native("unique.pages", str(FIXTURE), ["Widowhail"]) == [
            [row.title, row.text] for row in rows
        ]


@pytest.mark.shared_native
def test_unique_selection_keeps_snapshot_order_and_collapses_aliases(
    native: Native | None, tmp_path: Path
) -> None:
    source = _load_json(FIXTURE.read_bytes())
    uniques = cast("list[dict[str, object]]", source["uniques"])
    first, second = [str(row["name"]) for row in uniques]
    source["aliases"] = {"Old name": first}
    path = tmp_path / "snapshot.json"
    _write_text(path, json.dumps(source))
    parser = UniquesParser(None, _args(path))
    for selection in ([second, first, "Old name"], ["old name", second]):
        assert [p.title for p in parser.all(_args(path, selection))] == [first, second]
    if native is not None:
        for selected in ([second, first, "Old name"], ["old name", second]):
            assert native("unique.pages", str(path), selected) == [
                [p.title, p.text] for p in parser.all(_args(path, selected))
            ]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('{"uniques": [], "uniques": []}', "Duplicate JSON key"),
        ('{"uniques": [], "aliases": []}', "aliases"),
        ('{"uniques": [], "aliases": {" ": "Test"}}', "aliases"),
    ],
)
@pytest.mark.shared_native
def test_malformed_snapshot_fails_before_selection(
    native: Native | None, tmp_path: Path, text: str, message: str
) -> None:
    path = tmp_path / "snapshot.json"
    _write_text(path, text)
    with pytest.raises(ValueError, match=message):
        expect_result(UniquesParser(None, _args(path)))
    if native is not None:
        assert message in native.reject("unique.pages", str(path), [])


@pytest.mark.shared_native
def test_missing_unique_file_is_reported(native: Native | None, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Unique data file"):
        expect_result(UniquesParser(None, _args(path=tmp_path / "missing.json")))
    if native is not None:
        assert "Unique data file" in native.reject(
            "unique.pages", str(tmp_path / "missing.json"), []
        )


@pytest.mark.shared_native
def test_cache_hit_reports_cache_time(native: Native | None, tmp_path: Path) -> None:
    cache = tmp_path / "cached.html"
    _write_text(cache, "cached")
    os.utime(cache, (1700000000, 1700000000))
    text, fetched_at = fetch("https://example.invalid", cache, 0)
    assert text == "cached"
    assert fetched_at == "2023-11-14T22:13:20+00:00"
    if native is not None:
        assert native("unique.cached", str(cache)) == [text, fetched_at]


@pytest.mark.shared_native("unique.parse_item", "unique.parse_list")
@pytest.mark.usefixtures("check_native_calls")
def test_poe2db_html_parser_reads_page_and_list() -> None:
    rows = parse_list((HTML_FIXTURES / "list.html").read_text())
    assert rows == [
        {
            "name": "Test Unique",
            "source_url": "https://poe2db.tw/us/Test_Unique",
            "slug": "Test_Unique",
            "section": "Weapon Unique",
        }
    ]

    data = parse_item(
        (HTML_FIXTURES / "page.html").read_text(),
        rows[0],
        "2026-12-10T00:00:00+00:00",
    )
    assert data.get("name") == "Test Unique"
    assert data.get("class_id") == "Wand"
    assert data.get("base_item") == "Test Base"
    assert data.get("required_intelligence") == REQUIRED_INTELLIGENCE
    assert data.get("implicit_mods") == ["Grants Skill: Test Skill"]
    assert data.get("explicit_mods") == ["+(10\u201420) to maximum Mana"]
    assert data.get("flavour_text") == "First line\nSecond line"
    assert data.get("drop_info") == "Dropped by Test Boss"
    assert data.get("fetched_at") == "2026-12-10T00:00:00+00:00"


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_unique_pages")
def test_named_refresh_merges_fresh_pages_without_recrawling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "candidate.json"
    old = _load_json(FIXTURE.read_text())
    monkeypatch.setattr(snapshot, "SNAPSHOT", FIXTURE)
    cache = tmp_path / "cache"
    (cache / "pages").mkdir(parents=True)
    _write_text(cache / "Unique_item.html", "stale list")
    _write_text(cache / "pages" / "Test_Unique.html", "stale item")
    links = (HTML_FIXTURES / "list.html").read_text()
    page = (HTML_FIXTURES / "page.html").read_text()
    pages = {
        snapshot.LIST_URL: links
        + links.replace("Test_Unique", "Widowhail").replace("Test Unique", "Widowhail"),
        "https://poe2db.tw/us/Test_Unique": page,
        "https://poe2db.tw/us/Widowhail": page.replace("Test Unique", "Widowhail"),
    }
    requests: list[str] = []

    class Response(BytesIO):
        headers: ClassVar[dict[str, str]] = {"content-type": "text/html"}

    class _UrlRequest(Protocol):
        full_url: str

    def fetch_page(request: _UrlRequest, timeout: int) -> Response:
        del timeout
        requests.append(request.full_url)
        return Response(pages[request.full_url].encode())

    monkeypatch.setattr(urllib.request, "urlopen", fetch_page)
    options = ["--out", str(out), "--cache", str(cache), "--delay", "0"]
    snapshot.main([*options, "--name", "Test Unique", "--name", "Test Unique"])
    first = _load_json(out.read_text())
    first_uniques = cast("list[dict[str, object]]", first["uniques"])
    old_uniques = cast("list[dict[str, object]]", old["uniques"])
    assert first_uniques[:2] == old_uniques
    snapshot.main([*options, "--name", "Widowhail"])
    merged = _load_json(out.read_text())
    assert merged["count"] == THREE
    assert merged["fetched_at"] == old["fetched_at"]
    updated, untouched, added = cast("list[dict[str, object]]", merged["uniques"])
    assert updated["name"] == "Widowhail"
    assert updated["base_item"] == "Test Base"
    assert updated["flavour_text"] == old_uniques[0]["flavour_text"]
    assert untouched == old_uniques[1]
    assert added == first_uniques[2]
    assert added["source_url"] == "https://poe2db.tw/us/Test_Unique"
    assert not added["flavour_text"]
    assert requests == [
        snapshot.LIST_URL,
        added["source_url"],
        snapshot.LIST_URL,
        updated["source_url"],
    ]
    assert (cache / "Unique_item.html").read_text() == "stale list"


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_unique_pages")
def test_named_refresh_never_replaces_output_on_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "candidate.json"
    original = FIXTURE.read_bytes()
    _write_bytes(out, original)
    links = (HTML_FIXTURES / "list.html").read_text()
    page = (HTML_FIXTURES / "page.html").read_text()
    options = ["--out", str(out), "--name", "Test Unique"]
    pages = {snapshot.LIST_URL: links, "https://poe2db.tw/us/Test_Unique": page}

    def fake_fetch(url: str, *_args: object) -> tuple[str, str]:
        return pages[url], "2026-12-13T00:00:00Z"

    monkeypatch.setattr(snapshot, "fetch", fake_fetch)
    with pytest.raises(SystemExit, match="found 0"):
        snapshot.main([*options, "--name", "Absent"])
    with pytest.raises(SystemExit):
        snapshot.main(["--name", "Test Unique"])
    with pytest.raises(SystemExit):
        snapshot.main([*options, "--limit", "1"])
    pages[snapshot.LIST_URL] = links + links.replace("Test_Unique", "Other_Page")
    with pytest.raises(SystemExit, match="found 2"):
        snapshot.main(options)
    pages[snapshot.LIST_URL] = links.replace("Test_Unique", "Widowhail")
    with pytest.raises(SystemExit, match="URL changed"):
        snapshot.main(options)
    pages[snapshot.LIST_URL] = links + links.replace("Test_Unique", "Widowhail").replace(
        "Test Unique", "Widowhail"
    )
    pages["https://poe2db.tw/us/Widowhail"] = page.replace("Test Unique", "Widowhail")
    pages["https://poe2db.tw/us/Test_Unique"] = page + page
    with pytest.raises(SystemExit, match="could not be parsed"):
        snapshot.main(["--name", "Widowhail", *options])
    assert out.read_bytes() == original
    _write_text(out, '{"schema_version": 2, "uniques": []}')
    with pytest.raises(SystemExit, match="version 1"):
        snapshot.main(options)
    assert out.read_text() == '{"schema_version": 2, "uniques": []}'

    invalid = _load_json(original)
    invalid_uniques = cast("list[dict[str, object]]", invalid["uniques"])
    invalid_uniques[0]["flavour_text"] = []
    _write_text(out, json.dumps(invalid))
    with pytest.raises(SystemExit, match="version 1"):
        snapshot.main(options)
    assert json.loads(out.read_text()) == invalid


@pytest.fixture
def refresh_unique_pages(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> None:
    if native is None:
        return
    from tests._exchange import console, service

    def main(args: list[str]) -> None:
        def retrieve(url: str) -> tuple[str, str]:
            assert snapshot.fetch.__module__.startswith(
                "tests."
            ) or urllib.request.urlopen.__module__.startswith("tests.")
            return snapshot.fetch(url, None, 0)

        code = console(native, "unique.refresh", [args, str(FIXTURE)], service({"fetch": retrieve}))
        if code:
            raise SystemExit(code)

    monkeypatch.setattr(snapshot, "main", main)
