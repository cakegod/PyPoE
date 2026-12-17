"""Typed row selection shared by the same kinds of wiki builders across games."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import NewType

from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader, Table
from PyPoE.game.formats.identity import GameId
from PyPoE.game.formats.passive_graph import GraphGroupNode, PSGFile
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.game_id import game_id, game_id_matches

Row = DatRecord | IndexResult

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


class TableSelection:
    """Select rows from one DAT table, preserving the caller's order."""

    rr: RelationalReader
    table_name: str

    def export(self, parsed_args: BuilderOptions, rows: Sequence[Row], /) -> ExporterResult:
        raise NotImplementedError

    def by_rowid(self, parsed_args: BuilderOptions) -> ExporterResult:
        rows = self.rr[self.table_name][parsed_args.start : parsed_args.end]
        return self.export(parsed_args, rows)

    def by_id(self, parsed_args: BuilderOptions) -> ExporterResult:
        rows = select_indexed_rows(self.rr[self.table_name], "Id", parsed_args.id)
        return self.export(parsed_args, rows)

    def by_name(self, parsed_args: BuilderOptions) -> ExporterResult:
        rows = select_indexed_rows(self.rr[self.table_name], "Name", parsed_args.name)
        return self.export(parsed_args, rows)

    def by_filter(self, parsed_args: BuilderOptions) -> ExporterResult:
        pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        rows = self.rr[self.table_name].table_data
        if pattern:
            rows = [row for row in rows if pattern.matches(row)]
        return self.export(parsed_args, rows)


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
