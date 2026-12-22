"""Check game tables and editor exports without downloading anything."""

import re
from pathlib import Path

import pytest

from pypoe.cli.frontend import main_cli
from pypoe.game.constants import poe1, poe2
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.game.source.manifest import download_needed
lazy from pypoe.game.schemas.fields import Specification

lazy from ._typing import ReadTable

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


_POE2_SEQUEL = 2


@pytest.mark.parametrize("name", list(ROW_COUNTS))
@pytest.mark.ported("client.goose")
def test_cache_parses_real_tables(name: str, read_table: ReadTable, game_build: str | None) -> None:
    reader = read_table(name)
    assert reader.table_rows == len(reader.table_data) > 0
    if game_build is not None and game_build in ROW_COUNTS[name]:
        assert reader.table_rows == ROW_COUNTS[name][game_build], game_build


@pytest.mark.ported("client.goose")
def test_all_modifier_codes_have_names(
    read_table: ReadTable, game_specification: Specification
) -> None:
    table = read_table("Mods.dat")
    for column in ("Domain", "GenerationType"):
        constants = poe2 if game_specification.sequel == _POE2_SEQUEL else poe1
        enum = constants.ModDomain if column == "Domain" else constants.ModGenerationType
        codes: set[int] = set()
        for mod in table:
            value = mod[column]
            assert isinstance(value, int)
            codes.add(value)
        assert codes <= {member.value for member in enum}, f"Mods.dat.{column}"


@pytest.mark.slow
@pytest.mark.shared_native
@pytest.mark.usefixtures("isolated_cli")
def test_each_item_choice_renders_one_distinct_draft(
    poe_path: str,
    game_build: str | None,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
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
