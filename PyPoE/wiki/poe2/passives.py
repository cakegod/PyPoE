import posixpath
import warnings
from functools import cached_property

from PyPoE.game.constants import poe2 as constants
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
from PyPoE.wiki.selection import add_tree_links, index_passive_graph, normalize


class BasePassiveSkillParser(PassiveBuilder, parser.BaseParser):
    _review = True

    def _icon_data(self, path):
        directory, filename = posixpath.split(path)
        try:
            return super()._icon_data(posixpath.join(directory, "4k", filename))
        except FileNotFoundError:
            return super()._icon_data(path)

    def _stat_text(self, stats, values, translation_file: str) -> str:
        lines = self._get_stats(stats, values, translation_file=translation_file)
        return parser.process_keywords("<br>".join(lines))


class PassiveSkillParser(BasePassiveSkillParser):
    table_name = "PassiveSkills.datc64"

    _COPY_KEYS: ColumnMap = (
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
            lambda v: game_id(v["GemEffects"][0]["GrantedEffect"]),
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

    def _build_psg(self, filename: str):
        try:
            return index_passive_graph(self.file_system, filename)
        except OSError:
            # The 1.0.0.1 CDN returns 403 for the league skill-graph bundle.
            # Those graphs only supply extra coordinates, not passive rows.
            if "LeagueSkillGraphs" not in filename:
                raise
            warnings.warn(
                f"Passive graph {filename} is missing from this patch; "
                "rendering the league passives without graph coordinates."
            )
            return {}

    @cached_property
    def _hidden_nodes(self):
        return {
            game_id(row) for row in self.rr[self.table_name] if not parser.visible_name(row["Name"])
        }

    @cached_property
    def _graph_replacements(self) -> set[str]:
        """Variants and overrides reuse a graph position, not its stored edges."""
        anchors = set()
        types = set()
        for row in self.rr[self.table_name]:
            if not parser.visible_name(row["Name"]) or not row["Id"]:
                continue
            if not any(row["PassiveSkillGraphId"] in nodes for nodes in self._skill_trees.values()):
                continue
            anchors.add(game_id(row))
            if variant := row.get("VariantType"):
                types.add(game_id(variant))

        replacements = set()
        for table, owner in (
            ("ClassPassiveSkillOverrides.dat", "CharacterToOverrideFor"),
            ("AscendancyPassiveSkillOverrides.dat", "AscendancyToOverrideFor"),
        ):
            if table not in self.specification:
                continue
            for row in self.rr[table]:
                target, source = row["Override"], row["SkillToOverride"]
                if not source or not target or not row[owner] or not row[owner]["Id"]:
                    continue
                if owner == "AscendancyToOverrideFor" and row[owner]["Disabled"]:
                    continue
                if game_id(source) in anchors:
                    replacements.add(game_id(target))
        if types and "PassiveSkillVariants.dat" in self.specification:
            for row in self.rr["PassiveSkillVariants.dat"]:
                if row["Variant"] and row["Type"] and game_id(row["Type"]) in types:
                    replacements.add(game_id(row["Variant"]))
        return replacements

    @cached_property
    def _complete_trees(self) -> bool:
        rows = self.rr["PassiveSkillTrees.dat64"]
        return (
            bool(self._skill_trees)
            and sum(1 for _ in rows) == len(self._skill_trees)
            and all(self._skill_trees.values())
        )

    def _unplaced(self, passive) -> bool:
        graph_id = normalize(passive["PassiveSkillGraphId"])
        return not any(graph_id in nodes for nodes in self._skill_trees.values()) and (
            not passive["Id"] or game_id(passive) not in self._graph_replacements
        )

    def _local_only(self, passive) -> str:
        # Never sync a retired position: an update would erase historical
        # edges. If any graph failed to load we cannot infer non-membership.
        if self._complete_trees and self._unplaced(passive):
            return "Passive is absent from all client graphs and replacement sets"
        return ""

    def _connections(self, passive, fields) -> None:
        graph_id = normalize(passive["PassiveSkillGraphId"])
        by_id = self._index_for(self.table_name, "PassiveSkillGraphId")
        add_tree_links(fields, graph_id, self._skill_trees, by_id)
        if self.page_issues is not None:
            # A DAT record can outlive its tree. An isolated node with no
            # edges is different from one missing from every client graph.
            if self._unplaced(passive) and not self._complete_trees:
                self.page_issues.append("Passive is absent from all available client graphs")
            hidden = self._hidden_nodes.intersection(
                target
                for key, links in fields.items()
                if key.endswith("_connections")
                for target in links.split(",")
            )
            if hidden:
                self.page_issues.append("Linked to hidden passive " + ", ".join(sorted(hidden)))
            genesis = passive["SkillType"] == constants.PASSIVE_SKILL_TYPES.GENESIS
            if genesis and not self._skill_trees.get("BrequelTree"):
                self.page_issues.append("Missing Genesis tree graph")

    def _grant_text(self, kind: str, amount: int) -> str:
        if not amount or amount <= 0:
            return ""
        key = f"PassiveNodeGrants{kind}Point" + ("" if amount == 1 else "s")
        message = self._index_for("ClientStrings.dat64", "Id")[key]["Text"]
        return parser.process_keywords(message.format(amount))

    def _descriptions(self, stats, atlas: bool) -> str:
        kind = "atlas" if atlas else "passive_skill"
        base = f"{kind}_stat_descriptions.csd"
        # Variant files include the base but override some of its descriptions.
        if stats and self.specification.poe2_patch:
            variant = f"{kind}_variant_stat_descriptions.csd"
            if any(not self.tc[base].describes(s) and self.tc[variant].describes(s) for s in stats):
                return variant
        return base

    def _stats(self, passive, fields) -> str:
        stats, values = self._stat_slots(passive, fields)
        skill = passive["GrantedSkill"]
        parts = (
            f"Grants Skill: [[{skill['BaseItemType']['Name']}]]" if skill else "",
            self._grant_text("Passive", passive["SkillPointsGranted"]),
            self._grant_text("Specialisation", passive["WeaponPointsGranted"]),
            self._stat_text(stats, values, self._descriptions(stats, "is_atlas_passive" in fields)),
            self._buffs(passive, fields, len(stats) + 1),
        )
        return "<br>".join(filter(None, parts))

    def _infobox(self, passive) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        if passive["SkillType"] == constants.PASSIVE_SKILL_TYPES.ATLAS:
            fields["is_atlas_passive"] = True
        if (
            self.page_issues is not None
            and passive["Ascendancy"]
            and not parser.visible_name(passive["Ascendancy"]["Name"])
        ):
            self.page_issues.append("The passive belongs to an unnamed or disabled ascendancy")
        self._handle_icon(fields, passive)
        fields["stat_text"] = self._stats(passive, fields)
        self._connections(passive, fields)
        return fields


class AlternatePassiveSkillParser(AlternatePassives, BasePassiveSkillParser):
    _exclude_prefixes = ("vaal_", "karui_", "maraketh_", "templar_", "eternal_")

    _COPY_KEYS: ColumnMap = (
        *IDENTITY,
        Column("AlternateTreeVersion", "alternate_tree", lambda v: v["ConquerorType"], when=bool),
        Column("RandomMin", "random_stats_min", when=present),
        Column("RandomMax", "random_stats_max", when=present),
    )
