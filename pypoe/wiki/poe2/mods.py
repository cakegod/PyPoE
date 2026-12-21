"""PoE 2 modifier infoboxes."""

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from functools import cached_property
from typing import ClassVar, TypeGuard, override

from pypoe.game.constants.poe2 import ModDomain
from pypoe.game.formats.dat import DatRecord, IndexMap, IndexResult
from pypoe.wiki.columns import (
    Column,
    ColumnMap,
    copied,
    joined_ids,
    name_of,
)
from pypoe.wiki.game_id import game_id
from pypoe.wiki.mods import ModBuilder
from pypoe.wiki.parser_base import mod_slots
from pypoe.wiki.poe2 import parser
lazy from pypoe.export.options import BuilderOptions
lazy from pypoe.export.render import ExporterResult
lazy from pypoe.wiki.model import Record
lazy from pypoe.wiki.selection import Row

_MAX_MOD_LEVEL = 100

_RUNE_ICON = re.compile(r"<<ExpedRune\w+>>\s*")


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _single(row: Row) -> DatRecord | None:
    if isinstance(row, DatRecord):
        return row
    return row.only() if len(row) == 1 else None


def _get(row: Row, key: str) -> object:
    record = _single(row)
    return record.get(key) if record is not None else None


def _record(row: Row, key: str) -> DatRecord | Mapping[str, object] | None:
    value = _get(row, key)
    single = _record_value(value)
    if single is not None:
        return single
    if _is_list(value) and len(value) == 1:
        return _record_value(value[0])
    return None


def _record_value(value: object) -> DatRecord | Mapping[str, object] | None:
    if isinstance(value, DatRecord) or _is_mapping(value):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    return None


