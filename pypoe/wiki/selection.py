"""Typed row selection shared by the same kinds of wiki builders across games."""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, NewType, cast

from pypoe.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader, Table
from pypoe.game.formats.passive_graph import PSGFile
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.game_id import game_id

if TYPE_CHECKING:
    from pypoe.export.options import BuilderOptions
    from pypoe.export.render import ExporterResult
    from pypoe.game.formats.identity import GameId
    from pypoe.game.formats.passive_graph import GraphGroupNode
    from pypoe.game.storage.filesystem import FileSystem

Row = DatRecord | IndexResult

PassiveNodeId = NewType("PassiveNodeId", int)


def filter_ids(rows: Iterable[Row], expression: str | None) -> Iterable[Row]:
    """Keep client order and validate IDs only when filtering on them.

    Returns:
        The computed value."""
    if not expression:
        return rows
    match = re.compile(expression).match
    return (row for row in rows if match(game_id(row)))


def _single_index_row(match: Row) -> Row:
    if isinstance(match, IndexResult):
        return match.only()
    return match


def readonly_index(table: Table, column: str) -> IndexMap:
    if hasattr(table, "ensure_readonly_relation_index"):
        table.ensure_readonly_relation_index(column)
    else:
        table.ensure_index(column)
    return table.index[column]


def select_indexed_rows(table: Table, column: str, terms: Iterable[str]) -> list[Row]:
    index = readonly_index(table, column)
    unique = column in table.specification.columns_unique
    rows: list[Row] = []
    missing: list[str] = []
    for term in terms:
        match = index.get(term)
        if not match:
            missing.append(str(term))
        elif unique:
            rows.append(_single_index_row(match))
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

    rr: RelationalReader = cast("RelationalReader", object())
    table_name: ClassVar[str]

    def export(self, parsed_args: BuilderOptions, rows: Sequence[Row], /) -> ExporterResult:
        del parsed_args, rows
        raise NotImplementedError(f"{type(self).__name__} must implement export")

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
        rows = filter_ids(self.rr[self.table_name], parsed_args.re_id)
        return self.export(parsed_args, list(rows))


def normalize(node_id: int) -> PassiveNodeId:
    if node_id < 0 or node_id > 2**16 - 1:
        raise ValueError(f"PassiveSkillGraphId {node_id} out of range")
    return PassiveNodeId(node_id)


def index_passive_graph(
    file_system: FileSystem, psg_filename: str
) -> dict[PassiveNodeId, GraphGroupNode[int]]:
    graph = PSGFile[int]()
    graph.read(file_system.get_file(psg_filename))
    nodes: dict[PassiveNodeId, GraphGroupNode[int]] = {}
    for group in graph.groups:
        for node in group.nodes:
            node_id = normalize(node.passive_skill)
            existing = nodes.get(node_id)
            if existing is not None:
                console(f"Duplicate passive graph node {node_id}; merging connections")
                existing.connections.extend(
                    edge for edge in node.connections if edge not in existing.connections
                )
            else:
                nodes[node_id] = node
    for node_id, node in nodes.items():
        kept: list[int] = []
        for connection in node.connections:
            if (target := nodes.get(normalize(connection))) is not None:
                if node_id not in target.connections:
                    target.connections.append(node_id)
                kept.append(connection)
            else:
                console(f"Missing connection {connection} for {node_id}")
        node.connections[:] = kept
    return nodes


def _connection_row(
    result: IndexResult | Mapping[str, object],
) -> DatRecord | Mapping[str, object]:
    if isinstance(result, Mapping):
        return result
    rows = list(result)
    if not rows:
        raise KeyError("Empty passive connection index")
    return min(rows, key=lambda row: (not bool(row["Id"]), row.rowid))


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
        targets: list[str] = []
        for connection in node.connections:
            result = by_id.get(normalize(connection))
            if not result:
                console(f"Missing passive row for connection {connection} from {graph_id}")
                continue
            targets.append(game_id(_connection_row(result)))
        if not targets:
            continue
        number += 1
        fields[f"tree{number}_id"] = tree
        fields[f"tree{number}_connections"] = ",".join(targets)
    if fields.get("tree1_connections"):
        fields["connections"] = fields["tree1_connections"]


@dataclass(frozen=True, slots=True)
class ItemExclusions:
    """Match exact IDs and class-specific patterns without loading unrelated rows."""

    ids: frozenset[str]
    classes: frozenset[str] = frozenset()
    patterns: Mapping[str, re.Pattern[str]] = field(default_factory=dict[str, re.Pattern[str]])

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

    def matches(self, metadata_id: str, class_id: str) -> bool:
        pattern = self.patterns.get(class_id)
        return (
            metadata_id in self.ids
            or class_id in self.classes
            or (pattern is not None and pattern.search(metadata_id) is not None)
        )
