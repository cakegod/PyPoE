"""
Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/poe2wiki/parsers/monster.py                   |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

https://poe2wiki.net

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
from collections import OrderedDict
from functools import partialmethod

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.poe2wiki import parser
from PyPoE.cli.exporter.poe2wiki.handler import ExporterHandler
from PyPoE.cli.exporter.wiki_common.catalog import MONSTER
from PyPoE.cli.exporter.wiki_common.columns import (
    Column,
    id_of,
    joined_ids,
    name_of,
    positive,
    project,
)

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
        "screenshot_ext",
        "main_page",
        "release_version",
        "removal_version",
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
        Column("MonsterType", "monster_type_id", id_of),
        Column("Name", "name", when=bool),
        # (
        #    "Mods",
        #    {
        #        "template": "mod_ids",
        #        "format": lambda v: ", ".join([r["Id"] for r in v]),
        #    },
        # ),
        # (
        #    "Part1_Mods",
        #    {
        #        "template": "part1_mod_ids",
        #        "format": lambda v: ", ".join([r["Id"] for r in v]),
        #    },
        # ),
        # (
        #    "Part2_Mods",
        #    {
        #        "template": "part2_mod_ids",
        #        "format": lambda v: ", ".join([r["Id"] for r in v]),
        #    },
        # ),
        # (
        #    "Endgame_Mods",
        #    {
        #        "template": "endgame_mod_ids",
        #        "format": lambda v: ", ".join([r["Id"] for r in v]),
        #    },
        # ),
        Column("Tags", "tags", joined_ids, when=bool),
        Column("GrantedEffects", "skill_ids", joined_ids, when=bool),
        Column("MonsterCategory", "category", name_of, when=lambda v: v is not None),
        Column("ObjectSize", "size", when=positive),
        Column("MinimumAttackDistance", "minimum_attack_distance"),
        Column("MaximumAttackDistance", "maximum_attack_distance"),
        Column("ModelSizeMultiplier", "model_size_multiplier", lambda v: v / 100),
        Column("ExperienceMultiplier", "experience_multiplier", lambda v: v / 100),
        Column("DamageMultiplier", "damage_multiplier", lambda v: v / 100),
        Column("LifeMultiplier", "health_multiplier", lambda v: v / 100),
        Column("AttackSpeed", "attack_speed", lambda v: v / 1000, when=positive),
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

        for monster in monsters:
            infobox = OrderedDict()

            # Copy over simple fields from the .dat64
            infobox.update(project(monster, self._COPY_KEYS))

            r.append(
                Export(
                    page="Monster:" + self._format_wiki_title(infobox["metadata_id"]),
                    filename="monster_%s.txt" % infobox["metadata_id"].replace("/", "_"),
                    content=MonsterTemplate(infobox, parsed_args.format),
                    summary="Monster updater",
                )
            )

        return r


# =============================================================================
# Functions
# =============================================================================
