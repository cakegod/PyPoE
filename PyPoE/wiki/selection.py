"""Typed row selection shared by the same kinds of wiki builders across games."""

from __future__ import annotations

import re
from argparse import Namespace
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Generic, NewType, TypeVar

from PyPoE.cli.console import Msg, console
from PyPoE.game.formats._passive_graph import GraphGroupNodeBase, PSGFileBase
from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader, Table
from PyPoE.game.formats.identity import GameId
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.wiki.game_id import game_id, game_id_matches

Row = DatRecord | IndexResult
_Result = TypeVar("_Result", covariant=True)
PassiveNodeId = NewType("PassiveNodeId", int)


@dataclass(frozen=True, slots=True)
class RowWindow:
    start: int | None
    end: int | None

    @classmethod
    def from_args(cls, args: Namespace) -> RowWindow:
        return cls(args.start, args.end)

    def select(self, table: Table) -> list[DatRecord]:
        return table.table_data[self.start : self.end]


@dataclass(frozen=True, slots=True)
class ColumnPattern:
    column: str
    pattern: re.Pattern[str]

    @classmethod
    def compile(cls, column: str, expression: str | None) -> ColumnPattern | None:
        return cls(column, re.compile(expression)) if expression else None

    def matches(self, row: Row) -> bool:
        if self.column == "Id":
            return game_id_matches(self.pattern, row)
        value: object = row[self.column]
        return isinstance(value, str) and self.pattern.match(value) is not None


def _select_indexed(
    table: Table, column: str, terms: Iterable[object], error_message: str
) -> list[Row]:
    table.ensure_index(column)
    index = table.index[column]
    unique = column in table.specification.columns_unique
    rows: list[Row] = []
    missing: list[str] = []
    for term in terms:
        match = index.get(term)
        if match is None:
            missing.append(str(term))
        elif unique:
            rows.append(match)
        else:
            rows.extend(match)
    if missing:
        console(error_message % "\n".join(missing), msg=Msg.warning)
    return rows


def select_indexed_rows(
    table: Table, column: str, terms: Iterable[str], error_message: str
) -> list[Row]:
    return _select_indexed(table, column, terms, error_message)


def select_indexed_ids(table: Table, terms: Iterable[GameId], error_message: str) -> list[Row]:
    """Select rows by game ``Id`` with a typed lookup value."""
    return _select_indexed(table, "Id", terms, error_message)


def _text(row: Row, column: str) -> str:
    value: object = row[column]
    if not isinstance(value, str):
        raise TypeError(f"Expected a string in DAT column {column!r}")
    return value


class TableSelection(Generic[_Result]):
    """Select rows from one DAT table, preserving the caller's order."""

    rr: RelationalReader
    _NOT_FOUND = "Several arguments have not been found:\n%s"
    _ID_ARG = "id"
    _NAME_ARG = "name"

    @property
    def table_name(self) -> str:
        raise NotImplementedError

    def _filter_ids(self, table: str, expression: str | None) -> list[DatRecord]:
        pattern = ColumnPattern.compile("Id", expression)
        return [row for row in self.rr[table].table_data if pattern is None or pattern.matches(row)]

    def export(self, parsed_args: Namespace, rows: Sequence[Row], /) -> _Result:
        raise NotImplementedError

    def by_rowid(self, parsed_args: Namespace) -> _Result:
        rows = RowWindow.from_args(parsed_args).select(self.rr[self.table_name])
        return self.export(parsed_args, rows)

    def by_id(self, parsed_args: Namespace) -> _Result:
        ids = (GameId(term) for term in getattr(parsed_args, self._ID_ARG))
        rows = select_indexed_ids(self.rr[self.table_name], ids, self._NOT_FOUND)
        return self.export(parsed_args, rows)

    def by_name(self, parsed_args: Namespace) -> _Result:
        names = getattr(parsed_args, self._NAME_ARG)
        rows = select_indexed_rows(self.rr[self.table_name], "Name", names, self._NOT_FOUND)
        return self.export(parsed_args, rows)


class AreaSelection(TableSelection[_Result]):
    _WORLDAREAS_FILE_NAME: str
    _NOT_FOUND = "Several areas have not been found:\n%s"

    @property
    def table_name(self) -> str:
        return self._WORLDAREAS_FILE_NAME

    def by_filter(self, parsed_args: Namespace) -> _Result:
        return self.export(parsed_args, self._filter_ids(self.table_name, parsed_args.re_id))


class MonsterSelection(TableSelection[_Result]):
    table_name = "MonsterVarieties.datc64"
    _NOT_FOUND = "Several monsters have not been found:\n%s"
    _ID_ARG = "monster_id"
    _NAME_ARG = "monster_name"

    def by_rowid(self, parsed_args: Namespace) -> _Result:
        rows = RowWindow.from_args(parsed_args).select(self.rr["MonsterVarieties.dat64"])
        return self.export(parsed_args, rows)

    def by_filter(self, parsed_args: Namespace) -> _Result:
        return self.export(
            parsed_args, self._filter_ids("MonsterVarieties.dat64", parsed_args.re_id)
        )


def normalize(id: int) -> PassiveNodeId:
    if id < 0 or id > 2**16:
        raise ValueError(f"id {id} not normal")
    return PassiveNodeId(id)


