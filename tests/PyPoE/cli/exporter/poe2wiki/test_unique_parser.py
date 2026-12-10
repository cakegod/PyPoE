"""Fast tests for the offline unique page builder."""

import os
from argparse import Namespace
from pathlib import Path

import pytest

from PyPoE.cli.exporter.poe2wiki.all import AllCommandHandler
from PyPoE.cli.exporter.poe2wiki.parsers.unique import UniquesParser
from scripts.fetch_poe2db_uniques import fetch, parse_item, parse_list

FIXTURE = Path(__file__).parent / "fixtures" / "poe2db_uniques.json"
HTML_FIXTURES = Path(__file__).parent / "fixtures" / "poe2db"


def _args(path=FIXTURE, names=None):
    return Namespace(format="template", unique_file=str(path), name=names or [])


def test_unique_pages_use_base_mods_flavour_and_drop_info():
    parser = UniquesParser(None, _args())
    rows = parser.all(_args())

    assert len(rows) == 2
    widowhail = " ".join(rows[0]["text"]().split())
    assert "|rarity_id = unique" in widowhail
    assert "|name = Widowhail" in widowhail
    assert "|class_id = Bow" in widowhail
    assert "|base_item = Crude Bow" in widowhail
    assert "|explicit1_text = (150-250)% increased bonuses gained from Equipped Quiver" in widowhail
    assert '|flavour_text = "A volley of arrows were loosed<br>from my bow"' in widowhail

    atziri = " ".join(rows[1]["text"]().split())
    assert "|implicit1_text = Grants Skill: Level 16 Mirror of Refraction" in atziri
    assert "|drop_text = Dropped by Fate of the Vaal" in atziri
    assert "|explicit2_text = +(3-5) to Level of all Corrupted Spell Skill Gems" in atziri


def test_unique_name_filter():
    parser = UniquesParser(None, _args())
    rows = parser.all(_args(names=["Widowhail"]))

    assert [row["wiki_page"][0]["page"] for row in rows] == ["Widowhail"]


def test_missing_unique_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="Unique data file"):
        UniquesParser(None, _args(path=tmp_path / "missing.json"))


def test_summary_reports_a_missing_unique_file(capsys):
    AllCommandHandler._print_summary(
        [
            {
                "name": "uniques",
                "pages": 0,
                "created": 0,
                "updated": 0,
                "blocked": 0,
                "failures": 0,
                "time": 0.0,
                "not_run": "missing data file /tmp/missing.json",
            }
        ],
        0.0,
        0.0,
        False,
    )
    assert "Not run: uniques (missing data file /tmp/missing.json)" in capsys.readouterr().out


def test_cache_hit_reports_cache_time(tmp_path):
    cache = tmp_path / "cached.html"
    cache.write_text("cached")
    os.utime(cache, (1700000000, 1700000000))
    text, fetched_at = fetch("https://example.invalid", cache, 0)
    assert text == "cached"
    assert fetched_at == "2023-11-14T22:13:20+00:00"


def test_poe2db_html_parser_reads_page_and_list():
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
    assert data["required_intelligence"] == 14
    assert data["implicit_mods"] == ["Grants Skill: Test Skill"]
    assert data["explicit_mods"] == ["+(10\u201420) to maximum Mana"]
    assert data["flavour_text"] == "First line\nSecond line"
    assert data["drop_info"] == "Dropped by Test Boss"
    assert data["fetched_at"] == "2026-12-10T00:00:00+00:00"
