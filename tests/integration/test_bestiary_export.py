"""Bestiary recipe joins through the PoE 1 CLI using synthetic DATC64 rows."""

from typing import TYPE_CHECKING
lazy from pathlib import Path

import pytest

from pypoe.wiki.poe1.lua import LuaFormatter

if TYPE_CHECKING:
    from ._typing import ExporterCli, PoeTables


@pytest.mark.ported("replay.goose")
def test_bestiary_export_counts_each_component_per_recipe(
    poe1_tables: PoeTables, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root, table = poe1_tables
    null = 0xFEFEFEFEFEFEFEFE
    table("BestiaryRecipeCategories", "QQ", ("Divide", "Split an item"), ("Forge", "Craft an item"))
    table("BestiaryGenus", "QQQ8xQQ", ("FelineInternal", "Cats", null, "", ""))
    table(
        "BestiaryRecipeComponent",
        "Qi" + "Q8x" * 6,
        ("Cat", 18, null, null, null, null, null, 0),
        ("Wild", 40, null, null, null, null, null, null),
    )
    # Shared ingredients recur non-consecutively. Category order differs from recipe order.
    table(
        "BestiaryRecipes",
        "6Q30xiQ8x",
        ("Craft", "Add [Life|life]", [1, 0, 1, 1], "", 1, 0, null),
        ("Split", "", [0, 1, 0], "Only once", 0, 2, null),
    )

    output = tmp_path / "modules"
    result = exporter_cli(
        "module", "export", "bestiary", "--game", "1", "--patch", root.name, "--output-dir", output
    )
    assert result.returncode == 0, result.stderr

    # Check the three linked row sets, independent of Lua whitespace conventions.
    expected = {
        "bestiary_recipes.lua": [
            {
                "id": "Craft",
                "header": "Craft an item",
                "subheader": "Add {{keyword|Life|life}}",
                "game_mode": 0,
            },
            {"id": "Split", "header": "Split an item", "notes": "Only once", "game_mode": 2},
        ],
        "bestiary_components.lua": [
            {"id": "Cat", "min_level": 18, "genus": "Cats"},
            {"id": "Wild", "min_level": 40},
        ],
        "bestiary_recipe_components.lua": [
            {"recipe_id": "Craft", "component_id": "Wild", "amount": 3},
            {"recipe_id": "Craft", "component_id": "Cat", "amount": 1},
            {"recipe_id": "Split", "component_id": "Cat", "amount": 2},
            {"recipe_id": "Split", "component_id": "Wild", "amount": 1},
        ],
    }
    assert {file.name for file in output.iterdir()} == expected.keys()
    for name, rows in expected.items():
        assert (output / name).read_text(encoding="utf-8") == LuaFormatter.format_module(rows), name
