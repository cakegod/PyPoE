"""https://poe2wiki.net"""

from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, name_of, positive, present, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterResult, TemplateHandler
from PyPoE.wiki.selection import MonsterSelection

__all__ = []


class MonsterWikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        "screenshot_ext",
        "main_page",
        "release_version",
        "removal_version",
    )
    COPY_CONDITIONS = {
        "tags": parser.WikiCondition.tagsets_equal,
        "mod_ids": parser.WikiCondition.tagsets_equal,
        "skill_ids": parser.WikiCondition.tagsets_equal,
    }

    NAME = "Monster"
    ADD_INCLUDE = False
    INDENT = 33


class MonsterCommandHandler(TemplateHandler):
    def __init__(self, sub_parser):
        commands = self.commands(sub_parser, "monster", "Monster exporter (non-lua)")
        self.add_filtered_commands(commands, MonsterParser)


class MonsterParser(MonsterSelection[ExporterResult], parser.BaseParser):
    _files = [
        "MonsterVarieties.datc64",
    ]

    _COPY_KEYS: ColumnMap = (
        Column("Id", "metadata_id"),
        Column("MonsterType", "monster_type_id", game_id),
        Column("Name", "name", when=bool),
        Column("Tags", "tags", joined_ids, when=bool),
        Column("GrantedEffects", "skill_ids", joined_ids, when=bool),
        Column("MonsterCategory", "category", name_of, when=present),
        Column("ObjectSize", "size", when=positive),
        Column("MinimumAttackDistance", "minimum_attack_distance"),
        Column("MaximumAttackDistance", "maximum_attack_distance"),
        Column("ModelSizeMultiplier", "model_size_multiplier", lambda v: v / 100),
        Column("ExperienceMultiplier", "experience_multiplier", lambda v: v / 100),
        Column("DamageMultiplier", "damage_multiplier", lambda v: v / 100),
        Column("LifeMultiplier", "health_multiplier", lambda v: v / 100),
        Column("AttackSpeed", "attack_speed", lambda v: v / 1000, when=positive),
    )

    def export(self, parsed_args, monsters):
        pages = ExporterResult()

        if not monsters:
            console(
                "No monsters found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return pages

        console("Found %s monsters, parsing..." % len(monsters))

        for monster in monsters:
            infobox = project(monster, self._COPY_KEYS)
            metadata_id = game_id(monster)
            pages.add_template(
                MonsterWikiCondition(infobox, parsed_args),
                title="Monster:" + self._format_wiki_title(metadata_id),
                out_file=f"monster_{metadata_id.replace('/', '_')}.txt",
                message="Monster updater",
            )

        return pages