def index_passive_graph(
    file_system: FileSystem, psg_filename: str, graph_class: type[PSGFileBase]
) -> dict[PassiveNodeId, GraphGroupNodeBase]:
    graph = graph_class()
    graph.read(file_system.get_file(psg_filename))
    nodes: dict[PassiveNodeId, GraphGroupNodeBase] = {}
    for group in graph.groups:
        for node in group.nodes:
            nodes[normalize(node.passive_skill)] = node
    for node_id, node in nodes.items():
        for connection in node.connections:
            if connection in nodes:
                other = nodes[normalize(connection)]
                if node_id not in other.connections:
                    other.connections.append(node_id)
            else:
                console(f"Missing connection {connection} for {node_id}")
    return nodes


class PassiveSelection(TableSelection[_Result]):
    _PASSIVES_FILE_NAME: str
    _NOT_FOUND = "Several passives have not been found:\n%s"

    @property
    def table_name(self) -> str:
        return self._PASSIVES_FILE_NAME

    def _apply_filter(self, parsed_args: Namespace, passives: Sequence[Row]) -> Sequence[Row]:
        pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        return passives if pattern is None else [row for row in passives if pattern.matches(row)]


class _InternalExportSelection(TableSelection[_Result]):
    def export(self, parsed_args: Namespace, rows: Sequence[Row], /) -> _Result:
        return self._export(parsed_args, rows)

    def _export(self, parsed_args: Namespace, rows: Sequence[Row], /) -> _Result:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class ItemExclusions:
    """Match exact IDs and class-specific patterns without loading unrelated rows."""

    ids: frozenset[str]
    classes: frozenset[str] = frozenset()
    patterns: Mapping[str, re.Pattern[str]] = field(default_factory=dict)

    @classmethod
    def compile(
        cls, ids: frozenset[str], classes: Collection[str], patterns: Mapping[str, Collection[str]]
    ) -> ItemExclusions:
        return cls(
            ids,
            frozenset(classes),
            {
                key: re.compile("|".join(sorted(parts)), re.IGNORECASE)
                for key, parts in patterns.items()
            },
        )

    def allowing(self, classes: Collection[str]) -> ItemExclusions:
        return replace(self, classes=self.classes.difference(classes))

    def matches(self, metadata_id: str, class_id: str) -> bool:
        pattern = self.patterns.get(class_id)
        return (
            metadata_id in self.ids
            or class_id in self.classes
            or (pattern is not None and pattern.search(metadata_id) is not None)
        )


class ItemSelection(_InternalExportSelection[_Result]):
    num_processed: int
    table_name = "BaseItemTypes.dat64"
    _CLASS_KEY = "ItemClassesKey"
    _exclusions: ItemExclusions

    def _in_skip_list(self, item: Row) -> bool:
        return bool(item) and self._exclusions.matches(
            game_id(item), game_id(item[self._CLASS_KEY])
        )

    def _items_named(self, reader: RelationalReader, name: str) -> list[DatRecord]:
        table = reader[self.table_name]
        table.ensure_index("Name")
        return [item for item in table.index["Name"].get(name, ()) if not self._in_skip_list(item)]

    def by_filter(self, parsed_args: Namespace) -> _Result:
        name = ColumnPattern.compile("Name", parsed_args.re_name)
        id_pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        items = [
            row
            for row in self.rr[self.table_name].table_data
            if (name is None or name.matches(row))
            and (id_pattern is None or id_pattern.matches(row))
        ]
        class_ids = self._parse_class_filter(parsed_args)
        if class_ids:
            selected: list[DatRecord] = []
            for item in items:
                item_class: object = item[self._CLASS_KEY]
                if (
                    isinstance(item_class, (DatRecord, IndexResult))
                    and game_id(item_class) in class_ids
                ):
                    selected.append(item)
            items = selected
        return self._export(parsed_args, items)

    def _parse_class_filter(self, parsed_args: Namespace) -> set[GameId]:
        if parsed_args.item_class_id:
            table = self.rr["ItemClasses.dat64"]
            return {game_id(table.index["Id"][cls]) for cls in parsed_args.item_class_id}
        if parsed_args.item_class:
            table = self.rr["ItemClasses.dat64"]
            table.build_index("Name")
            return {game_id(table.index["Name"][cls][0]) for cls in parsed_args.item_class}
        return set()

    def _print_item_rowid(self, export_row_count: int, base_item_type: Row) -> None:
        print_granularity = 1 if export_row_count <= 100 else 500
        if self.num_processed % print_granularity == 0:
            console(f"Processing item with rowid {base_item_type.rowid}: {base_item_type['Name']}")
        self.num_processed += 1


def _simple_conflict_factory(data: Mapping[GameId, str]) -> Callable[[object, object, Row], str]:
    def _conflict_handler(self: object, infobox: object, base_item_type: Row) -> str:
        appendix = data.get(game_id(base_item_type), "")
        return _text(base_item_type, "Name") + appendix

    return _conflict_handler


class ModSelection(_InternalExportSelection[_Result]):
    _MODS_FILE_NAME: str
    _NOT_FOUND = "Several modifiers have not been found:\n%s"

    @property
    def table_name(self) -> str:
        return self._MODS_FILE_NAME


class SkillSelection(TableSelection[_Result]):
    table_name = "GrantedEffects.dat64"
    _ACTIVE_SKILLS = "ActiveSkills.dat64"
    _ID_ARG = "skill_id"

    def _effects_from_named_skills(self, active_skills: Iterable[Row]) -> Sequence[Row]:
        raise NotImplementedError

    def by_name(self, parsed_args: Namespace) -> _Result:
        rows = (
            select_indexed_rows(
                self.rr[self._ACTIVE_SKILLS], "DisplayedName", parsed_args.name, self._NOT_FOUND
            )
            if parsed_args.name
            else self.rr[self._ACTIVE_SKILLS].table_data
        )
        return self.export(parsed_args, self._effects_from_named_skills(rows))
