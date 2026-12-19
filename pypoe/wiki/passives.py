"""Passive and alternate-passive projection shared by both games."""

from __future__ import annotations

import re
import warnings
from collections.abc import Iterable, Mapping, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar, cast

from typing_extensions import override

from pypoe.export.render import ExporterResult
from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.columns import Column, ColumnMap, add_stat_ranges, project
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import passive_icon
from pypoe.wiki.model import POE2, GameAdapter, Record
from pypoe.wiki.numeric import random_stats
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.selection import PassiveNodeId, Row, TableSelection, filter_ids, index_passive_graph

if TYPE_CHECKING:
    from pypoe.export.options import BuilderOptions
    from pypoe.game.formats.identity import GameId
    from pypoe.game.formats.passive_graph import GraphGroupNode


def _row_value(row: object, key: str) -> object:
    if isinstance(row, Mapping):
        return cast("Mapping[str, object]", row).get(key)
    if isinstance(row, DatRecord):
        return row[key]
    if isinstance(row, IndexResult) and len(row) == 1:
        return _row_value(row.only(), key)
    return None


def _rows(value: object) -> list[object]:
    if isinstance(value, (list, IndexResult)):
        return list(cast("Iterable[object]", value))
    return []


# Structural nodes can legitimately have no effect text.
_STRUCTURAL = frozenset(
    [
        "is_icon_only",
        "is_jewel_socket",
        "is_ascendancy_starting_node",
        "is_atlas_starting_node",
        "is_multiple_choice",
        "is_multiple_choice_option",
        "is_free",
    ]
)


def _format_flavour(value: object) -> object:
    return value.replace("\n", "<br>").replace("\r", "") if isinstance(value, str) else value


def _format_reminders(value: object) -> object:
    return "<br>".join(str(_row_value(row, "Text")) for row in _rows(value))


FLAVOUR = Column("FlavourText", "flavour_text", _format_flavour, when=bool)

IDENTITY = (Column("Id", "id"), Column("Name", "name", when=bool), FLAVOUR)
REMINDERS = Column("ReminderStrings", "reminder_text", _format_reminders, when=bool)


def buff_ids(schema: GameAdapter) -> Column:
    def format_buffs(value: object) -> object:
        buffs = [game_id(_row_value(row, schema.buff_definition)) for row in _rows(value)]
        return ",".join(buffs)

    return Column(
        "PassiveSkillBuffs",
        "buff_id",
        format_buffs,
        when=bool,
    )


def get_translation_file(passive_id: str) -> str:
    return (
        "atlas_stat_descriptions.csd"
        if passive_id.startswith("atlas")
        else "passive_skill_stat_descriptions.csd"
    )


def add_stat_slots(
    row: object,
    fields: dict[str, object],
    links: Iterable[object],
    prefix: str = "",
    suffix: str = "",
) -> tuple[list[str], list[object]]:
    """Match fixed value columns to their stat links, including linked zeroes.

    Returns:
        The computed value."""
    stats: list[str] = []
    values: list[object] = []
    for slot, link in enumerate(links, 1):
        value = _row_value(row, f"Stat{slot}Value{suffix}")
        fields[f"{prefix}stat{slot}_id"] = stat = game_id(link)
        fields[f"{prefix}stat{slot}_value"] = value
        stats.append(stat)
        values.append(value)
    return stats, values


