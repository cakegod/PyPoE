"""Check game tables and editor exports without downloading anything."""

import re
from pathlib import Path

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.game.source.manifest import download_needed

ROW_COUNTS = {
    "BaseItemTypes.dat": {
        "0.5.5.10": 5496,
        "1.0.0.2.8": 5921,
        "1.0.0.4.3": 5921,
        "1.0.0.5.2": 5921,
        "3.30.0.6": 5670,
        "3.30.0.9": 5670,
    },
    "ItemClasses.dat": {
        "0.5.5.10": 118,
        "1.0.0.2.8": 124,
        "1.0.0.4.3": 124,
        "1.0.0.5.2": 124,
        "3.30.0.6": 105,
        "3.30.0.9": 105,
    },
    "SkillGems.dat": {
        "0.5.5.10": 1191,
        "1.0.0.2.8": 1492,
        "1.0.0.4.3": 1492,
        "1.0.0.5.2": 1492,
        "3.30.0.6": 860,
        "3.30.0.9": 860,
    },
    "Stats.dat": {
        "0.5.5.10": 27299,
        "1.0.0.2.8": 30149,
        "1.0.0.4.3": 30149,
        "1.0.0.5.2": 30151,
        "3.30.0.6": 23651,
        "3.30.0.9": 23661,
    },
}


@pytest.mark.parametrize("name", list(ROW_COUNTS))
def test_cache_parses_real_tables(name, read_table, game_build):
    reader = read_table(name)
    assert reader.table_rows == len(reader.table_data) > 0
    if game_build in ROW_COUNTS[name]:
        assert reader.table_rows == ROW_COUNTS[name][game_build], game_build


def test_all_modifier_codes_have_names(read_table, game_specification):
    table = read_table("Mods.dat")
    for column in ("Domain", "GenerationType"):
        field = game_specification["Mods.dat"].fields[column]
        enum = getattr(game_specification.constants, field.enum)
        codes = {mod[column] for mod in table}
        assert codes <= {member.value for member in enum}, f"Mods.dat.{column}"


@pytest.mark.slow
def test_each_item_choice_renders_one_distinct_draft(poe_path, game_build, capsys, tmp_path):
    if game_build != DEFAULT_BUILD.value or download_needed(Path(poe_path)):
        pytest.skip("Needs the complete default PoE 2 build.")
    options = ["--quiet", "--data-dir", str(poe_path), "--config", str(tmp_path / "config.ini")]
    assert main_cli(["item", "find", *options]) == 0
    names = capsys.readouterr().out.splitlines()
    assert names
    # Pass the entire list in process, avoiding platform command length limits.
    assert main_cli(["item", "export", *options, "--", *names]) == 0
    ids = re.findall(r"(?m)^\s*\|metadata_id = (.+)$", capsys.readouterr().out)
    assert len(names) == len(ids) == len(set(ids))
