import os.path
import posixpath
import re
import warnings

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.passive_graph import PSGFile
from PyPoE.wiki.columns import Column, ColumnMap, add_stat_ranges, name_of, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterResult
from PyPoE.wiki.selection import PassiveSelection, index_passive_graph
from PyPoE.wiki.selection import normalize as normalize

__all__ = []


_PASSIVE_COLUMNS: ColumnMap = (
    Column("Id", "id"),
    Column("Name", "name", when=bool),
    Column(
        "FlavourText",
        "flavour_text",
        lambda v: v.replace("\n", "<br>").replace("\r", ""),
        when=bool,
    ),
)


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = ()

    NAME = "Passive skill"
    INDENT = 28


class BasePassiveSkillParser(PassiveSelection[ExporterResult], parser.BaseParser):
    _MAX_STAT_ID: int

    def _stat_slots(self, passive, column):
        for index in range(self._MAX_STAT_ID):
            try:
                stat = passive[column][index]
            except IndexError:
                break
            yield index + 1, game_id(stat)

    def _handle_icon(self, infobox, passive):
        file_path = passive["Icon_DDSFile"]
        if not file_path:
            warnings.warn(f"Icon path file not found for {game_id(passive)}: {passive['Name']}")
            return

        infobox["icon"] = posixpath.basename(file_path).replace(".dds", "")
        if file_path.startswith("Art/2DArt/SkillIcons/passives/"):
            parts = file_path.split("/")
            if parts[-2] != "passives":
                infobox["icon"] = "%s (%s)" % (infobox["icon"], parts[-2])

        # Extract icons if specified
        if self.parsed_args.store_images:
            icon = self.file_system.get_file(file_path)
            self._write_dds(
                data=icon,
                out_path=os.path.join(
                    self._img_path, "%s passive skill icon.dds" % infobox["icon"]
                ),
                parsed_args=self.parsed_args,
            )


