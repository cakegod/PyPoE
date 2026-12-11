"""Capture the source rows behind one gem without flattening their mechanics."""

from collections import Counter
from collections.abc import Iterable

from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.gem_infobox import GEM_CLASSES
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.skill_stats import legacy_level_keys
from PyPoE.wiki.poe2.skills import SkillParser

# Follow only useful edges; all other source columns are still copied unchanged.
_RENDER_RELATIONS = dict(SkillParser._RELATION_COLUMNS or {})
_RELATIONS = _RENDER_RELATIONS | {
    "BaseItemTypes.dat": ("ItemClass",),
    "SupportGems.dat": ("SkillGem", "Family"),
    "GrantedEffects.dat": (
        *_RENDER_RELATIONS["GrantedEffects.dat"],
        "AllowedActiveSkillTypes",
        "ExcludedActiveSkillTypes",
        "AddedActiveSkillTypes",
        "AddedMinionActiveSkillTypes",
        "SupportWeaponRestrictions",
        "MinionType",
    ),
    "ActiveSkills.dat": (
        *_RENDER_RELATIONS["ActiveSkills.dat"],
        "ActiveSkillTypes",
        "MinionActiveSkillTypes",
    ),
    "GrantedEffectStatSetsPerLevel.dat": (
        *_RENDER_RELATIONS["GrantedEffectStatSetsPerLevel.dat"],
        "GrantedEffects",
    ),
}


def read_gem_source(context: DataContext, item_id: str) -> dict[str, object]:
    rr = context.relational_reader(relation_columns=_RELATIONS)
    raw = context.relational_reader(relation_columns={})
    return gem_source(rr, raw, find_gem(rr, item_id))


def _reference(row: DatRecord) -> dict[str, object]:
    ref: dict[str, object] = {"table": row.parent.file_name, "row": row.rowid}
    columns = row.keys()
    for key in ("Id", "Text"):
        if key in columns and isinstance(row[key], str):
            ref[key] = row[key]
    return ref


def _resolved(value: object) -> object:
    if isinstance(value, DatRecord):
        return _reference(value)
    if isinstance(value, IndexResult):
        return _reference(value.only()) if len(value) == 1 else [_reference(row) for row in value]
    if isinstance(value, list):
        return [_resolved(v) for v in value]
    return value


def _indexed(rr: RelationalReader, table: str, column: str, value: object) -> tuple[DatRecord, ...]:
    reader = rr[table + ".dat64"]
    reader.ensure_index(column)
    return tuple(reader.index[column].get(value, ()))


def find_gem(rr: RelationalReader, item_id: str) -> DatRecord:
    rows = _indexed(rr, "BaseItemTypes", "Id", item_id)
    if len(rows) != 1 or game_id(rows[0]["ItemClass"]) not in GEM_CLASSES:
        raise ValueError(f"Expected one base gem for {item_id!r}")
    return rows[0]


