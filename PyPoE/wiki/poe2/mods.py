"""PoE 2 modifier infoboxes."""

import re
from collections.abc import Iterator, Mapping, Sequence
from enum import Enum
from functools import cached_property
from typing import TypeGuard

from typing_extensions import override

from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.game.constants.poe2 import MOD_DOMAIN
from PyPoE.game.formats.dat import DatRecord, IndexMap, IndexResult
from PyPoE.wiki.columns import (
    Column,
    ColumnMap,
    copied,
    joined_ids,
    name_of,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.mods import ModBuilder
from PyPoE.wiki.parser_base import mod_slots
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.selection import Row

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
    return level != 100


def _mod_name(name: str) -> str:
    """A coloured tooltip has a one-line title above its effect descriptions."""
    if name.startswith("<"):
        title = _RUNE_ICON.sub("", name.splitlines()[0])
        if match := re.fullmatch(r"<rgb\(\d+,\d+,\d+\)>\{([^{}]+)\}", title):
            return parser.strip_keywords(match[1])
    return name


def _stat_link(mod: Row, key: str, stat: object) -> object:
    # The lenient reader returns None for both empty and out-of-range links,
    # and leaves the original index in place when the target table is missing.
    if stat is None:
        stat = mod.raw(key)
    if isinstance(stat, int):
        msg = f"{game_id(mod)}: {key} refers to unavailable Stats row {stat}."
        raise ValueError(msg)
    return stat


def _int_pair(value: tuple[object, object]) -> tuple[int, int]:
    low, high = value
    if type(low) is not int or type(high) is not int:
        msg = f"Expected an integer modifier range, got {type(low).__name__}, {type(high).__name__}"
        raise TypeError(msg)
    return low, high


class ModParser(ModBuilder, parser.BaseParser):
    _COPY_KEYS: ColumnMap = (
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
                    msg = f"{game_id(mod)}: expected one effect for {key}"
                    raise ValueError(msg)
                effects = _list_value(_record_get(gem, "GemEffects"))
                if len(effects) != 1:
                    msg = f"{game_id(mod)}: expected one effect for {key}"
                    raise ValueError(msg)
                first = _record_value(effects[0])
                if first is None:
                    msg = f"{game_id(mod)}: expected one effect for {key}"
                    raise ValueError(msg)
                yield game_id(_record_get(first, "GrantedEffect"))

    def _map_descriptions(self, mod: Row, stats: Sequence[str]) -> str | None:
        domain = _enum_name(_get(mod, "Domain"))
        if domain == "DESECRATED" and any(
            game_id(t) == "map" for t in _records(mod, "SpawnWeight_Tags")
        ):
            return "map_stat_descriptions.csd"
        if domain == "AREA" and self.specification.poe2_patch:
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
            if pairs:
                keys, amounts = zip(*pairs, strict=True)
                lines.extend(
                    self._get_stats(
                        keys, amounts, mod, path, retained_private=private, standalone=complete
                    )
                )
        return lines

    def by_item(self, parsed_args: BuilderOptions) -> ExporterResult:
        from PyPoE.wiki.poe2.items import item_implicit_mods

        rows = item_implicit_mods(self.rr)
        if parsed_args.id:
            selected = set(parsed_args.id)
            rows = [mod for mod in rows if game_id(mod) in selected]
        return self._export(parsed_args, rows)

    def _export(self, parsed_args: BuilderOptions, rows: Sequence[Row]) -> ExporterResult:
        result: object = super().export(parsed_args, rows)
        if isinstance(result, ExporterResult):
            return result
        msg = "Modifier export did not return an ExporterResult"
        raise TypeError(msg)

    @override
    def _grants(
        self, mod: Row, fields: dict[str, object], skills: Mapping[str, object]
    ) -> list[object]:
        result: object = super()._grants(mod, fields, skills)
        return result if _is_list(result) else []

    @override
    def _effects(self, mod: Row, record: Record) -> None:
        infobox = record.fields
        domain = _get(mod, "Domain")
        # In 1.0, several old domain numbers changed meaning. Keep the
        # raw client number, and label it only on pages using the new IDs.
        if isinstance(domain, MOD_DOMAIN) and domain >= MOD_DOMAIN.REFORGED:
            infobox["domain_name"] = domain.name.replace("_", " ").title()

        buff_stats = self._grants(mod, infobox, dict.fromkeys(self._skills(mod)))
        # The wiki stores numeric slots independently of tooltip lines.
        # Keep zero and buff-owned ranges in source order; never present
        # a buff's values as a second, direct modifier effect.
        inactive: dict[int, tuple[int, int]] = {}
        ranges: dict[str, tuple[int, int]] = {}
        conflicts: set[str] = set()
        public: set[str] = set()
        linked: list[str] = []
        last_link = 0
        for i, key, raw_link, raw_range in mod_slots(mod):
            link = _stat_link(mod, key, raw_link)
            low, high = _int_pair(raw_range)
            if link is None:
                if low or high:
                    inactive[i] = (low, high)
                continue
            stat = game_id(link)
            link_row = _record_value(link)
            if link_row is None or isinstance(link_row, str):
                msg = f"{game_id(mod)}: {key} refers to an invalid Stats row"
                raise TypeError(msg)
            is_public = (
                link_row.get("IsPublic")
                if isinstance(link_row, DatRecord) or _is_mapping(link_row)
                else None
            )
            if is_public is not False:
                public.add(stat)
            # Module:Util stops at the first missing ordinal.
            last_link = i
            linked.append(stat)
            slot = len(linked)
            infobox[f"stat{slot}_id"] = stat
            infobox[f"stat{slot}_min"] = low
            infobox[f"stat{slot}_max"] = high
            if link in buff_stats or stat in conflicts:
                continue
            # CSD inputs are keyed by ID, not slot. Never choose one of
            # several different ranges or combine them without evidence.
            if ranges.setdefault(stat, (low, high)) != (low, high):
                del ranges[stat]
                conflicts.add(stat)
        # ModType independently enumerates the stat IDs in order, even
        # for a marker with no stats. Only that agreement establishes a
        # complete standalone record. Sparse clients keep strict checks.
        kind = _record(mod, "ModType")
        complete = False
        if kind is not None and "Stat" in kind.keys():  # ruff: ignore[in-dict-keys]
            raw_declared = _record_get(kind, "Stat")
            declared_stats = (
                [game_id(stat) for stat in raw_declared] if _is_list(raw_declared) else []
            )
            if declared_stats != linked:
                record.issues.append("Linked stats disagree with ModType")
            else:
                complete = True
        if inactive:
            if complete and min(inactive) > last_link:
                self.inactive_ranges[game_id(mod)] = {
                    f"Stat{i}": value for i, value in inactive.items()
                }
            else:
                for i, value in inactive.items():
                    record.issues.append(f"Stat{i} has a nonzero range but no stat ID {value}")
        for stat in sorted(conflicts):
            # The client reuses this private marker for unrelated amounts.
            # All slots survive but it has no shared value to translate.
            if not complete or stat != "dummy_stat_display_nothing" or stat in public:
                record.issues.append(f"Conflicting ranges for {stat}; translation omitted")
        lines = self._mod_lines(mod, ranges, frozenset(ranges.keys() - public), complete)
        text = _RUNE_ICON.sub("", "<br>".join(lines))
        name = _text(mod, "Name")
        if complete and name == "TBD":
            # A name is optional. Leave any existing editor name alone.
            _ = infobox.pop("name", None)
            self.placeholder_names.append(game_id(mod))
        unused = "[DNT-UNUSED]" in name or "[DNT-UNUSED]" in text
        if (not complete and name == "TBD") or (
            not unused and any(mark in name or mark in text for mark in ("[DNT", "[UNUSED"))
        ):
            record.issues.append("Client marks the modifier as unfinished or unused")
        if "<Monster Mod>" in text:
            record.issues.append("Client description has an unresolved monster modifier")
        level = _int(mod, "Level")
        max_level = _int(mod, "MaxLevel", level)
        if level < 0 or max_level < level:
            record.issues.append("Invalid modifier level range")
        if (
            not complete
            and not text.strip()
            and (
                ranges
                or conflicts
                or not (infobox.get("granted_skill") or infobox.get("granted_buff_id"))
            )
        ):
            record.issues.append("No modifier description for the client effect")
        infobox["stat_text"] = parser.process_keywords(text)
        if unused:
            record.local_only = "Client marks this modifier [DNT-UNUSED]"
