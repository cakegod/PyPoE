"""Path of Exile 2 1.0.0.1 schema overrides.

The generated :mod:`PyPoE.game.schemas.poe2` module describes 0.5.5.10.  The
1.0.0.1 tables keep almost all of that layout, but six tables need an override.
This module copies the generated specification and replaces only those tables.
"""

from . import poe2 as _base
from .fields import Field, Specification, TableSpec


def _fields(table: str) -> list[Field]:
    return list(_base.specification[table].fields.values())


def _table(
    table: str,
    fields: list[Field],
    without_virtual_fields: tuple[str, ...] = (),
) -> TableSpec:
    virtual = [
        field
        for name, field in _base.specification[table].virtual_fields.items()
        if name not in without_virtual_fields
    ]
    return TableSpec(fields, virtual)


specification = Specification(_base.specification.sequel, _base.specification)
specification.poe2_patch = (1, 0, 0, 1)

alternate_fields = [
    field
    for field in _fields("AlternateSkillTargetingBehaviours.dat")
    if field.name
    not in (
        "MaxMineTargetingDistance",
        "MaxTrapTargetingDistance",
        "MaxTotemTargetingDistance",
    )
]
specification["AlternateSkillTargetingBehaviours.dat"] = _table(
    "AlternateSkillTargetingBehaviours.dat", alternate_fields
)

granted_effect_fields: list[Field] = []
for field in _fields("GrantedEffects.dat"):
    if field.name == "AddedActiveSkillTypes":
        granted_effect_fields.append(Field(type="bool", name="Unknown7"))
    granted_effect_fields.append(field)
specification["GrantedEffects.dat"] = _table("GrantedEffects.dat", granted_effect_fields)

passive_fields = [
    field for field in _fields("PassiveSkills.dat") if field.name != "ReminderStrings"
]
passive_fields.extend(Field(type="bool", name=f"Unknown{index}") for index in range(12, 41))
specification["PassiveSkills.dat"] = _table(
    "PassiveSkills.dat", passive_fields, without_virtual_fields=("ReminderTextKeys",)
)

gess_fields = [
    field
    for field in _fields("GrantedEffectStatSetsPerLevel.dat")
    if field.name not in ("Flag0", "Unknown0")
]
specification["GrantedEffectStatSetsPerLevel.dat"] = _table(
    "GrantedEffectStatSetsPerLevel.dat", gess_fields
)

# These two tables are new in 1.0, so their fields cannot be derived from the
# 0.5.5.10 specification.
specification["ConquerorsCurrencyTypes.dat"] = TableSpec(
    (
        Field(type="ref|out", name="BaseItemType", key="BaseItemTypes.dat"),
        Field(type="ref|out", name="CostBaseItemType", key="BaseItemTypes.dat"),
        Field(type="ref|out", name="ModsKey", key="Mods.dat"),
        Field(type="ref|out", name="StatKey", key="Stats.dat"),
        Field(type="ref|string", name="Name"),
        Field(type="int", name="Tier"),
        Field(type="bool", name="Flag"),
    )
)

# The 1.0 table stores a five-word row; the second word is a 0-based Mods row.
specification["IndexableMonsterMods.dat"] = TableSpec(
    (
        Field(type="int", name="Index"),
        Field(type="int", name="ModsRow"),
        Field(type="int", name="Unknown0"),
        Field(type="int", name="Unknown1"),
        Field(type="int", name="Unknown2"),
    )
)
