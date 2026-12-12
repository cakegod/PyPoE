"""PoE 2 modifier infoboxes."""

from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, name_of, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.page import ExporterResult
from PyPoE.wiki.selection import ModSelection


class ModWikiCondition(parser.WikiCondition):
    NAME = "Mod"


class ModParser(ModSelection[ExporterResult], parser.BaseParser):
    _merge_custom_translations = True

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Families", "mod_groups", joined_ids, when=bool),
        Column("Domain", "domain"),
        Column("GenerationType", "generation_type"),
        Column("Level", "required_level", when=positive),
        Column("Name", "name", when=bool),
        Column("ModType", "mod_type", name_of, when=bool),
        Column("ImplicitTags", "tags", joined_ids, when=bool),
    )

    def export(self, parsed_args, mods):
        pages = ExporterResult()

        if not mods:
            console(
                "No modifiers found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return pages

        console("Found %s mods. Processing..." % len(mods))

        for mod in mods:
            infobox = project(mod, self._COPY_KEYS)

            buff = mod["BuffTemplate"]
            if buff and buff["BuffDefinition"]:
                infobox["granted_buff_id"] = game_id(buff["BuffDefinition"])
                infobox["granted_buff_value"] = buff["AuraRadius"]
            if effects := mod["GrantedEffectsPerLevel"]:
                infobox["granted_skill"] = joined_ids(effect["GrantedEffect"] for effect in effects)

            stats, values = self._read_mod_stats(mod, buff["StatsKey"] if buff else [])
            lines = self._get_stats(stats, values, mod)
            infobox["stat_text"] = parser.process_keywords("<br>".join(lines))
            for slot, (stat, (low, high)) in enumerate(zip(stats, values, strict=False), 1):
                infobox[f"stat{slot}_id"] = stat
                infobox[f"stat{slot}_min"] = low
                infobox[f"stat{slot}_max"] = high

            for slot, tag in enumerate(mod["SpawnWeight_Tags"], 1):
                infobox[f"spawn_weight{slot}_tag"] = game_id(tag)
                infobox[f"spawn_weight{slot}_value"] = mod["SpawnWeight_Values"][slot - 1]

            pages.add_template(
                ModWikiCondition(infobox, parsed_args),
                title="Modifier:" + self._format_wiki_title(game_id(mod)),
                out_file=f"mod_{infobox['id']}.txt",
            )

        return pages