def _record_get(row: DatRecord | Mapping[str, object], key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    return row.get(key)


def _list_value(value: object) -> list[object]:
    if isinstance(value, IndexResult):
        return list(value)
    if _is_list(value):
        return value
    return []


def _records(row: Row, key: str) -> list[object]:
    value = _get(row, key)
    if isinstance(value, (DatRecord, IndexResult)) or _is_mapping(value):
        return [value]
    if _is_list(value):
        result: list[object] = []
        result.extend(value)
        return result
    return []


def _text(row: Row, key: str) -> str:
    value = _get(row, key)
    return value if isinstance(value, str) else ""


def _int(row: Row, key: str, default: int = 0) -> int:
    value = _get(row, key)
    return value if type(value) is int else default


def _enum_name(value: object) -> str | None:
    return value.name if isinstance(value, Enum) else None


def _mod_level(level: object) -> bool:
    return level != _MAX_MOD_LEVEL


def _mod_name(name: str) -> str:
    """
    A coloured tooltip has a one-line title above its effect descriptions.

    Returns:
        The computed value.
    """
    if name.startswith("<"):
        title = _RUNE_ICON.sub("", name.splitlines()[0])
        if bool(match := re.fullmatch(r"<rgb\(\d+,\d+,\d+\)>\{([^{}]+)\}", title)):
            return parser.strip_keywords(match[1])
    return name


def _stat_is_public(link_row: object) -> bool:
    value = (
        link_row.get("IsPublic")
        if isinstance(link_row, DatRecord) or _is_mapping(link_row)
        else None
    )
    return value is not False


def _record_range(state: _EffectState, stat: str, low: int, high: int, *, buff: bool) -> None:
    if buff or stat in state.conflicts:
        return
    if state.ranges.setdefault(stat, (low, high)) != (low, high):
        del state.ranges[stat]
        state.conflicts.add(stat)


def _stat_link(mod: Row, key: str, stat: object) -> object:
    # The lenient reader returns None for both empty and out-of-range links,
    # and leaves the original index in place when the target table is missing.
    if stat is None:
        stat = mod.raw(key)
    if type(stat) is int:
        raise ValueError(f"{game_id(mod)}: {key} refers to unavailable Stats row {stat}.")
    return stat


def _int_pair(value: tuple[object, object]) -> tuple[int, int]:
    low, high = value
    if type(low) is not int or type(high) is not int:
        raise TypeError(
            f"Expected an integer modifier range, got {type(low).__name__}, {type(high).__name__}"
        )
    return low, high


class ModParser(ModBuilder, parser.BaseParser):
    _COPY_KEYS: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("Families", "mod_groups", joined_ids, when=bool),
        *copied("Domain", "GenerationType"),
        Column("Level", "required_level"),
        Column("MaxLevel", "max_level", when=_mod_level),
        Column("Name", "name", _mod_name, when=bool),
        Column("ModType", "mod_type", name_of, when=bool),
        Column("ImplicitTags", "tags", joined_ids, when=bool),
    )

    @cached_property
    def inactive_ranges(self) -> dict[str, dict[str, tuple[int, int]]]:
        """Nonzero storage beyond the last stat declared by the modifier type."""
        return {}

    @cached_property
    def placeholder_names(self) -> list[str]:
        return []

    @cached_property
    def _granted_skills(self) -> IndexMap:
        return self._mod_skill_index("ModGrantedSkills.dat64")

    def _skills(self, mod: Row) -> Iterator[str]:
        for row in _records(mod, self.schema.granted_effects):
            if isinstance(row, (DatRecord, IndexResult)):
                yield game_id(_get(row, "GrantedEffect"))
            elif _is_mapping(row):
                yield game_id(row.get("GrantedEffect"))
        for index, key in ((self._character_skills, "SkillGem"), (self._granted_skills, "Skill")):
            rows = index.get(mod, ())
            for row in list(rows) if isinstance(rows, IndexResult) else ():
                gem = _record_value(_record_get(row, key))
                if gem is None:
                    raise ValueError(f"{game_id(mod)}: expected one effect for {key}")
                effects = _list_value(_record_get(gem, "GemEffects"))
                if len(effects) != 1:
                    raise ValueError(f"{game_id(mod)}: expected one effect for {key}")
                first = _record_value(effects[0])
                if first is None:
                    raise ValueError(f"{game_id(mod)}: expected one effect for {key}")
                yield game_id(_record_get(first, "GrantedEffect"))

    def _map_descriptions(self, mod: Row, stats: Sequence[str]) -> str | None:
        domain = _enum_name(_get(mod, "Domain"))
        if domain == "DESECRATED" and any(
            game_id(t) == "map" for t in _records(mod, "SpawnWeight_Tags")
        ):
            return "map_stat_descriptions.csd"
        if bool(domain == "AREA" and self.specification.poe2_patch):
            # Endgame includes regular maps but overrides some of their wording.
            basic = self.tc["map_stat_descriptions.csd"]
            endgame = "endgame_map_stat_descriptions.csd"
            if any(
                not basic.describes(stat) and self.tc[endgame].describes(stat) for stat in stats
            ):
                return endgame
        return None

    def _mod_lines(
        self,
        mod: Row,
        ranges: Mapping[str, tuple[int, int]],
        private: frozenset[str],
        *,
        complete: bool,
    ) -> list[str]:
        stats, values = list(ranges), list(ranges.values())
        if _enum_name(_get(mod, "Domain")) != "HEIST_AREA":
            return self._get_stats(
                stats,
                values,
                mod,
                self._map_descriptions(mod, stats),
                retained_private=private,
                standalone=complete,
            )

        # Map modifiers also carry contract-specific effects. Neither CSD
        # includes the other. Only route exact, otherwise missing tags.
        base = self.tc["map_stat_descriptions.csd"]
        extra = "heist_equipment_stat_descriptions.csd"
        normal: list[tuple[str, tuple[int, int]]] = []
        contract: list[tuple[str, tuple[int, int]]] = []
        for key, value in zip(stats, values, strict=True):
            if (
                key in {"heist_contract_alert_level_+%_final", "heist_contract_lockdown_timer_+%"}
                and not base.describes(key)
                and not base.suppresses(key)
                and self.tc[extra].describes(key)
            ):
                contract.append((key, value))
            else:
                normal.append((key, value))
        lines: list[str] = []
        for pairs, path in ((normal, "map_stat_descriptions.csd"), (contract, extra)):
            if bool(pairs):
                keys, amounts = zip(*pairs, strict=True)
                lines.extend(
                    self._get_stats(
                        keys, amounts, mod, path, retained_private=private, standalone=complete
                    )
                )
        return lines

    def by_item(self, parsed_args: BuilderOptions) -> ExporterResult:
        from pypoe.wiki.poe2.items import item_implicit_mods

        rows = item_implicit_mods(self.rr)
        if bool(parsed_args.id):
            selected = set(parsed_args.id)
            rows = [mod for mod in rows if game_id(mod) in selected]
        return self._export(parsed_args, rows)

    def _export(self, parsed_args: BuilderOptions, rows: Sequence[Row]) -> ExporterResult:
        return super().export(parsed_args, rows)

    @override
    def _grants(self, mod: Row, fields: dict[str, object], skills: Collection[str]) -> list[object]:
        return super()._grants(mod, fields, skills)

    @override
    def _effects(self, mod: Row, record: Record) -> None:
        infobox = record.fields
        domain = _get(mod, "Domain")
        # In 1.0, several old domain numbers changed meaning. Keep the
        # raw client number, and label it only on pages using the new IDs.
        if isinstance(domain, ModDomain) and domain >= ModDomain.REFORGED:
            infobox["domain_name"] = domain.name.replace("_", " ").title()

        buff_stats = self._grants(mod, infobox, dict.fromkeys(self._skills(mod)))
        state = _EffectState(self, mod, record, infobox)
        for slot in mod_slots(mod):
            state.record_slot(slot, buff_stats)
        complete = state.complete()
        state.inactive_issues(complete=complete)
        state.conflict_issues(complete=complete)
        lines = self._mod_lines(
            mod, state.ranges, frozenset(state.ranges.keys() - state.public), complete=complete
        )
        text = _RUNE_ICON.sub("", "<br>".join(lines))
        unused = state.name_issues(complete=complete, text=text)
        state.description_issues(complete=complete, text=text)
        infobox["stat_text"] = parser.process_keywords(text)
        if unused:
            record.local_only = "Client marks this modifier [DNT-UNUSED]"


