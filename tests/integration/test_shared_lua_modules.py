"""Both games project the same source families, but their wiki modules differ."""

import pytest


@pytest.mark.parametrize("game", [1, 2])
def test_ot_export_skips_zero_and_preserves_stat_order(
    game, poe1_tables, poe2_tables, exporter_cli, tmp_path
):
    root, _ = poe1_tables if game == 1 else poe2_tables
    descriptions = root / ("Metadata" if game == 1 else "Data") / "StatDescriptions"
    descriptions.mkdir(parents=True)
    (descriptions / "stat_descriptions.csd").write_text(
        'description\n 1 first_ot\n 1\n # "[Meter|mètres] {0}"\n'
        'description\n 1 last_ot\n 1\n # "Final {0}"\n',
        encoding="utf-16",
    )
    for name in ("Character", "Monster"):
        path = root / "Metadata" / f"{name}s" / f"{name}.ot"
        path.parent.mkdir(parents=True)
        path.write_text(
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
        assert text.count(name) == 2 and "zero_ot" not in text


@pytest.mark.parametrize("game", [1, 2])
def test_monster_export_joins_only_the_scaling_tables(
    game, poe1_tables, poe2_tables, exporter_cli, tmp_path
):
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
        assert "part1_fire = 0" in resistances and "maps_chaos = 11" in resistances
        scaling = (output / "monster_life_scaling.lua").read_text(encoding="utf-8")
        assert "level = 1, magic = 20, rare = 23" in " ".join(scaling.split())
    stats = (output / f"{prefix}_base_stats.lua").read_text(encoding="utf-8")
    assert stats.index("level = 8") < stats.index("level = 3")
    maps = (output / f"{prefix}_map_multipliers.lua").read_text(encoding="utf-8")
    assert "level = 1, boss_life = 0" in " ".join(maps.split())
    assert "level = 66, life = 0, damage = -13, boss_life = 2" in " ".join(maps.split())

    table("MonsterMapDifficulty", "3i72x", (66, 0, 0), (66, 1, 2))
    broken = exporter_cli(*args, tmp_path / "broken")
    assert broken.returncode == 1 and "duplicate MapLevel 66" in broken.stderr
    assert not (tmp_path / "broken").exists()
