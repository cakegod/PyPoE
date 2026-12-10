"""Fast tests for the offline unique page builder."""

from argparse import Namespace
from pathlib import Path

import pytest

from PyPoE.cli.exporter.poe2wiki.parsers.unique import UniquesParser

FIXTURE = Path(__file__).parent / "fixtures" / "poe2db_uniques.json"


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
