"""Parses out masteries into formats that are useful for the wiki"""

import os.path
import posixpath
import warnings

from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterResult
from PyPoE.wiki.selection import ColumnPattern, TableSelection, select_indexed_rows

__all__ = []


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = ()

    NAME = "Mastery"
    INDENT = 24


class MasteryParser(TableSelection[ExporterResult], parser.BaseParser):
    table_name = "PassiveSkillMasteryGroups.datc64"
    _PASSIVES_FILE_NAME = "PassiveSkills.datc64"

    _COPY_KEYS: ColumnMap = (Column("Id", "id"),)

    def _handle_icon(self, infobox, mastery):
        file_path = mastery["Art"]["InactiveIcon"]
        if not file_path:
            warnings.warn(f"Icon path file not found for {game_id(mastery)}: {infobox['Name']}")
            return

        infobox["icon"] = posixpath.basename(file_path).replace(".dds", "")

        # Extract icons if specified
        if self.parsed_args.store_images:
            icon = self.file_system.get_file(file_path)
            self._write_dds(
                data=icon,
                out_path=os.path.join(self._img_path, "%s mastery icon.dds" % infobox["icon"]),
                parsed_args=self.parsed_args,
            )

    def by_name(self, parsed_args):
        table = self.rr[self._PASSIVES_FILE_NAME]
        passives = select_indexed_rows(table, "Name", parsed_args.name)
        return self.export(parsed_args, self._masteries_from_named_passives(passives))

    def _masteries_from_named_passives(self, passives):
        masteries = {}
        for passive in passives:
            mastery = passive["MasteryGroup"]
            if mastery:
                masteries[game_id(mastery)] = mastery
        return masteries.values()

    def export(self, parsed_args, masteries):
        r = ExporterResult()
        if pattern := ColumnPattern.compile("Id", parsed_args.re_id):
            masteries = [row for row in masteries if pattern.matches(row)]

        if not masteries:
            console(
                "No masteries found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        console("Accessing additional data...")
        self.rr[self._PASSIVES_FILE_NAME].ensure_index("MasteryGroup")
        console("Found %s masteries, processing..." % len(masteries))

        self._image_init(parsed_args)

        for mastery in masteries:
            infobox = {}

            # Copy over simple fields from the .dat64
            infobox.update(project(mastery, self._COPY_KEYS))

            # Name
            passives = self.rr[self._PASSIVES_FILE_NAME].index["MasteryGroup"][mastery]
            infobox["name"] = passives[0]["Name"]

            # Handle icon
            self._handle_icon(infobox, mastery)

            # Parse effects
            effects = list(mastery["MasteryEffects"])
            effect_index = 1
            for effect in effects:
                infobox[f"effect{effect_index}_id"] = game_id(effect)

                stat_ids = []
                values = []
                stat_index = 1
                for stat, value in effect["StatsZip"]:
                    stat_ids.append(game_id(stat))
                    infobox[f"effect{effect_index}_stat{stat_index}_id"] = game_id(stat)
                    values.append(value)
                    infobox[f"effect{effect_index}_stat{stat_index}_value"] = value
                    stat_index = stat_index + 1

                infobox[f"effect{effect_index}_stat_text"] = "<br>".join(
                    self._get_stats(
                        stat_ids, values, translation_file="passive_skill_stat_descriptions.csd"
                    )
                )

                effect_index = effect_index + 1

            cond = WikiCondition(
                data=infobox,
                cmdargs=parsed_args,
            )

            r.add_result(
                text=cond,
                out_file=f"mastery_{infobox['id']}.txt",
                wiki_page=[
                    {
                        "page": "Mastery:" + self._format_wiki_title(game_id(mastery)),
                        "condition": cond,
                    },
                ],
                wiki_message="Mastery updater",
            )

        return r
