from __future__ import annotations

import posixpath
import warnings
from collections.abc import Iterable, Mapping, Sequence
from functools import cached_property
from typing import ClassVar, TypeGuard

from typing_extensions import override

from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.game.formats.identity import GameId
from PyPoE.game.formats.passive_graph import GraphGroupNode
from PyPoE.wiki.columns import (
    Column,
    ColumnMap,
    copied,
    name_of,
    positive,
    present,
    project,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.passives import (
    FLAVOUR,
    IDENTITY,
    REMINDERS,
    AlternatePassives,
    PassiveBuilder,
    buff_ids,
)
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.selection import (
    PassiveNodeId,
    Row,
    add_tree_links,
    index_passive_graph,
    normalize,
)

RowLike = DatRecord | Mapping[str, object]


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _lookup(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if _is_mapping(row):
        return row.get(key)
    if isinstance(row, IndexResult) and len(row) == 1:
        return _lookup(row.only(), key)
    return None


def _text(row: object, key: str) -> str:
    value = _lookup(row, key)
    return value if isinstance(value, str) else ""


def _int(row: object, key: str, default: int = 0) -> int:
    value = _lookup(row, key)
    return value if type(value) is int else default


def _record(value: object) -> RowLike | None:
    if isinstance(value, DatRecord) or _is_mapping(value):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    return None


def _list_field(row: object, key: str) -> list[object]:
    value = _lookup(row, key)
    if isinstance(value, list):
        return [*value]
    return []


def _granted_skill_id(value: object) -> object:
    effects = _list_field(value, "GemEffects")
    if not effects:
        return ""
    variant = _record(effects[0])
    if variant is None:
        return ""
    return game_id(_lookup(variant, "GrantedEffect"))


def _alternate_tree(value: object) -> object:
    tree = _record(value)
    return _lookup(tree, "ConquerorType") if tree is not None else None


def _is_int_pair(value: object) -> TypeGuard[tuple[int, int]]:
    return (
        isinstance(value, tuple)
        and len(value) == 2
        and type(value[0]) is int
        and type(value[1]) is int
    )


class BasePassiveSkillParser(PassiveBuilder, parser.BaseParser):
    _review: bool = True

    @override
    def _icon_data(self, path: str) -> bytes:
        directory, filename = posixpath.split(path)
        try:
            return super()._icon_data(posixpath.join(directory, "4k", filename))
        except FileNotFoundError:
            return super()._icon_data(path)

    @override
    def _stat_text(
        self, stats: Iterable[str], values: Iterable[object], translation_file: str
    ) -> str:
        typed: list[int | tuple[int, int]] = []
        for value in values:
            if type(value) is int or _is_int_pair(value):
                typed.append(value)
        lines = self._get_stats(stats, typed, translation_file=translation_file)
        return parser.process_keywords("<br>".join(lines))


class PassiveSkillParser(BasePassiveSkillParser):
    table_name: ClassVar[str] = "PassiveSkills.datc64"

    _COPY_KEYS: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("Name", "name", parser.strip_keywords, when=bool),
        FLAVOUR,
        # 0.5.5.10 only. The 1.0 PassiveSkills table has no reminder column,
        # and the 1.0 schema drops this map key when the column is absent.
        REMINDERS,
        Column("AtlasSubTree", "atlas_sub_tree", game_id, when=bool),
        Column("Ascendancy", "ascendancy_class", name_of, when=bool),
        buff_ids(parser.BaseParser.schema),
        Column("SkillPointsGranted", "skill_points", when=positive),
        Column("WeaponPointsGranted", "weapon_points_granted", when=positive),
        Column(
            "GrantedSkill",
            "granted_skill",
            _granted_skill_id,
            when=bool,
        ),
        Column("IsRootOfAtlasTree", "is_atlas_starting_node", when=bool),
        *copied(
            "IsAscendancyStartingNode",
            "IsKeystone",
            "IsNotable",
            "IsAttribute",
            "IsMultipleChoice",
            "IsMultipleChoiceOption",
            when=bool,
        ),
        Column("IsJustIcon", "is_icon_only", when=bool),
        *copied("IsJewelSocket", "IsFree", when=bool),
    )

    @override
    def _build_psg(self, filename: str) -> dict[PassiveNodeId, GraphGroupNode[int]]:
        try:
            return index_passive_graph(self.file_system, filename)
        except OSError:
            # The 1.0.0.1 CDN returns 403 for the league skill-graph bundle.
            # Those graphs only supply extra coordinates, not passive rows.
            if "LeagueSkillGraphs" not in filename:
                raise
            warnings.warn(
                f"Passive graph {filename} is missing from this patch; rendering the league passives without graph coordinates.",
                stacklevel=2,
            )
            return {}

    @cached_property
    def _graph_trees(self) -> dict[GameId, Mapping[PassiveNodeId, GraphGroupNode[int]]]:
        trees: dict[GameId, Mapping[PassiveNodeId, GraphGroupNode[int]]] = {}
        for row in self.rr["PassiveSkillTrees.dat64"]:
            graph = _text(row, "PassiveSkillGraph")
            if graph:
                trees[game_id(row)] = self._build_psg(graph + ".psg")
        return trees

    @cached_property
    def _hidden_nodes(self) -> set[str]:
        return {
            game_id(row)
            for row in self.rr[self.table_name]
            if not parser.visible_name(_text(row, "Name"))
        }

    @cached_property
    def _graph_replacements(self) -> set[str]:
        """Variants and overrides reuse a graph position, not its stored edges.

        Returns:
            The metadata IDs whose graph position is reusable.
        """
        anchors: set[str] = set()
        types: set[str] = set()
        for row in self.rr[self.table_name]:
            if not parser.visible_name(_text(row, "Name")) or not _text(row, "Id"):
                continue
            position = _int(row, "PassiveSkillGraphId", -1)
            if not any(position in nodes for nodes in self._graph_trees.values()):
                continue
            anchors.add(game_id(row))
            variant = _record(_lookup(row, "VariantType"))
            if variant is not None:
                types.add(game_id(variant))

        replacements: set[str] = set()
        for table, owner in (
            ("ClassPassiveSkillOverrides.dat", "CharacterToOverrideFor"),
            ("AscendancyPassiveSkillOverrides.dat", "AscendancyToOverrideFor"),
        ):
            if table not in self.specification:
                continue
            for row in self.rr[table]:
                target = _record(_lookup(row, "Override"))
                source = _record(_lookup(row, "SkillToOverride"))
                owner_row = _record(_lookup(row, owner))
                if (
                    source is None
                    or target is None
                    or owner_row is None
                    or not _text(owner_row, "Id")
                ):
                    continue
                if owner == "AscendancyToOverrideFor" and _lookup(owner_row, "Disabled"):
                    continue
                if game_id(source) in anchors:
                    replacements.add(game_id(target))
        if types and "PassiveSkillVariants.dat" in self.specification:
            for row in self.rr["PassiveSkillVariants.dat"]:
                variant = _record(_lookup(row, "Variant"))
                variant_type = _record(_lookup(row, "Type"))
                if (
                    variant is not None
                    and variant_type is not None
                    and game_id(variant_type) in types
                ):
                    replacements.add(game_id(variant))
        return replacements

    def _connections(self, passive: Row, fields: dict[str, object]) -> None:
        graph_id = normalize(_int(passive, "PassiveSkillGraphId"))
        by_id = self._index_for(self.table_name, "PassiveSkillGraphId")
        add_tree_links(fields, graph_id, self._graph_trees, by_id)
        if self.page_issues is not None:
            # A DAT record can outlive its tree. An isolated node with no
            # edges is different from one missing from every client graph.
            if not any(graph_id in nodes for nodes in self._graph_trees.values()) and (
                not _text(passive, "Id") or game_id(passive) not in self._graph_replacements
            ):
                self.page_issues.append("Passive is absent from all available client graphs")
            hidden = self._hidden_nodes.intersection(
                target
                for key, links in fields.items()
                if key.endswith("_connections") and isinstance(links, str)
                for target in links.split(",")
            )
            if hidden:
                self.page_issues.append("Linked to hidden passive " + ", ".join(sorted(hidden)))
            genesis = _lookup(passive, "SkillType") == constants.PASSIVE_SKILL_TYPES.GENESIS
            if genesis and not self._graph_trees.get(GameId("BrequelTree")):
                self.page_issues.append("Missing Genesis tree graph")

    def _grant_text(self, kind: str, amount: int) -> str:
        if not amount or amount <= 0:
            return ""
        key = f"PassiveNodeGrants{kind}Point" + ("" if amount == 1 else "s")
        message = _record(self._index_for("ClientStrings.dat64", "Id").get(key))
        if message is None:
            raise KeyError(key)
        return parser.process_keywords(_text(message, "Text").format(amount))

    def _descriptions(self, stats: Sequence[str], atlas: bool) -> str:
        kind = "atlas" if atlas else "passive_skill"
        base = f"{kind}_stat_descriptions.csd"
        # Variant files include the base but override some of its descriptions.
        if stats and self.specification.poe2_patch:
            variant = f"{kind}_variant_stat_descriptions.csd"
            if any(not self.tc[base].describes(s) and self.tc[variant].describes(s) for s in stats):
                return variant
        return base

    def _stats(self, passive: Row, fields: dict[str, object]) -> str:
        stats, values = self._stat_slots(passive, fields)
        skill = _record(_lookup(passive, "GrantedSkill"))
        skill_name = ""
        if skill is not None:
            base = _record(_lookup(skill, "BaseItemType"))
            if base is not None:
                skill_name = _text(base, "Name")
        parts = (
            f"Grants Skill: [[{skill_name}]]" if skill is not None else "",
            self._grant_text("Passive", _int(passive, "SkillPointsGranted")),
            self._grant_text("Specialisation", _int(passive, "WeaponPointsGranted")),
            self._stat_text(stats, values, self._descriptions(stats, "is_atlas_passive" in fields)),
            self._buffs(passive, fields, len(stats) + 1),
        )
        return "<br>".join(filter(None, parts))

    @override
    def _infobox(self, passive: Row) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        if _lookup(passive, "SkillType") == constants.PASSIVE_SKILL_TYPES.ATLAS:
            fields["is_atlas_passive"] = True
        ascendancy = _record(_lookup(passive, "Ascendancy"))
        if (
            self.page_issues is not None
            and ascendancy is not None
            and not parser.visible_name(_text(ascendancy, "Name"))
        ):
            self.page_issues.append("The passive belongs to an unnamed or disabled ascendancy")
        self._handle_icon(fields, passive)
        fields["stat_text"] = self._stats(passive, fields)
        self._connections(passive, fields)
        return fields


class AlternatePassiveSkillParser(AlternatePassives, BasePassiveSkillParser):
    _exclude_prefixes: tuple[str, ...] = (
        "vaal_",
        "karui_",
        "maraketh_",
        "templar_",
        "eternal_",
    )

    _COPY_KEYS: ClassVar[ColumnMap] = (
        *IDENTITY,
        Column("AlternateTreeVersion", "alternate_tree", _alternate_tree, when=bool),
        Column("RandomMin", "random_stats_min", when=present),
        Column("RandomMax", "random_stats_max", when=present),
    )
