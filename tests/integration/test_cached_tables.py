"""Check game tables and editor exports without downloading anything."""

import re
from pathlib import Path

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.game.source.manifest import download_needed

TABLES = ("BaseItemTypes.dat", "ItemClasses.dat", "SkillGems.dat", "Stats.dat")
COUNTS = {
    "0.5.5.10": (5496, 118, 1191, 27299),
    "1.0.0.2.8": (5921, 124, 1492, 30149),
    "3.30.0.6": (5670, 105, 860, 23651),
    "3.30.0.9": (5670, 105, 860, 23661),
}


@pytest.mark.parametrize("name", TABLES)
def test_cache_parses_real_tables(name, read_table, game_build):
    reader = read_table(name)
    assert reader.table_rows == len(reader.table_data) > 0
    if counts := COUNTS.get(game_build):
        assert reader.table_rows == counts[TABLES.index(name)]


def test_all_modifier_codes_have_names(read_table, game_specification):
    table = read_table("Mods.dat")
    for column in ("Domain", "GenerationType"):
        field = game_specification["Mods.dat"].fields[column]
        enum = getattr(game_specification.constants, field.enum)
        codes = {mod[column] for mod in table}
        assert codes <= {member.value for member in enum}


@pytest.mark.slow
def test_each_item_choice_renders_one_distinct_draft(poe_path, game_build, capsys, tmp_path):
    if game_build != DEFAULT_BUILD.value or download_needed(Path(poe_path)):
        pytest.skip("Needs the complete default PoE 2 build.")
    options = ["--quiet", "--data-dir", str(poe_path), "--config", str(tmp_path / "config.ini")]
    assert main_cli(["data", "items", *options]) == 0
    names = capsys.readouterr().out.splitlines()
    assert names
    # Pass the entire list in process, avoiding platform command length limits.
    assert main_cli(["export", "item", *options, "--", *names]) == 0
    ids = re.findall(r"(?m)^\s*\|metadata_id = (.+)$", capsys.readouterr().out)
    assert len(names) == len(ids) == len(set(ids))
