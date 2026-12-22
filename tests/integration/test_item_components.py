"""Shared item projections must still use each game's joins, units and bounds."""

from typing import TYPE_CHECKING, Protocol, cast

import pytest
from mwparserfromhell import parse
lazy from mwparserfromhell.nodes import Template

from pypoe.export.context import DataContext
from pypoe.game.formats.identity import Language
from pypoe.wiki.inventory import build_inventory
from tests.conftest import write_bytes, write_text

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli, PoeTables, TableWriter


class _Parsed(Protocol):
    def filter_templates(self) -> list[Template]: ...


def _templates(text: str) -> list[Template]:
    return cast("_Parsed", cast("object", parse(text))).filter_templates()


def write_equipment(game: int, root: Path, table: TableWriter) -> str:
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
    shield = write_equipment(game, root, table)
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


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.parametrize("output", ["wikitext", "lua"])
def test_recovery_flask(
    game: int,
    output: str,
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
) -> None:
    root, table = poe1_tables if game == 1 else poe2_tables
    key = "Metadata/Items/Flasks/Test"
    null = 0xFEFEFEFEFEFEFEFE
    table("ItemClasses", "QQ137x" if game == 1 else "QQ134x", ("ManaFlask", "Mana Flasks"))
    table(
        "BaseItemTypes",
        "QQ8xiiQQiQ313x" if game == 1 else "QQ8xiiQQiQ8x297x",
        (key, 0, 1, 2, "Test Flask", "Base", 7, null),
    )
    write_text(
        root / "Base.it",
        (
            'version 1\nextends "nothing"\nBase\n{\n tag = "flask"\n description_text = "Drink"\n}\n'
            'client\n{\n Base\n {\n  tag = "flask"\n }\n}\n'
        ),
        encoding="utf-16",
    )
    table("ClientStrings", "QQ36x", ("Drink", "Drink." if game == 1 else "Use [Wells|Wells]."))
    table("ComponentCharges", "Qiiii", (key, 45, 9, 0, 0))
    table(
        "Flasks", "Q8xQ4iQ8x36x" if game == 1 else "Q8xQ4i4xQ8x20x", (0, "Test", 0, 0, 85, 35, null)
    )
    if game == 1:
        table("ItemVisualIdentity", "QQ604x", ("Icon", "icon.dds"))
    else:
        table("ItemInherentSkills", "Q8x17x")
    result = exporter_cli(
        "item",
        "export",
        "Test Flask",
        "--game",
        str(game),
        "--patch",
        root.name,
        "--format",
        output,
        "--quiet",
    )
    assert result.returncode == 0, result.stderr
    for label, value in (
        ("tags", "flask"),
        ("help_text", "Drink." if game == 1 else "Use [[Wells]]."),
        ("flask_mana", "85"),
        ("flask_duration", "3.5"),
        ("charges_max", "45"),
        ("charges_per_use", "9"),
        ("required_level", "7"),
    ):
        field = (
            f'    ["{label}"] = "{value}",'
            if output == "lua"
            else f"|{label:<39} = {value}"
            if game == 1
            else f"|{label} = {value}"
        )
        assert field in result.stdout.splitlines()
    assert "flask_life" not in result.stdout


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize("game", [1, 2])
def test_equipment_dds(
    game: int,
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
) -> None:
    root, table = poe1_tables if game == 1 else poe2_tables
    _ = write_equipment(game, root, table)
    if game != 1:
        table("ItemVisualIdentity", "QQ1017x", ("Icon", "icon.dds"))
    write_bytes(root / "icon.dds", b"*bow.dds")
    images = tmp_path / "art"
    draft = tmp_path / "bow.txt"
    args = (
        "item",
        "export",
        "Test Bow",
        "--game",
        str(game),
        "--patch",
        root.name,
        "--images-dir",
        images,
        "-o",
        draft,
    )
    failed = exporter_cli(*args)
    assert failed.returncode == 1, failed.stderr
    assert "bow.dds" in failed.stderr, failed.stderr
    assert not draft.exists()
    assert not images.exists()
    payload = b"DDS " + bytes(124)
    write_bytes(root / "bow.dds", payload)
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    assert draft.exists()
    [icon] = images.iterdir()
    assert icon.name == "Test Bow inventory icon.dds"
    assert icon.read_bytes() == payload