@dataclass(slots=True)
class _EffectState:
    builder: ModParser
    mod: Row
    record: Record
    infobox: dict[str, object]
    inactive: dict[int, tuple[int, int]] = field(default_factory=dict)
    ranges: dict[str, tuple[int, int]] = field(default_factory=dict)
    conflicts: set[str] = field(default_factory=set)
    public: set[str] = field(default_factory=set)
    linked: list[str] = field(default_factory=list)
    last_link: int = 0

    def record_slot(
        self, slot: tuple[int, str, object, tuple[object, object]], buff_stats: Collection[object]
    ) -> None:
        index, key, raw_link, raw_range = slot
        link = _stat_link(self.mod, key, raw_link)
        low, high = _int_pair(raw_range)
        if link is None:
            if bool(bool(low) or high):
                self.inactive[index] = (low, high)
            return
        stat = game_id(link)
        link_row = _record_value(link)
        if link_row is None or isinstance(link_row, str):
            raise TypeError(f"{game_id(self.mod)}: {key} refers to an invalid Stats row")
        if _stat_is_public(link_row):
            self.public.add(stat)
        # Module:Util stops at the first missing ordinal.
        self.last_link = index
        self.linked.append(stat)
        slot_number = len(self.linked)
        self.infobox[f"stat{slot_number}_id"] = stat
        self.infobox[f"stat{slot_number}_min"] = low
        self.infobox[f"stat{slot_number}_max"] = high
        _record_range(self, stat, low, high, buff=link in buff_stats)

    def complete(self) -> bool:
        # ModType independently enumerates the stat IDs in order, even for a
        # marker with no stats. Only that agreement establishes completeness.
        kind = _record(self.mod, "ModType")
        if kind is None or "Stat" not in kind.keys():  # ruff: ignore[in-dict-keys] - DatRecord iterates values, not columns.
            return False
        raw_declared = _record_get(kind, "Stat")
        declared_stats = [game_id(stat) for stat in raw_declared] if _is_list(raw_declared) else []
        if declared_stats != self.linked:
            self.record.issues.append("Linked stats disagree with ModType")
            return False
        return True

    def inactive_issues(self, *, complete: bool) -> None:
        if not bool(self.inactive):
            return
        if complete and min(self.inactive) > self.last_link:
            self.builder.inactive_ranges[game_id(self.mod)] = {
                f"Stat{i}": value for i, value in self.inactive.items()
            }
            return
        for i, value in self.inactive.items():
            self.record.issues.append(f"Stat{i} has a nonzero range but no stat ID {value}")

    def conflict_issues(self, *, complete: bool) -> None:
        for stat in sorted(self.conflicts):
            # The client reuses this private marker for unrelated amounts.
            # All slots survive but it has no shared value to translate.
            if not complete or stat != "dummy_stat_display_nothing" or stat in self.public:
                self.record.issues.append(f"Conflicting ranges for {stat}; translation omitted")

    def name_issues(self, *, complete: bool, text: str) -> bool:
        name = _text(self.mod, "Name")
        if complete and name == "TBD":
            # A name is optional. Leave any existing editor name alone.
            if "name" in self.infobox:
                del self.infobox["name"]
            self.builder.placeholder_names.append(game_id(self.mod))
        unused = "[DNT-UNUSED]" in name or "[DNT-UNUSED]" in text
        if (not complete and name == "TBD") or (
            not unused and any(mark in name or mark in text for mark in ("[DNT", "[UNUSED"))
        ):
            self.record.issues.append("Client marks the modifier as unfinished or unused")
        return unused

    def description_issues(self, *, complete: bool, text: str) -> None:
        if "<Monster Mod>" in text:
            self.record.issues.append("Client description has an unresolved monster modifier")
        level = _int(self.mod, "Level")
        max_level = _int(self.mod, "MaxLevel", level)
        if level < 0 or max_level < level:
            self.record.issues.append("Invalid modifier level range")
        if (
            not complete
            and not bool(text.strip())
            and (
                bool(self.ranges)
                or bool(self.conflicts)
                or not (
                    bool(
                        bool(self.infobox.get("granted_skill"))
                        or self.infobox.get("granted_buff_id")
                    )
                )
            )
        ):
            self.record.issues.append("No modifier description for the client effect")
