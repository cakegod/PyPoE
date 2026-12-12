"""
Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/wiki/parsers/monster.py                       |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

https://poewiki.net

Agreement
===============================================================================

See PyPoE/LICENSE

Documentation
===============================================================================
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import re
from functools import partialmethod

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.wiki import parser
from PyPoE.cli.exporter.wiki.handler import ExporterHandler
from PyPoE.cli.exporter.wiki_common.catalog import MONSTER
from PyPoE.cli.exporter.wiki_common.columns import Column, id_of, joined_ids, project

# Self
from PyPoE.cli.exporter.wiki_common.model import Export
from PyPoE.cli.exporter.wiki_common.templates import WikiTemplate

# =============================================================================
# Globals
# =============================================================================

__all__ = []

# =============================================================================
# Classes
# =============================================================================


class MonsterTemplate(WikiTemplate):
    COPY_KEYS = (
        "main_page",
        "release_version",
        "screenshot_ext",
    )
    COPY_CONDITIONS = {
        "tags": WikiTemplate.tagsets_equal,
        "mod_ids": WikiTemplate.tagsets_equal,
        "skill_ids": WikiTemplate.tagsets_equal,
    }

    NAME = "Monster"
    ADD_INCLUDE = False
    INDENT = 33


class MonsterCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        MONSTER.register(self, sub_parser, MonsterParser)


class MonsterParser(parser.BaseParser):
    _files = [
        "MonsterVarieties.datc64",
    ]

    _area_column_index_filter = partialmethod(
        parser.BaseParser._column_index_filter,
        dat_file_name="MonsterVarieties.datc64",
        error_msg="Several monsters have not been found:\n%s",
    )

    _COPY_KEYS = (
        Column("Id", "metadata_id"),
        Column("MonsterTypesKey", "monster_type_id", id_of),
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

    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr["MonsterVarieties.dat64"][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Id", arg_list=parsed_args.monster_id),
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Name", arg_list=parsed_args.monster_name),
        )

    def by_filter(self, parsed_args):
        re_id = re.compile(parsed_args.re_id) if parsed_args.re_id else None

        out = []
        for row in self.rr["MonsterVarieties.dat64"]:
            if re_id:
                if not re_id.match(row["Id"]):
                    continue
            out.append(row)

        return self.export(parsed_args, out)

    def export(self, parsed_args, monsters):
        r: list[Export] = []

        if not monsters:
            console(
                "No monsters found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        console("Found %s monsters, parsing..." % len(monsters))

        console("Accessing additional data...")

        for monster in monsters:
            data = {k: v for k, v in project(monster, self._COPY_KEYS).items() if v}

            r.append(
                Export(
                    page="Monster:" + self._format_wiki_title(data["metadata_id"]),
                    filename="monster_%s.txt" % data["metadata_id"].replace("/", "_"),
                    content=MonsterTemplate(data, parsed_args.format),
                    summary="Monster updater",
                )
            )

        return r


# =============================================================================
# Functions
# =============================================================================
