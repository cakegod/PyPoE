"""Capture the source rows behind one gem without flattening their mechanics."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from enum import Enum
from typing import TYPE_CHECKING, TypeGuard, final

from pypoe.game.constants.poe2 import GemStyles
from pypoe.game.formats.dat import DatRecord, IndexKey, IndexResult, RelationalReader
from pypoe.support.names import checked_local_name, id_words, suggestion
from pypoe.wiki.game_id import game_id
from pypoe.wiki.item_fields import gem_effects
from pypoe.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES, UNCUT_GEM_CLASSES, gem_name
from pypoe.wiki.poe2.minion_commands import command_target, is_command
from pypoe.wiki.poe2.skill_stats import legacy_level_keys
from pypoe.wiki.poe2.skills import SkillParser

if TYPE_CHECKING:
    from pypoe.export.context import DataContext

RowLike = DatRecord | Mapping[str, object]
_MAX_MATCH_SUGGESTIONS = 6

# Follow only useful edges; all other source columns are still copied unchanged.
_RENDER_RELATIONS = dict(SkillParser.relation_columns() or {})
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


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _lookup(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if _is_mapping(row):
        return row.get(key)
    return None


def _text(row: object, key: str) -> str:
    value = _lookup(row, key)
    return value if isinstance(value, str) else ""


def _record(value: object) -> DatRecord | None:
    if isinstance(value, DatRecord):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    if _is_list(value) and len(value) == 1:
        return _record(value[0])
    return None


def _record_field(row: object, key: str) -> DatRecord | None:
    return _record(_lookup(row, key))


def _records(value: object) -> list[RowLike]:
    if isinstance(value, DatRecord) or _is_mapping(value):
        return [value]
    if isinstance(value, IndexResult):
        return list(value)
    if _is_sequence(value):
        return [item for item in value if isinstance(item, DatRecord) or _is_mapping(item)]
    return []


def _record_list(row: object, key: str) -> list[RowLike]:
    return _records(_lookup(row, key))


def _int(row: object, key: str) -> int:
    value = _lookup(row, key)
    if type(value) is int:
        return value
    raise TypeError(f"Expected integer in {key!r}, got {type(value).__name__}")


def _sequence_len(value: object) -> int:
    if isinstance(value, IndexResult):
        return len(value)
    if _is_sequence(value):
        return len(value)
    return 0


def _index_value(value: object) -> IndexKey:
    if (
        isinstance(value, (DatRecord, IndexResult, bytes, str, int, float, bool, Enum))
        or value is None
    ):
        return value
    raise TypeError(f"Unsupported index key type: {type(value).__name__}")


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
    if _is_list(value):
        return [_resolved(v) for v in value]
    return value


def _indexed(rr: RelationalReader, table: str, column: str, value: object) -> tuple[DatRecord, ...]:
    reader = rr[table + ".dat64"]
    reader.ensure_index(column)
    return tuple(reader.index[column].get(_index_value(value), ()))


def gem_variants(
    rr: RelationalReader, base: DatRecord, *, include_unrendered: bool = False
) -> tuple[RowLike, ...]:
    found = _indexed(rr, "SkillGems", "BaseItemType", base.rowid)
    style = None if include_unrendered else GemStyles.DEFAULT
    return tuple(effect for _, effect in gem_effects(found, style, strict=False))


def _gem_choices(
    rr: RelationalReader, *, item_id: str | None = None, include_unrendered: bool = False
) -> Iterable[tuple[DatRecord, tuple[RowLike, ...]]]:
    rr["SkillGems.dat64"].ensure_index("BaseItemType")
    for base in rr["BaseItemTypes.dat64"]:
        cls = game_id(_lookup(base, "ItemClass"))
        if cls not in GEM_ITEM_CLASSES or (
            item_id is not None and game_id(base).casefold() != item_id.casefold()
        ):
            continue
        name = _text(base, "Name")
        if not name or "[DNT" in name or "[UNUSED" in name:
            continue
        variants = gem_variants(rr, base, include_unrendered=include_unrendered)
        if variants or cls in UNCUT_GEM_CLASSES or include_unrendered:
            yield base, variants


def _qualified(name: str, base: DatRecord) -> str:
    """
    Distinguish identical game names using the readable part of the client ID.

    Returns:
        The computed value.
    """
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
    groups: defaultdict[str, list[tuple[str, DatRecord]]] = defaultdict(list)
    for base, variants in _gem_choices(rr):
        # gem_name trims trailing whitespace, including malformed line breaks.
        names = {gem_name(checked_local_name(_text(base, "Name")))}
        names.update(
            gem_name(checked_local_name(_text(variant, "Name")))
            for variant in variants
            if _text(variant, "Name")
        )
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
    matches: list[tuple[DatRecord, bool]] = []
    names: set[str] = set()
    for base, variants in _gem_choices(
        rr, item_id=query if by_id else None, include_unrendered=include_unrendered
    ):
        filtered = variants
        if effect:
            filtered = tuple(v for v in variants if game_id(_lookup(v, "GrantedEffect")) == effect)
            if not filtered:
                continue
        display = gem_name(_text(base, "Name"))
        aliases = [gem_name(_text(v, "Name")) for v in filtered if _text(v, "Name")]
        names.add(display)
        names.update(aliases)
        primary = (
            by_id
            or folded == _text(base, "Name").casefold()
            or gem_name_matches(folded, display, base)
        )
        if primary or any(gem_name_matches(folded, alias, base) for alias in aliases):
            matches.append((base, primary))
    if not matches:
        if effect:
            msg = (
                f"No matching PoE 2 gem: {query!r} with granted effect {effect!r}.\n"
                "Check the granted effects with pypoe gem inspect NAME or pypoe gem inspect --id ID."
            )
            raise ValueError(msg)
        hint = suggestion(query, names) if not by_id else ""
        raise ValueError(
            f"No matching PoE 2 gem: {query!r}.{hint}\nFind names with pypoe gem find TEXT."
        )
    if len(matches) > _MAX_MATCH_SUGGESTIONS:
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


@final
class _GemSourceExtractor:
    """Capture resolved edges while retaining the original row values."""

    def __init__(self, rr: RelationalReader, item: DatRecord) -> None:
        self.rr = rr
        self.item = item
        self.records: dict[str, dict[int, dict[str, object]]] = {}
        self.diagnostics: list[dict[str, object]] = []
        self.variants: list[dict[str, object]] = []
        self.commands: list[dict[str, object]] = []
        self.seen_effects: set[DatRecord] = set()

    def run(self) -> dict[str, object]:
        self.capture(self.item)
        gem_rows = _indexed(self.rr, "SkillGems", "BaseItemType", self.item.rowid)
        if not gem_rows and game_id(self.item.get("ItemClass")) not in UNCUT_GEM_CLASSES:
            raise ValueError(f"No SkillGems row for {game_id(self.item)}")
        for gem in gem_rows:
            self._capture_gem(gem)
        return {
            "item": _reference(self.item),
            "variants": self.variants,
            "commands": self.commands,
            "tables": {
                name: [rows[i] for i in sorted(rows)] for name, rows in self.records.items()
            },
            "diagnostics": self.diagnostics,
        }

    def capture(self, row: DatRecord) -> None:
        table = row.parent.file_name
        bucket = self.records.setdefault(table, {})
        if row.rowid in bucket:
            return
        reader = self.rr[table]
        fields: dict[str, object] = {}
        links: dict[str, object] = {}
        for key, value, _ in row.iter():
            original = row.raw(key) if reader.specification.fields[key].key else value
            fields[key] = original
            resolved = _resolved(value)
            if original != resolved:
                links[key] = resolved
                original_items: list[object] = []
                if isinstance(original, IndexResult) or _is_sequence(original):
                    original_items = list(original)
                resolved_items = resolved if _is_list(resolved) else []
                if (original is not None and resolved is None) or any(
                    left is not None and right is None
                    for left, right in zip(original_items, resolved_items, strict=False)
                ):
                    self.diagnostics.append({"row": _reference(row), "unresolved": key})
        bucket[row.rowid] = {"ref": _reference(row), "fields": fields, "resolved": links}

    def compare_pairs(self, row: DatRecord, pairs: Iterable[tuple[str, str]]) -> None:
        columns = row.keys()
        for left, right in pairs:
            if left in columns and right in columns:
                left_len = _sequence_len(row[left])
                right_len = _sequence_len(row[right])
                if left_len != right_len:
                    self.diagnostics.append(
                        {
                            "row": _reference(row),
                            "array_lengths": {left: left_len, right: right_len},
                        }
                    )

    def axis(self, rows: Iterable[DatRecord], field: str, owner: DatRecord) -> set[int]:
        for row in rows:
            self.capture(row)
        keys = Counter(_int(row, field) for row in rows)
        if duplicates := sorted(level for level, count in keys.items() if count > 1):
            self.diagnostics.append(
                {"row": _reference(owner), "duplicate_axis_keys": {field: duplicates}}
            )
        return set(keys)

    def _capture_supports(self, gem: DatRecord) -> None:
        for support in _indexed(self.rr, "SupportGems", "SkillGem", gem.rowid):
            self.capture(support)
            for family in _record_list(support, "Family"):
                family_row = _record(family)
                if family_row is not None:
                    self.capture(family_row)

    def _variant_effects(self, variant: DatRecord) -> list[RowLike]:
        effects: list[RowLike] = [
            *_record_list(variant, "GrantedEffect"),
            *_record_list(variant, "AdditionalGrantedEffects"),
        ]
        for raw_command in list(effects):
            command = _record(raw_command)
            if command is None or not is_command(command):
                continue
            action_row = _record(command_target(self.rr, command))
            if action_row is None:
                self.diagnostics.append({"unresolved_command": _reference(command)})
                continue
            self.commands.append({"command": _reference(command), "action": _reference(action_row)})
            effects.append(action_row)
        return effects

    def _capture_variants(self, gem: DatRecord) -> None:
        for raw_variant in _record_list(gem, "GemEffects"):
            variant = _record(raw_variant)
            if variant is None:
                continue
            self.capture(variant)
            self.variants.append(_reference(variant))
            for raw_effect in self._variant_effects(variant):
                effect = _record(raw_effect)
                if effect is None or effect in self.seen_effects:
                    continue
                self.seen_effects.add(effect)
                self._capture_effect(effect)

    def _capture_gem(self, gem: DatRecord) -> None:
        self.capture(gem)
        xp = _record_field(gem, "ItemExperienceType")
        if xp is not None:
            self.capture(xp)
            levels = self.axis(
                _indexed(self.rr, "ItemExperiencePerLevel", "ItemExperienceType", xp),
                "ItemCurrentLevel",
                xp,
            )
            if not levels:
                return
        self._capture_supports(gem)
        self._capture_variants(gem)

    def _capture_active(self, effect: DatRecord) -> None:
        active = _record_field(effect, "ActiveSkill")
        if active is not None:
            self.capture(active)
            weapon = _record_field(active, "WeaponRequirements")
            if weapon is not None:
                self.capture(weapon)

    def _check_cost_shapes(self, effect: DatRecord, rows: Iterable[DatRecord]) -> None:
        cost_types = _sequence_len(_lookup(effect, "CostTypes"))
        for level in rows:
            cost_amounts = _sequence_len(_lookup(level, "CostAmounts"))
            if cost_types != cost_amounts:
                self.diagnostics.append(
                    {
                        "row": _reference(level),
                        "array_lengths": {
                            "CostTypes": cost_types,
                            "CostAmounts": cost_amounts,
                        },
                    }
                )

    def _capture_stat_sets(self, effect: DatRecord) -> set[int]:
        primary = _record_field(effect, "StatSet")
        primary_keys: set[int] = set()
        stat_sets: list[RowLike | None] = [
            primary,
            *[_record(item) for item in _record_list(effect, "AdditionalStatSets")],
        ]
        for raw_statset in stat_sets:
            if raw_statset is None:
                continue
            statset = raw_statset
            if isinstance(statset, DatRecord):
                self.capture(statset)
                self.compare_pairs(statset, (("ConstantStats", "ConstantStatsValues"),))
            rows = _indexed(self.rr, "GrantedEffectStatSetsPerLevel", "StatSet", statset)
            keys = self.axis(rows, "GemLevel", effect)
            if primary is not None and statset == primary:
                primary_keys = keys
            for row in rows:
                self.compare_pairs(
                    row,
                    (
                        ("FloatStats", "BaseResolvedValues"),
                        ("AdditionalStats", "AdditionalStatsValues"),
                    ),
                )
        return primary_keys

    def _check_effect_axes(
        self, effect: DatRecord, effect_keys: set[int], primary_keys: set[int]
    ) -> None:
        if effect_keys != primary_keys:
            self.diagnostics.append(
                {
                    "row": _reference(effect),
                    "effect_only_levels": sorted(effect_keys - primary_keys),
                    "primary_set_only_levels": sorted(primary_keys - effect_keys),
                }
            )
        legacy_keys = set(legacy_level_keys(primary_keys)[:20])
        if omitted := sorted(primary_keys - legacy_keys):
            self.diagnostics.append({"row": _reference(effect), "outside_legacy_rows": omitted})

    def _capture_quality(self, effect: DatRecord) -> None:
        for quality in _indexed(self.rr, "GrantedEffectQualityStats", "GrantedEffect", effect):
            self.capture(quality)
            self.compare_pairs(
                quality,
                (
                    ("Stats", "StatsValuesPermille"),
                    ("AltStats", "AltStatValuesPermille"),
                ),
            )

    def _capture_effect(self, effect: DatRecord) -> None:
        self.capture(effect)
        self._capture_active(effect)
        effect_rows = _indexed(self.rr, "GrantedEffectsPerLevel", "GrantedEffect", effect)
        effect_keys = self.axis(effect_rows, "Level", effect)
        self._check_cost_shapes(effect, effect_rows)
        primary_keys = self._capture_stat_sets(effect)
        self._check_effect_axes(effect, effect_keys, primary_keys)
        self._capture_quality(effect)


def gem_source(rr: RelationalReader, item: DatRecord) -> dict[str, object]:
    """Use resolved edges for traversal and the original rows for source values.

    This is a local audit artifact, not a serialization contract for the wiki.
    Raw foreign key values survive even if the relation reader could not resolve them.

    Returns:
        Source rows, resolved links, commands, variants and diagnostics.
    """
    return _GemSourceExtractor(rr, item).run()
