"""Fast tests for the offline unique page builder."""

import json
import os
from argparse import Namespace
from io import BytesIO
from pathlib import Path
from typing import ClassVar, Protocol

import pytest

from PyPoE.wiki.poe2.uniques import UniquesParser
from tools.release import fetch_unique_snapshot as snapshot
from tools.release.fetch_unique_snapshot import fetch, parse_item, parse_list

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

FIXTURE = Path(__file__).parent / "fixtures" / "poe2db_uniques.json"
HTML_FIXTURES = Path(__file__).parent / "fixtures" / "poe2db"


TWO = 2
THREE = 3
REQUIRED_INTELLIGENCE = 14


def _args(path: str | Path = FIXTURE, names: list[str] | None = None) -> Namespace:
    return Namespace(format="template", unique_file=str(path), name=names or [])


def test_unique_pages_use_base_mods_flavour_and_drop_info() -> None:
    parser = UniquesParser(None, _args())
    rows = parser.all(_args())

    assert len(rows) == TWO
    widowhail = " ".join(rows[0].text.split())
    assert "|rarity_id = unique" in widowhail
    assert "|name = Widowhail" in widowhail
    assert "|class_id = Bow" in widowhail
    assert "|base_item = Crude Bow" in widowhail
    assert "|explicit1_text = (150-250)% increased bonuses gained from Equipped Quiver" in widowhail
    assert '|flavour_text = "A volley of arrows were loosed<br>from my bow"' in widowhail

    atziri = " ".join(rows[1].text.split())
    assert "|implicit1_text = Grants Skill: Level 16 Mirror of Refraction" in atziri
    assert "|drop_text = Dropped by Fate of the Vaal" in atziri
    assert "|explicit2_text = +(3-5) to Level of all Corrupted Spell Skill Gems" in atziri


def test_unique_name_filter() -> None:
    parser = UniquesParser(None, _args())
    rows = parser.all(_args(names=["Widowhail"]))

    assert [row.title for row in rows] == ["Widowhail"]


def test_unique_selection_keeps_snapshot_order_and_collapses_aliases(tmp_path: Path) -> None:
    source = json.loads(FIXTURE.read_bytes())
    first, second = [row["name"] for row in source["uniques"]]
    source["aliases"] = {"Old name": first}
    path = tmp_path / "snapshot.json"
    _write_text(path, json.dumps(source))
    parser = UniquesParser(None, _args(path))
    for selection in ([second, first, "Old name"], ["old name", second]):
        assert [p.title for p in parser.all(_args(path, selection))] == [first, second]


def test_missing_unique_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Unique data file"):
        expect_result(UniquesParser(None, _args(path=tmp_path / "missing.json")))


def test_cache_hit_reports_cache_time(tmp_path: Path) -> None:
    cache = tmp_path / "cached.html"
    _write_text(cache, "cached")
    os.utime(cache, (1700000000, 1700000000))
    text, fetched_at = fetch("https://example.invalid", cache, 0)
    assert text == "cached"
    assert fetched_at == "2023-11-14T22:13:20+00:00"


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
    assert data["name"] == "Test Unique"
    assert data["class_id"] == "Wand"
    assert data["base_item"] == "Test Base"
    assert data["required_intelligence"] == REQUIRED_INTELLIGENCE
    assert data["implicit_mods"] == ["Grants Skill: Test Skill"]
    assert data["explicit_mods"] == ["+(10\u201420) to maximum Mana"]
    assert data["flavour_text"] == "First line\nSecond line"
    assert data["drop_info"] == "Dropped by Test Boss"
    assert data["fetched_at"] == "2026-12-10T00:00:00+00:00"


def test_named_refresh_merges_fresh_pages_without_recrawling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "candidate.json"
    old = json.loads(FIXTURE.read_text())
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

    def fetch_page(request: _UrlRequest, _timeout: int) -> Response:
        requests.append(request.full_url)
        return Response(pages[request.full_url].encode())

    monkeypatch.setattr(snapshot.urllib.request, "urlopen", fetch_page)
    options = ["--out", str(out), "--cache", str(cache), "--delay", "0"]
    snapshot.main([*options, "--name", "Test Unique", "--name", "Test Unique"])
    first = json.loads(out.read_text())
    assert first["uniques"][:2] == old["uniques"]
    snapshot.main([*options, "--name", "Widowhail"])
    merged = json.loads(out.read_text())
    assert merged["count"] == THREE
    assert merged["fetched_at"] == old["fetched_at"]
    updated, untouched, added = merged["uniques"]
    assert updated["name"] == "Widowhail"
    assert updated["base_item"] == "Test Base"
    assert updated["flavour_text"] == old["uniques"][0]["flavour_text"]
    assert untouched == old["uniques"][1]
    assert added == first["uniques"][2]
    assert added["source_url"] == "https://poe2db.tw/us/Test_Unique"
    assert not added["flavour_text"]
    assert requests == [
        snapshot.LIST_URL,
        added["source_url"],
        snapshot.LIST_URL,
        updated["source_url"],
    ]
    assert (cache / "Unique_item.html").read_text() == "stale list"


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
    monkeypatch.setattr(snapshot, "fetch", lambda url, *_: (pages[url], "2026-12-13T00:00:00Z"))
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

    invalid = json.loads(original)
    invalid["uniques"][0]["flavour_text"] = []
    _write_text(out, json.dumps(invalid))
    with pytest.raises(SystemExit, match="version 1"):
        snapshot.main(options)
    assert json.loads(out.read_text()) == invalid
