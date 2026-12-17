"""Parses out masteries into formats that are useful for the wiki"""

import posixpath
import warnings

from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.passives import add_stat_slots
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.selection import TableSelection, filter_ids, select_indexed_rows

__all__ = []


class MasteryParser(TableSelection, parser.BaseParser):
    table_name = "PassiveSkillMasteryGroups.datc64"
    _PASSIVES_FILE_NAME = "PassiveSkills.datc64"

    def _handle_icon(self, infobox, mastery):
        art = mastery["Art"]
        if not art or not (file_path := art["InactiveIcon"]):
            warnings.warn(f"Missing mastery icon for {infobox['id']} ({infobox['name']})")
            return

        infobox["icon"] = icon = posixpath.basename(file_path).removesuffix(".dds")
        if self.parsed_args.store_images:
            self._write_dds(
                self.file_system.get_file(file_path),
                self._img_path / f"{icon} mastery icon.dds",
                self.parsed_args,
            )

    def by_name(self, parsed_args):
        table = self.rr[self._PASSIVES_FILE_NAME]
        passives = select_indexed_rows(table, "Name", parsed_args.name)
        groups = {game_id(group): group for row in passives if (group := row["MasteryGroup"])}
        return self.export(parsed_args, groups.values())

    def export(self, parsed_args, masteries):
        r = ExporterResult()
        if parsed_args.re_id:
            masteries = list(filter_ids(masteries, parsed_args.re_id))

        if not masteries:
            console(
                "No masteries found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        by_group = self._index_for(self._PASSIVES_FILE_NAME, "MasteryGroup")
        console("Found %s masteries, processing..." % len(masteries))

        self.parsed_args = parsed_args
        self._image_init(parsed_args)

        for mastery in masteries:
            key = game_id(mastery)
            if not (passives := by_group.get(mastery)):
                r.skipped.append((key, "No linked passive skill"))
                continue
            infobox = {"id": key, "name": passives[0]["Name"]}
            self._handle_icon(infobox, mastery)

            for index, effect in enumerate(mastery["MasteryEffects"], 1):
                prefix = f"effect{index}_"
                infobox[prefix + "id"] = game_id(effect)
                stats, values = add_stat_slots(effect, infobox, effect["Stats"], prefix)
                infobox[prefix + "stat_text"] = "<br>".join(
                    self._get_stats(
                        stats, values, translation_file="passive_skill_stat_descriptions.csd"
                    )
                )

            Record("mastery", key, infobox).emit(r, self.schema, parsed_args)

        return r
