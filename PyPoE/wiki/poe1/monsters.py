"""https://poewiki.net"""

from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import Column, joined_ids, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.selection import MonsterSelection

__all__ = []


class MonsterWikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        "main_page",
        "release_version",
        "screenshot_ext",
    )
    COPY_CONDITIONS = {
        "tags": parser.WikiCondition.tagsets_equal,
        "mod_ids": parser.WikiCondition.tagsets_equal,
        "skill_ids": parser.WikiCondition.tagsets_equal,
    }

    NAME = "Monster"
    ADD_INCLUDE = False
    INDENT = 33


class MonsterCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser(
            "monster",
            help="Monster exporter (non-lua)",
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())

        sub = self.parser.add_subparsers()

        # By id
        a_id = sub.add_parser("id", help="Extract monsters by their metadata id.")
        self.add_default_parsers(
            parser=a_id,
            cls=MonsterParser,
            func=MonsterParser.by_id,
        )
        a_id.add_argument(
            "monster_id",
            help="Monster id",
            nargs="+",
        )

        # by name
        a_name = sub.add_parser("name", help="Extract areas by their name.")
        self.add_default_parsers(
            parser=a_name,
            cls=MonsterParser,
            func=MonsterParser.by_name,
        )
        a_name.add_argument(
            "monster_name",
            help="Visible name of the area (localized), can be specified multiple times.",
            nargs="+",
        )

        # by row ID
        a_rid = sub.add_parser("rowid", help="Extract monsters by rowid.")
        self.add_default_parsers(
            parser=a_rid,
            cls=MonsterParser,
            func=MonsterParser.by_rowid,
        )
        a_rid.add_argument(
            "start",
            help="Starting index",
            nargs="?",
            type=int,
            default=0,
        )
        a_rid.add_argument(
            "end",
            nargs="?",
            help="Ending index",
            type=int,
        )

        # filtering
        a_filter = sub.add_parser("filter", help="Extract monsters using filters.")
        self.add_default_parsers(
            parser=a_filter,
            cls=MonsterParser,
            func=MonsterParser.by_filter,
        )

        a_filter.add_argument(
            "-ft-id",
            "--filter-id",
            "--filter-metadata-id",
            help="Regular expression on the id",
            type=str,
            dest="re_id",
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        parser = kwargs["parser"]
        self.add_format_argument(parser)


class MonsterParser(MonsterSelection[ExporterResult], parser.BaseParser):
    _files = [
        "MonsterVarieties.datc64",
    ]

    _COPY_KEYS = (
        Column("Id", "metadata_id"),
        Column("MonsterTypesKey", "monster_type_id", game_id),
        Column("ModsKeys", "mod_ids", joined_ids),
        Column("Part1_ModsKeys", "part1_mod_ids", joined_ids),
        Column("Part2_ModsKeys", "part2_mod_ids", joined_ids),
        Column("Endgame_ModsKeys", "endgame_mod_ids", joined_ids),
        Column("TagsKeys", "tags", joined_ids),
        Column("GrantedEffectsKeys", "skill_ids", joined_ids),
        Column("Name", "name"),
        Column("ObjectSize", "size"),
        Column("MinimumAttackDistance", "minimum_attack_distance"),
        Column("MaximumAttackDistance", "maximum_attack_distance"),
        Column("ModelSizeMultiplier", "model_size_multiplier", lambda v: v / 100),
        Column("ExperienceMultiplier", "experience_multiplier", lambda v: v / 100),
        Column("DamageMultiplier", "damage_multiplier", lambda v: v / 100),
        Column("LifeMultiplier", "health_multiplier", lambda v: v / 100),
        Column("AttackSpeed", "attack_speed", lambda v: v / 1000),
    )

    def export(self, parsed_args, monsters):
        r = ExporterResult()

        if not monsters:
            console(
                "No monsters found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        console("Found %s monsters, parsing..." % len(monsters))

        console("Accessing additional data...")

        for monster in monsters:
            metadata_id = game_id(monster)
            data = {k: v for k, v in project(monster, self._COPY_KEYS, required=True).items() if v}

            cond = MonsterWikiCondition(
                data=data,
                cmdargs=parsed_args,
            )

            r.add_result(
                text=cond,
                out_file="monster_%s.txt" % metadata_id.replace("/", "_"),
                wiki_page=[
                    {
                        "page": "Monster:" + self._format_wiki_title(metadata_id),
                        "condition": cond,
                    },
                ],
                wiki_message="Monster updater",
            )

        return r
