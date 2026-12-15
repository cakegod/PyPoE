import posixpath
import re
import warnings
from argparse import Namespace
from functools import cached_property
from typing import ClassVar

from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.passive_graph_poe2 import PSGFile
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import (
    Column,
    ColumnMap,
    add_stat_ranges,
    name_of,
    positive,
    present,
    project,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.numeric import validate_range
from PyPoE.wiki.poe2.page_results import ExporterResult
from PyPoE.wiki.selection import PassiveSelection, add_tree_links, index_passive_graph, normalize

__all__ = []


class WikiCondition(parser.WikiCondition):
    NAME = "Passive skill"
    INDENT = 36


# Structural nodes can legitimately have no effect text.
_STRUCTURAL = frozenset(
    """is_icon_only is_jewel_socket is_ascendancy_starting_node is_atlas_starting_node
    is_multiple_choice is_multiple_choice_option is_free""".split()
)


class BasePassiveSkillParser(PassiveSelection[ExporterResult], parser.BaseParser):
    _POE1_PREFIXES: ClassVar[tuple[str, ...]] = ()

    def export(self, parsed_args: Namespace, passives) -> ExporterResult:
        pages = ExporterResult()
        rows = []
        for row in self._apply_filter(parsed_args, passives):
            if not row["Id"] or not row["Name"]:
                pages.skipped.append(
                    (row["Id"] or row["Name"] or "?", "Missing passive ID or name")
                )
            elif parser.visible_name(row["Name"]) and not game_id(row).startswith(
                self._POE1_PREFIXES
            ):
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
            self.page_issues = []
            fields = self._infobox(row)
            for key in ("flavour_text", "reminder_text", "stat_text"):
                if any(marker in str(fields.get(key, "")) for marker in ("[DNT", "[UNUSED")):
                    self.page_issues.append(f"Client marks passive {key} as unfinished or unused")
                    del fields[key]
            if not fields.get("stat_text") and _STRUCTURAL.isdisjoint(fields):
                self.page_issues.append("No passive description in the client")
            pages.add_template(
                WikiCondition(fields, parsed_args),
                title="Passive Skill:" + self._format_wiki_title(passive_id),
                out_file=f"passive_skill_{passive_id}.txt",
                hold=". ".join(self.page_issues),
            )
        return pages

    def _infobox(self, passive) -> dict[str, object]:
        raise NotImplementedError

    def _check_stat_slots(self, passive, count: int) -> None:
        # The values live in fixed columns, separately from the variable-length
        # list of stat links. Never assign a leftover amount to another stat.
        if self.page_issues is None:
            return
        for key in passive.keys():  # noqa: SIM118 - DatRecord iterates values, not columns.
            slot = re.fullmatch(r"Stat(\d+)(?:Value|Min|Max)", key)
            if slot and int(slot[1]) > count and passive[key]:
                self.page_issues.append(f"{key} is {passive[key]} but has no stat ID")

    def _stat_text(self, stats, values, translation_file: str) -> str:
        lines = self._get_stats(stats, values, translation_file=translation_file)
        return parser.process_keywords("<br>".join(lines))

    def _handle_icon(self, infobox: dict[str, object], passive) -> None:
        file_path = passive["Icon_DDSFile"]
        if not file_path:
            if self.page_issues is not None:
                self.page_issues.append("No passive icon in the client")
            return

        directory, filename = posixpath.split(file_path)
        icon = filename.removesuffix(".dds")
        if file_path.startswith("Art/2DArt/SkillIcons/passives/"):
            folder = posixpath.basename(directory)
            if folder != "passives":
                icon += f" ({folder})"
        infobox["icon"] = icon

        if self.parsed_args.store_images:
            try:
                data = self.file_system.get_file(posixpath.join(directory, "4k", filename))
            except FileNotFoundError:
                data = self.file_system.get_file(file_path)
            self._write_dds(
                data, self._img_path / f"{icon} passive skill icon.dds", self.parsed_args
            )


_FLAVOUR = Column(
    "FlavourText", "flavour_text", lambda v: v.replace("\n", "<br>").replace("\r", ""), when=bool
)


class PassiveSkillParser(BasePassiveSkillParser):
    table_name = "PassiveSkills.datc64"

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Name", "name", parser.strip_keywords, when=bool),
        _FLAVOUR,
        # 0.5.5.10 only. The 1.0 PassiveSkills table has no reminder column,
        # and the 1.0 schema drops this map key when the column is absent.
        Column(
            "ReminderStrings",
            "reminder_text",
            lambda v: "<br>".join(x["Text"] for x in v),
            when=bool,
        ),
        Column("AtlasSubTree", "atlas_sub_tree", game_id, when=bool),
        Column("Ascendancy", "ascendancy_class", name_of, when=bool),
        Column(
            "PassiveSkillBuffs",
            "buff_id",
            lambda v: ",".join(game_id(x["BuffDefinitionsKey"]) for x in v),
            when=bool,
        ),
        Column("SkillPointsGranted", "skill_points", when=positive),
        Column("WeaponPointsGranted", "weapon_points_granted", when=positive),
        Column(
            "GrantedSkill",
            "granted_skill",
            lambda v: game_id(v["GemEffects"][0]["GrantedEffect"]),
            when=bool,
        ),
        Column("IsRootOfAtlasTree", "is_atlas_starting_node", when=bool),
        Column("IsAscendancyStartingNode", "is_ascendancy_starting_node", when=bool),
        Column("IsKeystone", "is_keystone", when=bool),
        Column("IsNotable", "is_notable", when=bool),
        Column("IsAttribute", "is_attribute", when=bool),
        Column("IsMultipleChoice", "is_multiple_choice", when=bool),
        Column("IsMultipleChoiceOption", "is_multiple_choice_option", when=bool),
        Column("IsJustIcon", "is_icon_only", when=bool),
        Column("IsJewelSocket", "is_jewel_socket", when=bool),
        Column("IsFree", "is_free", when=bool),
    )

    def _build_psg(self, psg_filename: str):
        try:
            return index_passive_graph(self.file_system, psg_filename, PSGFile)
        except OSError:
            # The 1.0.0.1 CDN returns 403 for the league skill-graph bundle.
            # Those graphs only supply extra coordinates, not passive rows.
            if "LeagueSkillGraphs" not in psg_filename:
                raise
            warnings.warn(
                f"Passive graph {psg_filename} is missing from this patch; "
                "rendering the league passives without graph coordinates."
            )
            return {}

    @cached_property
    def _skill_trees(self):
        return {
            game_id(row): self._build_psg(row["PassiveSkillGraph"] + ".psg")
            for row in self.rr["PassiveSkillTrees.dat64"]
        }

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
            if "VariantType" in row.keys() and row["VariantType"]:  # noqa: SIM118
                types.add(game_id(row["VariantType"]))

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

    def _connections(self, passive, fields) -> None:
        graph_id = normalize(passive["PassiveSkillGraphId"])
        by_id = self._index_for(self.table_name, "PassiveSkillGraphId")
        add_tree_links(fields, graph_id, self._skill_trees, by_id)
        if self.page_issues is not None:
            # A DAT record can outlive its tree. An isolated node with no
            # edges is different from one missing from every client graph.
            if not any(graph_id in nodes for nodes in self._skill_trees.values()) and (
                not passive["Id"] or game_id(passive) not in self._graph_replacements
            ):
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

    def _buffs(self, passive, fields, slot: int) -> str:
        text = ""
        for buff in passive["PassiveSkillBuffs"]:
            stats = [game_id(stat) for stat in buff["BuffDefinition"]["Stats"]]
            values = buff["Buff_StatValues"]
            for stat, value in zip(stats, values, strict=True):
                fields[f"stat{slot}_id"] = stat
                fields[f"stat{slot}_value"] = value
                slot += 1
            line = self._stat_text(stats, values, "passive_skill_aura_stat_descriptions.csd")
            if buff["AuraRadius"]:
                radius = buff["AuraRadius"] / 10
                line = re.sub(r"\[\[Nearby\|?([^]]*)]]", rf"{{{{Radius|\1|{radius}m}}}}", line)
            text = f"{text}<br>{line}" if text else line
        return text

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
        stats, values = [], []
        # A linked zero is a real slot. Buffs follow all linked slots.
        self._check_stat_slots(passive, len(passive["Stats"]))
        for slot, stat in enumerate(passive["Stats"], 1):
            value = passive[f"Stat{slot}Value"]
            stat_id = game_id(stat)
            fields[f"stat{slot}_id"] = stat_id
            fields[f"stat{slot}_value"] = value
            stats.append(stat_id)
            values.append(value)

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


