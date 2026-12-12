"""PoE 2 modifier infoboxes."""

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe2 as constants
from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, name_of, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.selection import ColumnPattern, ModSelection

__all__ = ["ModParser", "ModsHandler"]


class ModWikiCondition(parser.WikiCondition):
    COPY_KEYS = ("tier_text",)
    COPY_CONDITIONS = {
        "tags": parser.WikiCondition.tagsets_equal,
    }

    NAME = "Mod"


class ModsHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser("mods", help="Export mods data")
        self.parser.set_defaults(func=lambda args: self.parser.print_help())

        mods_sub = self.parser.add_subparsers()
        self.add_default_subparser_filters(
            sub_parser=mods_sub,
            cls=ModParser,
        )

        # Filtering
        parser = mods_sub.add_parser("filter", help="Extract mods using filters")
        self.add_default_parsers(
            parser=parser,
            cls=ModParser,
            func=ModParser.by_filter,
        )

        parser.add_argument(
            "-ft-id",
            "--filter-id",
            "--filter-metadata-id",
            help="Filter mod IDs using a regular expression",
            type=str,
            dest="re_id",
        )

        parser.add_argument(
            "--domain",
            dest="domain",
            help="Filter by mod domain",
            choices=[k.name for k in constants.MOD_DOMAIN],
        )

        parser.add_argument(
            "--generation-type",
            dest="generation_type",
            help="Filter by mod generation type",
            choices=[k.name for k in constants.MOD_GENERATION_TYPE],
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])


class ModParser(ModSelection[ExporterResult], parser.BaseParser):
    _MODS_FILE_NAME = "Mods.datc64"
    _files = [_MODS_FILE_NAME, "Stats.datc64"]
    _translations = ["map_stat_descriptions.csd"]
    _TC_KWARGS = {"merge_with_custom_file": True}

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

    def by_filter(self, parsed_args):
        pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        domain = constants.MOD_DOMAIN[parsed_args.domain] if parsed_args.domain else None
        generation = (
            constants.MOD_GENERATION_TYPE[parsed_args.generation_type]
            if parsed_args.generation_type
            else None
        )
        mods = [
            mod
            for mod in self.rr[self.table_name]
            if (pattern is None or pattern.matches(mod))
            and (domain is None or mod["Domain"] == domain)
            and (generation is None or mod["GenerationType"] == generation)
        ]
        return self._export(parsed_args, mods)

    def _export(self, parsed_args, mods):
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
                message="Mod updater",
            )

        return pages