class PassiveBuilder(TableSelection, WikiParser):
    table_name: ClassVar[str] = "PassiveSkills.datc64"
    page_issues: list[str] | None = None
    _COPY_KEYS: ClassVar[ColumnMap]
    _exclude_prefixes: tuple[str, ...] = ()
    _review: bool = False
    _allow_unnamed: bool = False
    _stat_limit: int | None = None
    _proxy_column: str | None = None

    @override
    def export(self, parsed_args: BuilderOptions, passives: Sequence[Row], /) -> ExporterResult:
        self._store_parsed_args(parsed_args)
        pages = ExporterResult()
        rows: list[Row] = []
        for row in filter_ids(passives, parsed_args.re_id):
            if self._allow_unnamed:
                rows.append(row)
                continue
            row_id = _row_value(row, "Id")
            name = _row_value(row, "Name")
            if not isinstance(row_id, str) or not row_id or not isinstance(name, str) or not name:
                label = row_id if isinstance(row_id, str) and row_id else "?"
                pages.skipped.append((label, "Missing passive ID or name"))
                continue
            if name.startswith(("[DNT", "[UNUSED")) or game_id(row).startswith(
                self._exclude_prefixes
            ):
                continue
            if self._proxy_column and _row_value(row, self._proxy_column):
                continue
            rows.append(row)
        if not rows:
            console("No passives found for the specified parameters. Quitting.", msg=Msg.warning)
            return pages

        console(f"Found {len(rows)} passives, processing...")
        self._image_init(parsed_args)
        increment = max(len(rows) // 100, 100)
        for number, row in enumerate(rows, 1):
            passive_id = game_id(row)
            if number % increment == 0:
                console(f"Processing passive {passive_id} at {number}")
            self.page_issues = [] if self._review else None
            fields = self._infobox(row)
            if self.page_issues is not None:
                self._validate(row, fields, self.page_issues)
            Record("passive", passive_id, fields, self.page_issues or []).emit(
                pages, self.schema, parsed_args
            )
        return pages

    def _infobox(self, passive: Row) -> dict[str, object]:
        del passive
        raise NotImplementedError(f"{type(self).__name__} must implement _infobox")

    @staticmethod
    def _validate(_passive: Row, fields: dict[str, object], issues: list[str]) -> None:
        for key in ("flavour_text", "reminder_text", "stat_text"):
            if any(marker in str(fields.get(key, "")) for marker in ("[DNT", "[UNUSED")):
                issues.append(f"Client marks passive {key} as unfinished or unused")
                del fields[key]
        if not fields.get("stat_text") and _STRUCTURAL.isdisjoint(fields):
            issues.append("No passive description in the client")

    def _check_stat_slots(self, passive: Row, count: int) -> None:
        # The values live in fixed columns, separately from the variable-length
        # list of stat links. Never assign a leftover amount to another stat.
        if self.page_issues is None:
            return
        for key in passive.keys():  # ruff: ignore[in-dict-keys] - DatRecord iterates values, not columns.
            slot = re.fullmatch(r"Stat(\d+)(?:Value|Min|Max)", key)
            if slot and int(slot[1]) > count:
                value = _row_value(passive, key)
                if value:
                    self.page_issues.append(f"{key} is {value} but has no stat ID")

    def _stat_text(
        self, stats: Iterable[str], values: Iterable[int | tuple[int, int]], translation_file: str
    ) -> str:
        return "<br>".join(self._get_stats(stats, values, translation_file=translation_file))

    def _handle_icon(self, infobox: dict[str, object], passive: Row) -> None:
        file_path = _row_value(passive, "Icon_DDSFile")
        if not isinstance(file_path, str) or not file_path:
            if self.page_issues is not None:
                self.page_issues.append("No passive icon in the client")
            else:
                warnings.warn(
                    f"Icon path file not found for {game_id(passive)}: {_row_value(passive, 'Name')}",
                    stacklevel=2,
                )
            return
        icon = passive_icon(file_path)
        infobox["icon"] = icon

        if self.parsed_args.store_images:
            self._write_dds(
                self._icon_data(file_path),
                self._img_path / f"{icon} passive skill icon.dds",
                self.parsed_args,
            )

    def _icon_data(self, path: str) -> bytes:
        return self.file_system.get_file(path)

    def _build_psg(self, filename: str) -> dict[PassiveNodeId, GraphGroupNode[int]]:
        return index_passive_graph(self.file_system, filename)

    @cached_property
    def _skill_trees(self) -> dict[GameId, Mapping[PassiveNodeId, GraphGroupNode[int]]]:
        trees: dict[GameId, Mapping[PassiveNodeId, GraphGroupNode[int]]] = {}
        for row in self.rr["PassiveSkillTrees.dat64"]:
            graph = _row_value(row, "PassiveSkillGraph")
            if isinstance(graph, str):
                trees[game_id(row)] = self._build_psg(graph + ".psg")
        return trees

    def _stat_slots(
        self,
        passive: Row,
        fields: dict[str, object],
        prefix: str = "",
        suffix: str = "",
    ) -> tuple[list[str], list[object]]:
        # Linked zeroes consume a slot too; aura stats follow the last link.
        links = _rows(_row_value(passive, "Stats" + suffix))
        if self._stat_limit is not None:
            links = links[: self._stat_limit]
        self._check_stat_slots(passive, len(links))
        return add_stat_slots(passive, fields, links, prefix, suffix)

    def _buffs(
        self,
        passive: Row,
        fields: dict[str, object],
        slot: int,
        prefix: str = "",
        text: str = "",
    ) -> str:
        key = "BuffsHardmode" if prefix else "PassiveSkillBuffs"
        for buff in _rows(_row_value(passive, key)):
            definition = _row_value(buff, self.schema.buff_definition)
            binary = (
                _row_value(definition, self.schema.binary_stats)
                if self.schema.binary_stats
                else None
            )
            raw_stats = binary or _row_value(definition, self.schema.buff_stats)
            stats = [game_id(stat) for stat in _rows(raw_stats)]
            raw_values = _rows(_row_value(buff, "Buff_StatValues"))
            values: list[int | tuple[int, int]] = (
                [1] * len(stats)
                if binary
                else [value for value in raw_values if isinstance(value, int)]
            )
            for stat, value in zip(stats, values, strict=self._review):
                fields[f"{prefix}stat{slot}_id"] = stat
                fields[f"{prefix}stat{slot}_value"] = value
                slot += 1
            line = self._stat_text(stats, values, "passive_skill_aura_stat_descriptions.csd")
            radius_value = _row_value(buff, "AuraRadius")
            if isinstance(radius_value, (int, float)) and radius_value:
                radius = radius_value / 10
                line = re.sub(r"\[\[Nearby\|?([^]]*)]]", rf"{{{{Radius|\1|{radius}m}}}}", line)
            text = f"{text}<br>{line}" if text else line
        return text


class AlternatePassives(PassiveBuilder):
    table_name: ClassVar[str] = "AlternatePassiveSkills.datc64"

    def _translation_file(self, _key: str) -> str:
        if self.schema.game != POE2.game:
            raise NotImplementedError(f"Game {self.schema.game} must implement _translation_file")
        return "passive_skill_stat_descriptions.csd"

    @override
    def _infobox(self, passive: Row) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        if self.page_issues is not None and (
            "random_stats_min" in fields or "random_stats_max" in fields
        ):
            try:
                stats_range = random_stats(fields)
                del stats_range
            except ValueError as exc:
                self.page_issues.append(str(exc))
        for size in _rows(_row_value(passive, "PassiveType")):
            if size == self._constants.PassiveSkillSizes.KEYSTONE:
                fields["is_keystone"] = True
            elif size == self._constants.PassiveSkillSizes.NOTABLE:
                fields["is_notable"] = True
        self._handle_icon(fields, passive)

        links = _rows(_row_value(passive, "StatsKeys"))
        if self._stat_limit is not None:
            links = links[: self._stat_limit]
        stats = [game_id(stat) for stat in links]
        self._check_stat_slots(passive, len(stats))
        values: list[tuple[int, int]] = []
        for i in range(1, len(stats) + 1):
            low = _row_value(passive, f"Stat{i}Min")
            high = _row_value(passive, f"Stat{i}Max")
            if not isinstance(low, int) or not isinstance(high, int):
                continue
            values.append((low, high))
        add_stat_ranges(fields, stats, values)
        text = self._stat_text(stats, values, self._translation_file(game_id(passive)))
        if text:
            fields["stat_text"] = text
        return fields
