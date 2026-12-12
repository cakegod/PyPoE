import posixpath
import re
import warnings
from argparse import Namespace
from functools import cached_property
from typing import ClassVar

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.passive_graph_poe2 import PSGFile
from PyPoE.wiki.columns import Column, ColumnMap, name_of, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.selection import PassiveSelection, index_passive_graph, normalize

__all__ = []


class WikiCondition(parser.WikiCondition):
    COPY_KEYS: ClassVar[tuple[str, ...]] = ("is_in_game",)

    NAME = "Passive skill"
    ADD_INCLUDE = False
    INDENT = 36


class PassiveSkillCommandHandler(ExporterHandler):
    def __init__(self, sub_parser, *args, **kwargs):
        super().__init__(self, sub_parser, *args, **kwargs)
        self.parser = sub_parser.add_parser(
            "passive",
            help="Passive skill exporter",
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        passive_sub = self.parser.add_subparsers()

        # Passives
        parser = passive_sub.add_parser("passive", help="Export passive skills")
        parser.set_defaults(func=lambda args: parser.print_help())
        sub = parser.add_subparsers()
        self.add_default_subparser_filters(sub, cls=PassiveSkillParser)

        # Alternate Passives
        parser = passive_sub.add_parser("alternate", help="Export alternate passive skills")
        parser.set_defaults(func=lambda args: parser.print_help())
        sub = parser.add_subparsers()
        self.add_default_subparser_filters(sub, cls=AlternatePassiveSkillParser)

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])
        self.add_image_arguments(kwargs["parser"])
        kwargs["parser"].add_argument(
            "-ft-id",
            "--filter-id",
            "--filter-metadata-id",
            help="Regular expression on the id",
            type=str,
            dest="re_id",
        )