def gem_source(rr: RelationalReader, raw: RelationalReader, item: DatRecord) -> dict[str, object]:
    """Use resolved edges for traversal and the original rows for source values.

    This is a local audit artifact, not a serialization contract for the wiki.
    Raw foreign key values survive even if the relation reader could not resolve them.
    """
    records: dict[str, dict[int, dict[str, object]]] = {}
    diagnostics: list[dict[str, object]] = []

    def capture(row: DatRecord) -> DatRecord:
        table = row.parent.file_name
        bucket = records.setdefault(table, {})
        if row.rowid in bucket:
            return row
        fields = {key: value for key, value, _ in raw[table][row.rowid].iter()}
        links = {}
        for key, value, _ in row.iter():
            resolved = _resolved(value)
            if fields[key] != resolved:
                links[key] = resolved
                original = fields[key]
                if (original is not None and resolved is None) or (
                    isinstance(original, list)
                    and isinstance(resolved, list)
                    and any(
                        a is not None and b is None
                        for a, b in zip(original, resolved, strict=False)
                    )
                ):
                    diagnostics.append({"row": _reference(row), "unresolved": key})
        bucket[row.rowid] = {"ref": _reference(row), "fields": fields, "resolved": links}
        return row

    def compare_pairs(row: DatRecord, pairs: Iterable[tuple[str, str]]) -> None:
        columns = row.keys()
        for left, right in pairs:
            if left in columns and right in columns and len(row[left]) != len(row[right]):
                diagnostics.append(
                    {
                        "row": _reference(row),
                        "array_lengths": {left: len(row[left]), right: len(row[right])},
                    }
                )

    def axis(rows: Iterable[DatRecord], field: str, owner: DatRecord) -> set[int]:
        keys = Counter(capture(row)[field] for row in rows)
        if duplicates := sorted(level for level, count in keys.items() if count > 1):
            diagnostics.append(
                {"row": _reference(owner), "duplicate_axis_keys": {field: duplicates}}
            )
        return set(keys)

    capture(item)
    gem_rows = _indexed(rr, "SkillGems", "BaseItemType", item.rowid)
    if not gem_rows:
        raise ValueError(f"No SkillGems row for {game_id(item)}")
    variants = []
    seen_effects = set()
    for gem in gem_rows:
        capture(gem)
        if (xp := gem["ItemExperienceType"]) is not None:
            capture(xp)
            axis(
                _indexed(rr, "ItemExperiencePerLevel", "ItemExperienceType", xp),
                "ItemCurrentLevel",
                xp,
            )
        for support in _indexed(rr, "SupportGems", "SkillGem", gem.rowid):
            capture(support)
            for family in support["Family"]:
                if isinstance(family, DatRecord):
                    capture(family)
        for variant in gem["GemEffects"]:
            if variant is None:
                continue
            capture(variant)
            variants.append(_reference(variant))
            for effect in (variant["GrantedEffect"], *variant["AdditionalGrantedEffects"]):
                if effect is None or effect in seen_effects:
                    continue
                seen_effects.add(effect)
                capture(effect)
                if (active := effect["ActiveSkill"]) is not None:
                    capture(active)
                    if (weapon := active["WeaponRequirements"]) is not None:
                        capture(weapon)
                effect_rows = _indexed(rr, "GrantedEffectsPerLevel", "GrantedEffect", effect)
                effect_keys = axis(effect_rows, "Level", effect)
                for level in effect_rows:
                    if len(effect["CostTypes"]) != len(level["CostAmounts"]):
                        diagnostics.append(
                            {
                                "row": _reference(level),
                                "array_lengths": {
                                    "CostTypes": len(effect["CostTypes"]),
                                    "CostAmounts": len(level["CostAmounts"]),
                                },
                            }
                        )
                primary = effect["StatSet"]
                primary_keys: set[int] = set()
                for statset in (primary, *effect["AdditionalStatSets"]):
                    if statset is None:
                        continue
                    capture(statset)
                    compare_pairs(statset, (("ConstantStats", "ConstantStatsValues"),))
                    rows = _indexed(rr, "GrantedEffectStatSetsPerLevel", "StatSet", statset)
                    keys = axis(rows, "GemLevel", statset)
                    if statset == primary:
                        primary_keys = keys
                    for row in rows:
                        compare_pairs(
                            row,
                            (
                                ("FloatStats", "BaseResolvedValues"),
                                ("AdditionalStats", "AdditionalStatsValues"),
                            ),
                        )
                if effect_keys != primary_keys:
                    diagnostics.append(
                        {
                            "row": _reference(effect),
                            "effect_only_levels": sorted(effect_keys - primary_keys),
                            "primary_set_only_levels": sorted(primary_keys - effect_keys),
                        }
                    )
                legacy_keys = set(legacy_level_keys(primary_keys)[:20])
                if omitted := sorted(primary_keys - legacy_keys):
                    diagnostics.append({"row": _reference(effect), "outside_legacy_rows": omitted})
                for quality in _indexed(rr, "GrantedEffectQualityStats", "GrantedEffect", effect):
                    capture(quality)
                    compare_pairs(
                        quality,
                        (("Stats", "StatsValuesPermille"), ("AltStats", "AltStatValuesPermille")),
                    )

    return {
        "item": _reference(item),
        "variants": variants,
        "tables": {name: [rows[i] for i in sorted(rows)] for name, rows in records.items()},
        "diagnostics": diagnostics,
    }
