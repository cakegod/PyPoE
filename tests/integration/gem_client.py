"""Small binary PoE 2 client shared by the Python and native gem CLIs."""

import struct
from collections.abc import Mapping
from typing import TYPE_CHECKING

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from pypoe.game.schemas import load_for_poe2_patch
from pypoe.game.source.builds import PatchVersion
from tests.conftest import write_bytes, write_text

from .fixtures import pin_loose_tables

if TYPE_CHECKING:
    from pathlib import Path

type Cell = int | float | str | list[int]
type Row = Mapping[str, Cell]

_ID = "Metadata/Items/Gems/SkillGemPrism"
_NULL = 0xFEFEFEFEFEFEFEFE


def _cell(kind: str, value: Cell | None, payload: bytearray) -> bytes:
    if kind == "ref|string":
        offset = len(payload)
        payload.extend(str(value or "").encode("utf-16-le") + bytes(4))
        return struct.pack("<Q", offset)
    if kind.startswith("ref|list|"):
        offset = len(payload)
        values = value if isinstance(value, list) else []
        for element in values:
            payload.extend(_cell(kind.removeprefix("ref|list|"), element, payload))
        return struct.pack("<QQ", len(values), offset)
    if kind in {"ref|out", "ref|generic"}:
        return struct.pack("<Q8x" if kind == "ref|out" else "<Q", _NULL if value is None else value)
    return struct.pack({"bool": "<?", "int": "<i", "uint": "<I", "float": "<f"}[kind], value or 0)


def gem_client(
    root: Path,
    *,
    fire_name: str = "",
    variants: tuple[int, ...] = (1, 0),
    overrides: Mapping[tuple[str, int], Row] | None = None,
) -> Path:
    """Two sibling variants, one internal skill, one uncut and one unnamed base.

    Returns:
        The pinned client directory.
    """
    data = root / "Data" / "Balance"
    data.mkdir(parents=True)
    schema = load_for_poe2_patch(PatchVersion(root.name))

    def table(name: str, *rows: Row) -> None:
        columns = schema[name + ".dat"].fields
        payload = bytearray(DAT_FILE_MAGIC_NUMBER)
        records = bytearray(struct.pack("<I", len(rows)))
        for number, original in enumerate(rows):
            row = dict(original)
            if overrides is not None:
                row.update(overrides.get((name, number), {}))
            assert not row.keys() - columns.keys()
            for column, field in columns.items():
                records.extend(_cell(field.type, row.get(column), payload))
        write_bytes(data / (name + ".datc64"), bytes(records + payload))

    pin_loose_tables(root)
    write_text(
        root / "Gem.it",
        'version 1\nextends "nothing"\nBase\n{\n tag = "gem"\n}\n',
        encoding="utf-16",
    )
    descriptions = root / "Data" / "StatDescriptions"
    descriptions.mkdir()
    write_text(
        descriptions / "prism.csd",
        """description
 1 prism_power
 1
 # "Power {0}"
description
 1 prism_quality
 1
 # gem_quality "{0}% bonus damage"
""",
        encoding="utf-16",
    )
    table("ItemClasses", {"Id": "Active Skill Gem"}, {"Id": "UncutSkillGemStackable"})
    base: dict[str, Cell] = {
        "ItemClass": 0,
        "InheritsFrom": "Gem",
        "Width": 1,
        "Height": 1,
        "DropLevel": 1,
    }
    table(
        "BaseItemTypes",
        base | {"Id": _ID, "Name": "Prism"},
        base | {"Id": _ID + "Test", "Name": "Test Prism"},
        base | {"Id": _ID + "Blank", "Name": "[DNT] Blank"},
        base | {"Id": _ID + "Uncut", "Name": "Uncut Prism", "ItemClass": 1},
    )
    table(
        "ClientStrings",
        {"Id": "SkillGemBlueText", "Text": "Grants a level {0} gem."},
        {"Id": "ItemDescriptionUncutSkillGem", "Text": "Choose a skill."},
    )
    gem: dict[str, Cell] = {
        "CraftingLevel": 1,
        "IntelligenceRequirementPercent": 100,
        "ItemExperienceType": 0,
    }
    table(
        "SkillGems",
        gem | {"BaseItemType": 0, "GemEffects": list(variants)},
        gem | {"BaseItemType": 1, "GemEffects": [2]},
    )
    table("SupportGems")
    table("GemTags", {"Id": "Spell", "Name": "Spell"})
    table("Stats", {"Id": "prism_power", "IsPublic": 1}, {"Id": "prism_quality"})
    table("ItemExperienceTypes", {"Id": "Progression"})
    table(
        "ItemExperiencePerLevel",
        {"ItemExperienceType": 0, "ItemCurrentLevel": 2, "Level": 9},
        {"ItemExperienceType": 0, "ItemCurrentLevel": 1, "Level": 0},
    )
    table("CostTypes", {"Id": "Mana", "FormatText": "{0} Mana", "Divisor": 1})
    table(
        "GrantedEffectQualityStats",
        {"GrantedEffect": 1, "Stats": [1], "StatsValuesPermille": [250]},
    )
    names = ["Fire", "Cold", "PlaytestSpell"]
    table(
        "GemEffects",
        {"Id": "PrismFire", "Name": fire_name, "GrantedEffect": 0, "GemTags": [0]},
        {"Id": "PrismCold", "GrantedEffect": 1, "Name": "Cold: Prism", "GemTags": [0]},
        {"Id": "PrismTest", "GrantedEffect": 2},
    )
    table(
        "ActiveSkills",
        *(
            {"Id": name, "DisplayedName": name, "Description": desc, "StatDescription": "prism.csd"}
            for name, desc in zip(
                names, ["A flame.", "Chill | freeze.", "For testing."], strict=True
            )
        ),
    )
    table(
        "GrantedEffects",
        *(
            {"Id": name, "ActiveSkill": i, "StatSet": i, "CastTime": 650, "CostTypes": [0]}
            for i, name in enumerate(names)
        ),
    )
    table("GrantedEffectStatSets", *({"Id": name + "Stats"} for name in names))
    table(
        "GrantedEffectStatSetsPerLevel",
        *(
            {
                "StatSet": i,
                "GemLevel": level,
                "FloatStats": [0],
                "BaseResolvedValues": [level * 3 + i],
            }
            for level in (2, 1)
            for i in range(len(names))
        ),
    )
    table(
        "GrantedEffectsPerLevel",
        *(
            {"GrantedEffect": i, "Level": level, "CostAmounts": [level + i]}
            for i in range(len(names))
            for level in (1, 2)
            if (i, level) != (0, 2)
        ),
    )
    return root
