"""Capture the source rows behind one gem without flattening their mechanics."""

from collections import Counter, defaultdict
from collections.abc import Iterable

from PyPoE.game.constants.poe2 import GEM_STYLES
from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.support.names import checked_local_name, id_words, suggestion
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES, UNCUT_GEM_CLASSES, gem_name
from PyPoE.wiki.poe2.minion_commands import command_target, is_command
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.skill_stats import legacy_level_keys
from PyPoE.wiki.poe2.skills import SkillParser

# Follow only useful edges; all other source columns are still copied unchanged.
_RENDER_RELATIONS = dict(SkillParser._RELATION_COLUMNS or {})
_RELATIONS = _RENDER_RELATIONS | {
    "BaseItemTypes.dat": ("ItemClass",),
    "MonsterVarieties.dat": ("GrantedEffects",),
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
    # Inspection covers source rows, even when a style has no standalone draft.
    item, _ = select_gem(rr, item_id, None, include_unrendered=True)
    return gem_source(rr, item)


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


def renders_gem_style(gem: DatRecord, variant: DatRecord) -> bool:
    """Vaal gems have a draft only for their default item colour."""
    return not gem["IsVaalVariant"] or variant["ItemColor"] == GEM_STYLES.DEFAULT


def gem_variants(
    rr: RelationalReader, base: DatRecord, *, include_unrendered: bool = False
) -> tuple[DatRecord, ...]:
    found = rr["SkillGems.dat64"].index["BaseItemType"].get(base.rowid, ())
    return tuple(
        v
        for entry in found
        for v in entry["GemEffects"]
        if v is not None
        and v["GrantedEffect"] is not None
        and "[DNT" not in v["Name"]
        and (include_unrendered or renders_gem_style(entry, v))
    )


def _gem_choices(
    rr: RelationalReader, *, item_id: str | None = None, include_unrendered: bool = False
) -> Iterable[tuple[DatRecord, tuple[DatRecord, ...]]]:
    rr["SkillGems.dat64"].ensure_index("BaseItemType")
    for base in rr["BaseItemTypes.dat64"]:
        cls = game_id(base["ItemClass"])
        if cls not in GEM_ITEM_CLASSES or (item_id is not None and game_id(base) != item_id):
            continue
        name = base["Name"]
        if not name or "[DNT" in name or "[UNUSED" in name:
            continue
        variants = gem_variants(rr, base, include_unrendered=include_unrendered)
        if variants or cls in UNCUT_GEM_CLASSES or include_unrendered:
            yield base, variants


def _qualified(name: str, base: DatRecord) -> str:
    """Distinguish identical game names using the readable part of the client ID."""
    words = id_words(game_id(base))
    if words.casefold().endswith(" " + name.casefold()):
        words = words[: -len(name) - 1]
    return f"{name} ({words.removeprefix('Skill Gem ')})"


def gem_name_matches(query: str, name: str, base: DatRecord) -> bool:
    folded = name.casefold()
    return query == folded or (
        query.startswith(folded + " (") and query == _qualified(name, base).casefold()
    )


def gem_names(rr: RelationalReader) -> set[str]:
    groups = defaultdict(list)
    for base, variants in _gem_choices(rr):
        # gem_name trims trailing whitespace, including malformed line breaks.
        names = {gem_name(checked_local_name(base["Name"]))}
        names.update(gem_name(checked_local_name(v["Name"])) for v in variants if v["Name"])
        for name in names:
            groups[name.casefold()].append((name, base))
    return {
        name if len(group) == 1 else _qualified(name, base)
        for group in groups.values()
        for name, base in group
    }


def select_gem(
    rr: RelationalReader, query: str, effect: str | None, *, include_unrendered: bool = False
) -> tuple[DatRecord, bool]:
    folded = query.casefold()
    by_id = folded.startswith("metadata/")
    matches = []
    names = set()
    for base, variants in _gem_choices(
        rr, item_id=query if by_id else None, include_unrendered=include_unrendered
    ):
        if effect:
            variants = tuple(v for v in variants if game_id(v["GrantedEffect"]) == effect)
            if not variants:
                continue
        display = gem_name(base["Name"])
        aliases = [gem_name(v["Name"]) for v in variants if v["Name"]]
        names.add(display)
        names.update(aliases)
        primary = (
            by_id or folded == base["Name"].casefold() or gem_name_matches(folded, display, base)
        )
        if primary or any(gem_name_matches(folded, alias, base) for alias in aliases):
            matches.append((base, primary))
    if not matches:
        if effect:
            raise ValueError(
                f"No matching PoE 2 gem: {query!r} with granted effect {effect!r}.\n"
                "Check the granted effects with pypoe gem inspect NAME or pypoe gem inspect --id ID."
            )
        hint = suggestion(query, names) if not by_id else ""
        raise ValueError(
            f"No matching PoE 2 gem: {query!r}.{hint}\nFind names with pypoe gem find TEXT."
        )
    if len(matches) > 6:
        raise ValueError(
            f"{len(matches)} gems match {query!r}. Choose a full name from pypoe gem find."
        )
    if len(matches) > 1:
        choices = ", ".join(_qualified(query, base) for base, _ in matches)
        ids = ", ".join(game_id(base) for base, _ in matches)
        raise ValueError(
            f"Ambiguous gem name {query!r}. Choose {choices} or use --id with an exact metadata ID: {ids}"
        )
    return matches[0]


def gem_source(rr: RelationalReader, item: DatRecord) -> dict[str, object]:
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
        reader = rr[table]
        fields = {}
        links = {}
        for key, value, index in row.iter():
            fields[key] = (
                reader.raw_cell(row.rowid, index) if reader.specification.fields[key].key else value
            )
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
    if not gem_rows and game_id(item["ItemClass"]) not in UNCUT_GEM_CLASSES:
        raise ValueError(f"No SkillGems row for {game_id(item)}")
    variants = []
    seen_effects = set()
    commands = []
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
            effects = [variant["GrantedEffect"], *variant["AdditionalGrantedEffects"]]
            for command in tuple(effects):
                if command is not None and is_command(command):
                    action = command_target(rr, command)
                    if action is None:
                        diagnostics.append({"unresolved_command": _reference(command)})
                    else:
                        commands.append(
                            {"command": _reference(command), "action": _reference(action)}
                        )
                        effects.append(action)
            for effect in effects:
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
        "commands": commands,
        "tables": {name: [rows[i] for i in sorted(rows)] for name, rows in records.items()},
        "diagnostics": diagnostics,
    }