class BasePassiveSkillParser(PassiveSelection[ExporterResult], parser.BaseParser):
    _MESSAGE: ClassVar[str]
    _POE1_PREFIXES: ClassVar[tuple[str, ...]] = ()

    def export(self, parsed_args: Namespace, passives) -> ExporterResult:
        pages = ExporterResult()
        rows = [
            row
            for row in self._apply_filter(parsed_args, passives)
            if row["Name"] and not row["Name"].startswith(("[DNT", "[UNUSED"))
        ]
        if self._POE1_PREFIXES:
            rows = [
                r for r in rows if game_id(r) and not game_id(r).startswith(self._POE1_PREFIXES)
            ]
        if not rows:
            console("No passives found for the specified parameters. Quitting.", msg=Msg.warning)
            return pages

        console(f"Found {len(rows)} passives, processing...")
        self._image_init(parsed_args)
        increment = max(len(rows) // 100, 1)
        for number, row in enumerate(rows, 1):
            passive_id = game_id(row)
            if number % 100 == 0 or number % increment == 0:
                console(f"Processing passive {passive_id} at {number}")
            pages.add_template(
                WikiCondition(self._infobox(row), parsed_args),
                title="Passive Skill:" + self._format_wiki_title(passive_id),
                out_file=f"passive_skill_{passive_id}.txt",
                message=self._MESSAGE,
            )
        return pages

    def _infobox(self, passive) -> dict[str, object]:
        raise NotImplementedError

    def _stat_text(self, stats, values, translation_file: str) -> str:
        lines = self._get_stats(stats, values, translation_file=translation_file)
        return parser.process_keywords("<br>".join(lines))

    def _handle_icon(self, infobox: dict[str, object], passive) -> None:
        file_path = passive["Icon_DDSFile"]
        if not file_path:
            warnings.warn(f"Icon path file not found for {game_id(passive)}: {passive['Name']}")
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
    _PASSIVES_FILE_NAME = "PassiveSkills.datc64"
    _files = [_PASSIVES_FILE_NAME]
    _MESSAGE = "Passive skill updater"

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

    def _connections(self, passive, fields) -> None:
        graph_id = normalize(passive["PassiveSkillGraphId"])
        by_id = self._index_for(self._PASSIVES_FILE_NAME, "PassiveSkillGraphId")
        number = 0
        for tree, nodes in self._skill_trees.items():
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
            for stat, value in zip(stats, values, strict=False):
                fields[f"stat{slot}_id"] = stat
                fields[f"stat{slot}_value"] = value
                slot += 1
            line = self._stat_text(stats, values, "passive_skill_aura_stat_descriptions.csd")
            if buff["AuraRadius"]:
                radius = buff["AuraRadius"] / 10
                line = re.sub(r"\[\[Nearby\|?([^]]*)]]", rf"{{{{Radius|\1|{radius}m}}}}", line)
            text = f"{text}<br>{line}" if text else line
        return text

    def _stats(self, passive, fields) -> str:
        stats, values = [], []
        buff_slot = 1
        # Keep the seven client slots. Buffs may reuse a final zero slot.
        for slot, stat in enumerate(passive["Stats"][:7], 1):
            value = passive[f"Stat{slot}Value"]
            buff_slot = slot
            if value == 0:
                continue
            stat_id = game_id(stat)
            fields[f"stat{slot}_id"] = stat_id
            fields[f"stat{slot}_value"] = value
            stats.append(stat_id)
            values.append(value)
            buff_slot += 1

        skill = passive["GrantedSkill"]
        parts = (
            f"Grants Skill: [[{skill['BaseItemType']['Name']}]]" if skill else "",
            self._grant_text("Passive", passive["SkillPointsGranted"]),
            self._grant_text("Specialisation", passive["WeaponPointsGranted"]),
            self._stat_text(stats, values, get_translation_file(game_id(passive))),
            self._buffs(passive, fields, buff_slot),
        )
        return "<br>".join(filter(None, parts))

    def _infobox(self, passive) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        if passive["SkillType"] == constants.PASSIVE_SKILL_TYPES.ATLAS:
            fields["is_atlas_passive"] = True
        self._handle_icon(fields, passive)
        fields["stat_text"] = self._stats(passive, fields)
        self._connections(passive, fields)
        return fields


class AlternatePassiveSkillParser(BasePassiveSkillParser):
    _PASSIVES_FILE_NAME = "AlternatePassiveSkills.datc64"
    _files = [_PASSIVES_FILE_NAME]
    _MESSAGE = "Alternate passive skill updater"
    _POE1_PREFIXES = ("vaal_", "karui_", "maraketh_", "templar_", "eternal_")

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Name", "name", when=bool),
        _FLAVOUR,
        Column("AlternateTreeVersion", "alternate_tree", lambda v: v["ConquerorType"], when=bool),
        Column("RandomMin", "random_stats_min", when=positive),
        Column("RandomMax", "random_stats_max", when=positive),
    )

    def _infobox(self, passive) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        for size in passive["PassiveType"]:
            if size == constants.PASSIVE_SKILL_SIZES.KEYSTONE:
                fields["is_keystone"] = True
            elif size == constants.PASSIVE_SKILL_SIZES.NOTABLE:
                fields["is_notable"] = True
        self._handle_icon(fields, passive)

        stats, values = [], []
        for slot, stat in enumerate(passive["StatsKeys"][:4], 1):
            stat_id = game_id(stat)
            low, high = passive[f"Stat{slot}Min"], passive[f"Stat{slot}Max"]
            fields[f"stat{slot}_id"] = stat_id
            fields[f"stat{slot}_min"] = low
            fields[f"stat{slot}_max"] = high
            stats.append(stat_id)
            values.append((low, high))
        text = self._stat_text(stats, values, get_translation_file(game_id(passive)))
        if text:
            fields["stat_text"] = text
        return fields


def get_translation_file(passive_id: str) -> str:
    if passive_id.lower().startswith("atlas"):
        return "atlas_stat_descriptions.csd"
    return "passive_skill_stat_descriptions.csd"
