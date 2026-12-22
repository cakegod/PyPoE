"""Both games project the same source families, but their wiki modules differ."""

from typing import TYPE_CHECKING
lazy from pathlib import Path

import pytest

from tests.conftest import write_text

if TYPE_CHECKING:
    from ._typing import ExporterCli, PoeTables

_POE2 = 2


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize("game", [1, 2])
def test_ot_export_skips_zero_and_preserves_stat_order(
    game: int,
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
) -> None:
    root, _ = poe1_tables if game == 1 else poe2_tables
    descriptions = root / ("Metadata" if game == 1 else "Data") / "StatDescriptions"
    descriptions.mkdir(parents=True)
    write_text(
        descriptions / "stat_descriptions.csd",
        """description
 1 first_ot
 3
 # "Fallback {0}"
 4 "[Meter|mètres] {0}"
 4 "The later tied branch cannot win"
description
 1 last_ot
 1
 # "Final {0}"
""",
        encoding="utf-16",
    )
    for name in ("Character", "Monster"):
        path = root / "Metadata" / f"{name}s" / f"{name}.ot"
        path.parent.mkdir(parents=True)
        write_text(
            path,
            'version 2\nextends "nothing"\nStats\n{\nfirst_ot = 4\nzero_ot = 0\nlast_ot = -3\n}\n',
            encoding="utf-16",
        )
    output = tmp_path / "ot"
    result = exporter_cli(
        "module", "export", "ot", "--game", game, "--patch", root.name, "--output-dir", output
    )
    assert result.returncode == 0, result.stderr
    for name in ("Character", "Monster"):
        stem = name if game == 1 else f"lua_module_{name.lower()}"
        text = (output / f"{stem}_stats.lua").read_text(encoding="utf-8")
        assert text.index("mètres 4") < text.index("Final -3")
        assert text.count(name) == _POE2
        assert "zero_ot" not in text


@pytest.mark.shared_cli
@pytest.mark.parametrize("game", [1, 2])
def test_monster_export_joins_only_the_scaling_tables(
    game: int,
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
) -> None:
    root, table = poe1_tables if game == 1 else poe2_tables
    table("MonsterTypes", "")
    if game == 1:
        table("MonsterResistances", "Q12i", ("Elemental", *range(12)))
        table("MagicMonsterLifeScalingPerLevel", "ii", (1, 20))
        table("RareMonsterLifeScalingPerLevel", "ii", (1, 23))
    else:
        table("MonsterResistances", "")
    # Single tables follow the original row order, not the display level.
    table("DefaultMonsterStats", "Q64x" if game == 1 else "Q80x", ("8",), ("3",))
    table("MonsterMapDifficulty", "3i72x", (66, 0, -13))
    table("MonsterMapBossDifficulty", "3i48xi16xi20x", (66, 2, 3, 44, 55), (1, 0, 0, 0, 0))

    output = tmp_path / "monster"
    args = ("module", "export", "monster", "--game", game, "--patch", root.name, "--output-dir")
    result = exporter_cli(*args, output)
    assert result.returncode == 0, result.stderr
    prefix = "monster" if game == 1 else "lua_module_monster"
    if game == 1:
        resistances = (output / "monster_resistances.lua").read_text(encoding="utf-8")
        assert "part1_fire = 0" in resistances
        assert "maps_chaos = 11" in resistances
        scaling = (output / "monster_life_scaling.lua").read_text(encoding="utf-8")
        assert "level = 1, magic = 20, rare = 23" in " ".join(scaling.split())
    stats = (output / f"{prefix}_base_stats.lua").read_text(encoding="utf-8")
    assert stats.index("level = 8") < stats.index("level = 3")
    maps = (output / f"{prefix}_map_multipliers.lua").read_text(encoding="utf-8")
    assert "level = 1, boss_life = 0" in " ".join(maps.split())
    assert "level = 66, life = 0, damage = -13, boss_life = 2" in " ".join(maps.split())

    table("MonsterMapDifficulty", "3i72x", (66, 0, 0), (66, 1, 2))
    broken = exporter_cli(*args, tmp_path / "broken")
    assert broken.returncode == 1
    assert "duplicate MapLevel 66" in broken.stderr
    assert not (tmp_path / "broken").exists()
