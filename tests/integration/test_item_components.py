"""Shared item projections must still use each game's joins, units and bounds."""

from typing import TYPE_CHECKING, Protocol, cast

import pytest
from mwparserfromhell import parse
lazy from mwparserfromhell.nodes import Template

from pypoe.export.context import DataContext
from pypoe.game.formats.identity import Language
from pypoe.wiki.inventory import build_inventory
from tests.conftest import write_text

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli, PoeTables, TableWriter


class _Parsed(Protocol):
    def filter_templates(self) -> list[Template]: ...


def _templates(text: str) -> list[Template]:
    return cast("_Parsed", cast("object", parse(text))).filter_templates()


def _write_equipment(game: int, root: Path, table: TableWriter) -> str:
    bow, shield = "Metadata/Items/FixtureBow", "Metadata/Items/FixtureShield"
    null = 0xFEFEFEFEFEFEFEFE
    table(
        "ItemClasses", "QQ137x" if game == 1 else "QQ134x", ("Bow", "Bows"), ("Shield", "Shields")
    )
    table(
        "BaseItemTypes",
        "QQ8xiiQQiQ313x" if game == 1 else "QQ8xiiQQiQ8x297x",
        (bow, 0, 2, 3, "Test Bow", "Base", 28, 0),
        (shield, 1, 2, 2, "Test Shield", "Base", 8, 1),
    )
    table(
        "FlavourText",
        "QiQ" if game == 1 else "QHQ",
        ("FixtureBow", 0, "<size:24>{<smaller>{On the edge}} <<Whispers>>"),
        ("FixtureShield", 0, "Plain: {brace} > comparison"),
    )
    table("Words", "iQ")
    write_text(
        root / "Base.it",
        'version 1\nextends "nothing"\nBase\n{\n tag = "test"\n}\n',
        encoding="utf-16",
    )
    table("ShieldTypes", "Q8xi", (1, 0))
    if game == 1:
        table("ItemVisualIdentity", "QQ604x", ("Icon", "icon.dds"))
        table("ComponentAttributeRequirements", "Qiii", (shield, -1, 0, 11), (bow, 4, 73, 27))
        table("ArmourTypes", "Q8x9i8x", (1, 3, 9, -1, 8, 0, 16, -131, -2, 0))
        table("WeaponTypes", "Q8x5i4x", (0, 555, 832, 1, 6, 125))
    else:
        table("ItemInherentSkills", "Q8x17x", (1,))
        table("AttributeRequirements", "Q8xiii", (1, -1, 11, 0), (0, 4, 27, 73))
        table("ArmourTypes", "Q8x5i4x", (1, 52, 0, 24, -131, 12))
        table("WeaponTypes", "Q8xiQ8x5i", (0, 555, null, 832, 1, 6, 125, 475))

    return shield


def _assert_equipment_lua(exporter_cli: ExporterCli, game: int, patch: str) -> None:
    for name in ("Test Bow", "Test Shield"):
        lua = exporter_cli(
            "item",
            "export",
            "--game",
            str(game),
            "--patch",
            patch,
            name,
            "--format",
            "lua",
            "--quiet",
        )
        assert lua.returncode == 0, lua.stderr
        assert lua.stdout.startswith('return {\n    ["rarity_id"] = "normal",\n')
        assert f'["name"] = "{name}",' in lua.stdout
        assert '["tags"] = "test",' in lua.stdout
        if name == "Test Bow":
            assert '["flavour_text"] = "On the edge <<Whispers>>",' in lua.stdout
            assert (
                '["physical_damage_min"] = "1",\n    ["physical_damage_max"] = "6",' in lua.stdout
            )
            assert ('["reload_time"] = "0.475",' in lua.stdout) == (game != 1)
        else:
            assert lua.stdout.endswith('    ["block"] = "0",\n}\n')


@pytest.mark.parametrize("lua", [False, True], ids=["wikitext", "lua"])
@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.shared_cli
def test_export_equipment_components(
    *,
    game: int,
    lua: bool,
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
) -> None:
    root, table = poe1_tables if game == 1 else poe2_tables
    shield = _write_equipment(game, root, table)
    if lua:
        _assert_equipment_lua(exporter_cli, game, root.name)
        return

    result = exporter_cli(
        "item", "export", "--game", str(game), "--patch", root.name, "--all", "--quiet"
    )
    assert result.returncode == 0, result.stderr
    weapon, armour = [
        {str(p.name).strip(): str(p.value).strip() for p in template.params}
        for template in _templates(result.stdout)
    ]
    assert (weapon["flavour_text"], armour["flavour_text"]) == (
        "On the edge <<Whispers>>",
        "Plain: {brace} > comparison",
    )
    assert (
        weapon["required_strength"],
        weapon["required_dexterity"],
        weapon["required_intelligence"],
    ) == ("4", "73", "27")
    assert (weapon["critical_strike_chance"], weapon["attack_speed"], weapon["weapon_range"]) == (
        "5.55",
        "1.2",
        "12.5",
    )
    assert armour["block"] == "0"
    assert armour["required_intelligence"] == "11"
    assert (
        not {"required_strength", "required_dexterity", "evasion_min", "ward_max"} & armour.keys()
    )
    if game == 1:
        data = DataContext(str(root), Language("English"), root.name, game=1)
        result = build_inventory(data, {"items"}, root, "", targets={"items": {shield}})
        assert not result.failures
        [selected] = result.pages["items"]
        assert selected.identity == ("items", shield)
        assert selected.cleared == {"required_dexterity", "energy_shield_min", "ward_max"}
        assert "required_strength" not in selected.cleared
        assert (armour["armour_min"], armour["armour_max"], armour["evasion_max"]) == (
            "3",
            "9",
            "8",
        )
        assert armour["movement_speed"] == "-131"
        assert "ward_min" not in armour
        assert "Invalid client value for required_strength: -1" in selected.hold
        assert "Invalid client value for ward_min: -2" in selected.hold
        assert "Incomplete evasion range" in selected.hold
        assert "energy_shield_min" not in armour
        assert "reload_time" not in weapon
    else:
        assert armour["armour_min"] == armour["armour_max"] == "52"
        assert armour["energy_shield_min"] == armour["energy_shield_max"] == "24"
        assert armour["movement_speed"] == "-1.31"
        assert weapon["reload_time"] == "0.475"
        assert not {"ward_min", "evasion_max"} & armour.keys()
