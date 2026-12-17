"""Typed row selection shared by the same kinds of wiki builders across games."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Generic, NewType, TypeVar

from PyPoE.export.options import BuilderOptions
from PyPoE.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader, Table
from PyPoE.game.formats.identity import GameId
from PyPoE.game.formats.passive_graph import GraphGroupNode, PSGFile
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.game_id import game_id, game_id_matches

Row = DatRecord | IndexResult
_Result = TypeVar("_Result", covariant=True)
PassiveNodeId = NewType("PassiveNodeId", int)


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


def select_indexed_rows(table: Table, column: str, terms: Iterable[str]) -> list[Row]:
    table.ensure_index(column)
    index = table.index[column]
    unique = column in table.specification.columns_unique
    rows: list[Row] = []
    missing: list[str] = []
    for term in terms:
        match = index.get(term)
        if not match:
            missing.append(str(term))
        elif unique:
            rows.append(match)
        else:
            rows.extend(match)
    if missing:
        # Builders already report empty selections. A partial match, however,
        # would overwrite a complete draft and report success, even in quiet mode.
        if rows:
            unmatched = ", ".join(map(repr, missing))
            raise ValueError(f"No match for {unmatched}. Refusing a partial export.")
        console(f"No match for {', '.join(missing)}.", msg=Msg.warning)
    return rows


def _text(row: Row, column: str) -> str:
    value: object = row[column]
    if not isinstance(value, str):
        raise TypeError(f"Expected a string in DAT column {column!r}")
    return value


class TableSelection(Generic[_Result]):
    """Select rows from one DAT table, preserving the caller's order."""

    rr: RelationalReader
    table_name: str

    def export(self, parsed_args: BuilderOptions, rows: Sequence[Row], /) -> _Result:
        raise NotImplementedError

    def by_rowid(self, parsed_args: BuilderOptions) -> _Result:
        rows = self.rr[self.table_name][parsed_args.start : parsed_args.end]
        return self.export(parsed_args, rows)

    def by_id(self, parsed_args: BuilderOptions) -> _Result:
        rows = select_indexed_rows(self.rr[self.table_name], "Id", parsed_args.id)
        return self.export(parsed_args, rows)

    def by_name(self, parsed_args: BuilderOptions) -> _Result:
        rows = select_indexed_rows(self.rr[self.table_name], "Name", parsed_args.name)
        return self.export(parsed_args, rows)

    def by_filter(self, parsed_args: BuilderOptions) -> _Result:
        pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        rows = self.rr[self.table_name].table_data
        if pattern:
            rows = [row for row in rows if pattern.matches(row)]
        return self.export(parsed_args, rows)


class AreaSelection(TableSelection[_Result]):
    table_name = "WorldAreas.datc64"


def normalize(id: int) -> PassiveNodeId:
    if id < 0 or id > 2**16:
        raise ValueError(f"id {id} not normal")
    return PassiveNodeId(id)


def index_passive_graph(
    file_system: FileSystem, psg_filename: str
) -> dict[PassiveNodeId, GraphGroupNode[int]]:
    graph = PSGFile[int]()
    graph.read(file_system.get_file(psg_filename))
    nodes: dict[PassiveNodeId, GraphGroupNode[int]] = {}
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


def add_tree_links(
    fields: dict[str, object],
    graph_id: PassiveNodeId,
    trees: Mapping[GameId, Mapping[PassiveNodeId, GraphGroupNode[int]]],
    by_id: IndexMap,
) -> None:
    """Number connected trees in order. The first also supplies the unnumbered links."""
    number = 0
    for tree, nodes in trees.items():
        node = nodes.get(graph_id)
        if not node or not node.connections:
            continue
        number += 1
        fields[f"tree{number}_id"] = tree
        fields[f"tree{number}_connections"] = ",".join(
            game_id(by_id[normalize(target)]) for target in node.connections
        )
    if fields.get("tree1_connections"):
        fields["connections"] = fields["tree1_connections"]


class PassiveSelection(TableSelection[_Result]):
    def _apply_filter(self, parsed_args: BuilderOptions, passives: Sequence[Row]) -> Sequence[Row]:
        pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        return passives if pattern is None else [row for row in passives if pattern.matches(row)]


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


@dataclass(frozen=True, slots=True)
class ItemSchema:
    """Native BaseItemTypes column names used by selection and rendering."""

    game: int
    item_class: str
    flavour: str
    implicits: str
    visual: str


class ItemSelection(TableSelection[_Result]):
    num_processed: int
    table_name = "BaseItemTypes.dat64"
    schema: ItemSchema
    _exclusions: ItemExclusions

    def _in_skip_list(self, item: Row) -> bool:
        return bool(item) and self._exclusions.matches(
            game_id(item), game_id(item[self.schema.item_class])
        )

    def _items_named(self, reader: RelationalReader, name: str) -> list[DatRecord]:
        table = reader[self.table_name]
        table.ensure_index("Name")
        return [item for item in table.index["Name"].get(name, ()) if not self._in_skip_list(item)]

    def by_filter(self, parsed_args: BuilderOptions) -> _Result:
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
                item_class: object = item[self.schema.item_class]
                if (
                    isinstance(item_class, (DatRecord, IndexResult))
                    and game_id(item_class) in class_ids
                ):
                    selected.append(item)
            items = selected
        return self.export(parsed_args, items)

    def _parse_class_filter(self, parsed_args: BuilderOptions) -> set[GameId]:
        terms = parsed_args.item_class_id or parsed_args.item_class
        if not terms:
            return set()
        column, flag = ("Id", "--class-id") if parsed_args.item_class_id else ("Name", "--class")
        table = self.rr["ItemClasses.dat64"]
        table.ensure_index(column)
        ids: set[GameId] = set()
        for term in terms:
            matches = table.index[column].get(term)
            if not matches:
                raise ValueError(f"No matching item class for {flag} {term!r}.")
            # A display name can cover several IDs, e.g. PoE 2's Map Fragments.
            ids.update(game_id(row) for row in matches)
        return ids

    def _print_item_rowid(self, export_row_count: int, base_item_type: Row) -> None:
        print_granularity = 1 if export_row_count <= 100 else 500
        if self.num_processed % print_granularity == 0:
            console(f"Processing item with rowid {base_item_type.rowid}: {base_item_type['Name']}")
        self.num_processed += 1


class ModSelection(TableSelection[_Result]):
    table_name = "Mods.datc64"

    def by_filter(self, parsed_args: BuilderOptions) -> _Result:
        pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        domain, generation, mode = (
            parsed_args.domain,
            parsed_args.generation_type,
            parsed_args.game_mode,
        )
        mods = [
            mod
            for mod in self.rr[self.table_name]
            if (pattern is None or pattern.matches(mod))
            and (not domain or getattr(mod["Domain"], "name", None) == domain)
            and (not generation or getattr(mod["GenerationType"], "name", None) == generation)
            and (mode in (None, "ALL") or getattr(mod["GameMode"], "name", None) in ("ALL", mode))
        ]
        return self.export(parsed_args, mods)


class SkillSelection(TableSelection[_Result]):
    table_name = "GrantedEffects.dat64"

    def _effects_from_named_skills(self, active_skills: Iterable[Row]) -> Sequence[Row]:
        raise NotImplementedError

    def by_name(self, parsed_args: BuilderOptions) -> _Result:
        table = self.rr["ActiveSkills.dat64"]
        rows = select_indexed_rows(table, "DisplayedName", parsed_args.name)
        return self.export(parsed_args, self._effects_from_named_skills(rows))