class AlternatePassiveSkillParser(BasePassiveSkillParser):
    table_name = "AlternatePassiveSkills.datc64"
    _POE1_PREFIXES = ("vaal_", "karui_", "maraketh_", "templar_", "eternal_")

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Name", "name", when=bool),
        _FLAVOUR,
        Column("AlternateTreeVersion", "alternate_tree", lambda v: v["ConquerorType"], when=bool),
        Column("RandomMin", "random_stats_min", when=present),
        Column("RandomMax", "random_stats_max", when=present),
    )

    def _infobox(self, passive) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        if self.page_issues is not None:
            try:
                if "random_stats_min" not in fields:
                    raise ValueError("Incomplete random_stats range")
                validate_range({k: str(v) for k, v in fields.items()}, "random_stats")
            except ValueError as exc:
                self.page_issues.append(str(exc))
        for size in passive["PassiveType"]:
            if size == constants.PASSIVE_SKILL_SIZES.KEYSTONE:
                fields["is_keystone"] = True
            elif size == constants.PASSIVE_SKILL_SIZES.NOTABLE:
                fields["is_notable"] = True
        self._handle_icon(fields, passive)

        stats = [game_id(stat) for stat in passive["StatsKeys"]]
        self._check_stat_slots(passive, len(stats))
        values = [
            (passive[f"Stat{i}Min"], passive[f"Stat{i}Max"]) for i in range(1, len(stats) + 1)
        ]
        add_stat_ranges(fields, stats, values)
        text = self._stat_text(stats, values, "passive_skill_stat_descriptions.csd")
        if text:
            fields["stat_text"] = text
        return fields