class PassiveSkillParser(BasePassiveSkillParser):
    table_name = "PassiveSkills.datc64"
    _MAX_STAT_ID = 5

    _COPY_KEYS: ColumnMap = (
        *_PASSIVE_COLUMNS,
        Column(
            "ReminderStrings",
            "reminder_text",
            lambda v: "<br>".join([x["Text"] for x in v]),
            when=bool,
        ),
        Column(
            "PassiveSkillBuffs",
            "buff_id",
            lambda v: ",".join([game_id(x["BuffDefinitionsKey"]) for x in v]),
            when=bool,
        ),
        Column("SkillPointsGranted", "skill_points", when=positive),
        Column("AscendancyKey", "ascendancy_class", name_of, when=bool),
        Column("IsKeystone", "is_keystone", when=bool),
        Column("IsNotable", "is_notable", when=bool),
        Column("IsMultipleChoiceOption", "is_multiple_choice_option", when=bool),
        Column("IsMultipleChoice", "is_multiple_choice", when=bool),
        Column("IsJustIcon", "is_icon_only", when=bool),
        Column("IsJewelSocket", "is_jewel_socket", when=bool),
        Column("IsAscendancyStartingNode", "is_ascendancy_starting_node", when=bool),
        Column("IsAnointmentOnly", "is_anointment_only", when=bool),
        # Used for cluster jewel nodes and bloodline ascendancy nodes
        Column("IsExpansion", "is_expansion", when=bool),
        Column("MasteryGroup", "mastery", game_id, when=bool),
        Column("HasHardmodeAlternate", "has_ruthless_alternate", when=bool),
        Column("NameHardmode", "name_ruthless", when=bool),
        Column("SkillPointsGrantedHardmode", "skill_points_ruthless", when=positive),
        Column("IsAtlasWormhole", "is_atlas_wormhole", when=bool),
        Column("DescendancyKey", "descendancy_class", name_of, when=bool),
        Column("BrequelSubTree", "genesis_branch", game_id, when=bool),
        Column("IsBrequelStartingNode", "is_genesis_starting_node", when=bool),
        Column("IsBrequelWomb", "is_genesis_womb", when=bool),
    )

    def _write_stats(self, passive, fields):
        for prefix, suffix, buffs in (
            ("", "", "PassiveSkillBuffs"),
            ("ruthless_", "Hardmode", "BuffsHardmode"),
        ):
            stat_ids, values = [], []
            for slot, stat_id in self._stat_slots(passive, f"Stats{suffix}"):
                value = passive[f"Stat{slot}Value{suffix}"]
                stat_ids.append(stat_id)
                values.append(value)
                fields[f"{prefix}stat{slot}_id"] = stat_id
                fields[f"{prefix}stat{slot}_value"] = value

            text_key = f"{prefix}stat_text"
            fields[text_key] = "<br>".join(
                self._get_stats(
                    stat_ids, values, translation_file=get_translation_file(game_id(passive))
                )
            )

            # Buffs continue after the last client slot, including zero-valued stats.
            slot = len(stat_ids)
            for buff in passive[buffs]:
                definition = buff["BuffDefinitionsKey"]
                binary = definition["Binary_StatsKeys"]
                stat_ids = [game_id(stat) for stat in binary or definition["StatsKeys"]]
                values = [1] * len(stat_ids) if binary else buff["Buff_StatValues"]
                for stat_id, value in zip(stat_ids, values, strict=False):
                    slot += 1
                    fields[f"{prefix}stat{slot}_id"] = stat_id
                    fields[f"{prefix}stat{slot}_value"] = value

                line = "<br>".join(
                    self._get_stats(
                        stat_ids,
                        values,
                        translation_file="passive_skill_aura_stat_descriptions.csd",
                    )
                )
                if buff["AuraRadius"]:
                    radius = buff["AuraRadius"] / 10
                    line = re.sub(r"\[\[Nearby\|?([^]]*)]]", rf"{{{{Radius|\1|{radius}m}}}}", line)
                previous = fields[text_key]
                fields[text_key] = f"{previous}<br>{line}" if previous else line
            if not fields[text_key]:
                del fields[text_key]

    def export(self, parsed_args, passives):
        r = ExporterResult()

        passives = self._apply_filter(parsed_args, passives)

        console("Removing disabled passives...")
        passives = [
            p for p in passives if p["Name"] and not p["Name"].startswith(("[DNT", "[UNUSED"))
        ]
        console("Removing Royale passives...")
        passives = [p for p in passives if not game_id(p).startswith("royale")]
        console("Removing proxy nodes...")
        passives = [p for p in passives if not p["IsProxyPassive"]]
        console("%s passives left for processing." % len(passives))

        if not passives:
            console(
                "No passives found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        console("Accessing additional data...")
        skill_trees = {
            game_id(row): index_passive_graph(
                self.file_system, row["PassiveSkillGraph"] + ".psg", PSGFile
            )
            for row in self.rr["PassiveSkillTrees.dat64"]
        }
        self.rr[self.table_name].ensure_index("PassiveSkillGraphId")
        console("Found %s passives, processing..." % len(passives))

        self._image_init(parsed_args)

        for rowid, passive in enumerate(passives, start=1):
            infobox = {}

            # Print out the row number every 100 rows, and every 1/100th of completion,
            # with a minimum increment of 1
            print_increment = max(len(passives) // 100, 1)
            if (rowid % 100 == 0) or (rowid % print_increment == 0):
                console(f"Processing passive {game_id(passive)} at {rowid}")

            # Copy over simple fields from the .dat64
            infobox.update(project(passive, self._COPY_KEYS))

            # Flag if it's a special type of passive skill
            skill_type = passive["SkillType"]
            if skill_type == constants.PASSIVE_SKILL_TYPES.ATLAS:
                infobox["is_atlas_passive"] = True
            elif skill_type == constants.PASSIVE_SKILL_TYPES.GENESIS:
                infobox["is_genesis_passive"] = True

            # Handle icon
            self._handle_icon(infobox, passive)

            self._write_stats(passive, infobox)

            # Handle connections
            tree_count = 0
            for tree, node_index in skill_trees.items():
                node = node_index.get(normalize(passive["PassiveSkillGraphId"]))
                if node and node.connections:
                    tree_count = tree_count + 1
                    infobox["tree%s_id" % tree_count] = tree
                    infobox["tree%s_connections" % tree_count] = ",".join(
                        [
                            game_id(
                                self.rr[self.table_name].index["PassiveSkillGraphId"][
                                    normalize(psg_id)
                                ]
                            )
                            for psg_id in node.connections
                        ]
                    )
            if infobox.get("tree1_connections"):
                infobox["connections"] = infobox["tree1_connections"]

            r.add_template(
                WikiCondition(infobox, parsed_args),
                out_file="passive_skill_%s.txt" % infobox["id"],
                titles=["Passive Skill:" + self._format_wiki_title(game_id(passive))],
                wiki_message="Passive skill updater",
            )

        return r


class AlternatePassiveSkillParser(BasePassiveSkillParser):
    table_name = "AlternatePassiveSkills.datc64"
    _MAX_STAT_ID = 2

    _COPY_KEYS: ColumnMap = (
        *_PASSIVE_COLUMNS,
        Column("AlternateTreeVersionsKey", "alternate_tree", game_id, when=bool),
        Column("RandomMin", "random_stats_min", when=positive),
        Column("RandomMax", "random_stats_max", when=positive),
    )

    def export(self, parsed_args, passives):
        r = ExporterResult()

        passives = self._apply_filter(parsed_args, passives)

        if not passives:
            console(
                "No passives found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        console("Found %s passives, processing..." % len(passives))

        self._image_init(parsed_args)

        for passive in passives:
            infobox = {}

            # Copy over simple fields from the .dat64
            infobox.update(project(passive, self._COPY_KEYS))

            # Set passive type flags
            for size in passive["PassiveType"]:
                if size == constants.PASSIVE_SKILL_SIZES.KEYSTONE:
                    infobox["is_keystone"] = True
                elif size == constants.PASSIVE_SKILL_SIZES.NOTABLE:
                    infobox["is_notable"] = True

            # Handle icon
            self._handle_icon(infobox, passive)

            stat_ids, values = [], []
            for slot, stat_id in self._stat_slots(passive, "StatsKeys"):
                stat_ids.append(stat_id)
                values.append((passive[f"Stat{slot}Min"], passive[f"Stat{slot}Max"]))
            add_stat_ranges(infobox, stat_ids, values)
            text = "<br>".join(
                self._get_stats(
                    stat_ids, values, translation_file=get_translation_file(game_id(passive))
                )
            )
            if text:
                infobox["stat_text"] = text

            r.add_template(
                WikiCondition(infobox, parsed_args),
                out_file="passive_skill_%s.txt" % infobox["id"],
                titles=["Passive Skill:" + self._format_wiki_title(game_id(passive))],
                wiki_message="Alternate passive skill updater",
            )

        return r


def get_translation_file(passive_id: str):
    """
    Determines which translation file should be used based on the passive skill ID.

    Parameters
    ----------
    passive_id: the Id of the passive skill
    """
    if passive_id.startswith("atlas"):
        return "atlas_stat_descriptions.csd"
    else:
        return "passive_skill_stat_descriptions.csd"
