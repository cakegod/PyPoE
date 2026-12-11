"""Wiki lua exporter

This small script reads the data from quest rewards and exports it to a lua
table for use on the unofficial Path of Exile wiki located at:
https://poewiki.net
"""

import os
import traceback
import warnings
from collections import OrderedDict, defaultdict
from collections.abc import Iterable, Mapping, MutableMapping, Sequence
from typing import TypedDict

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.stat_filters import StatFilterFile
from PyPoE.game.formats.translations import StatInput, StatRange, TranslationFile
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.selection import SkillSelection
from PyPoE.wiki.skill_effects import unique_effects
from PyPoE.wiki.wikitext import ColumnMap

__all__ = ["SkillHandler"]


class StatEntry(TypedDict):
    """One translated stat line for a single skill level."""

    line: str
    stats: list[str]
    values: list[StatInput]
    values_parsed: list[str]


class StatGroups(TypedDict):
    """Static/dynamic column and stat bookkeeping for one skill."""

    columns: set[str]
    stats: dict[str, None]
    stat_keys: set[str]


def _row_stats(row: Mapping[str, object]) -> dict[str, StatEntry]:
    """Return the stat table stored on one level-data row."""
    stats = row["stats"]
    if not isinstance(stats, dict):
        raise TypeError("Skill level data is missing its stats table")
    return stats


class SkillHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser("skill", help="Skill data Exporter")
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        skill_sub = self.parser.add_subparsers()

        s_id = skill_sub.add_parser(
            "by_id",
            help="Extract skill information by id.",
        )
        self.add_default_parsers(
            parser=s_id,
            cls=SkillParser,
            func=SkillParser.by_id,
        )
        s_id.add_argument(
            "skill_id",
            help="Id of the area, can be specified multiple times.",
            nargs="+",
        )

        # by row ID
        s_rid = skill_sub.add_parser("by_row", help="Extract skills by rowid.")
        self.add_default_parsers(
            parser=s_rid,
            cls=SkillParser,
            func=SkillParser.by_rowid,
        )
        s_rid.add_argument(
            "start",
            help="Starting index",
            nargs="?",
            type=int,
            default=0,
        )
        s_rid.add_argument(
            "end",
            nargs="?",
            help="Ending index",
            type=int,
        )

        # by skill name
        s_name = skill_sub.add_parser("by_name", help="Extract skills by active skill name.")
        self.add_default_parsers(
            parser=s_name,
            cls=SkillParser,
            func=SkillParser.by_name,
        )
        s_name.add_argument(
            "name",
            help=(
                "Visible name (i.e. the name you see in game). Can be "
                "specified multiple times. If not specified all named "
                "skills will be exported"
            ),
            nargs="*",
            type=str,
        )

        # by gem name
        s_gem = skill_sub.add_parser("by_gem", help="Extract skills by gem name.")
        self.add_default_parsers(
            parser=s_gem,
            cls=SkillParser,
            func=SkillParser.by_gem,
        )
        s_gem.add_argument(
            "name",
            help=(
                "Visible name (i.e. the name you see in game). Can be "
                "specified multiple times. If not specified all named "
                "skills will be exported"
            ),
            nargs="*",
            type=str,
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])
        self.add_image_arguments(kwargs["parser"])


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        "skill_icon",
        "skill_screenshot",
    )

    NAME = "Skill"
    INDENT = 40
    ADD_INCLUDE = False


class SkillParserShared(parser.BaseParser):
    _files = [
        # pretty much chain loads everything we need
        "ActiveSkills.datc64",
        "GrantedEffects.datc64",
        "GrantedEffectsPerLevel.datc64",
        "GrantedEffectQualityStats.datc64",
        "GrantedEffectStatSetsPerLevel.datc64",
        "GrantedEffectStatSets.datc64",
    ]

    # Fields to copy from GrantedEffectsPerLevel.dat64
    _GEPL_COPY = (
        "CostMultiplier",
        "CostAmounts",
        "CostTypes",
        "VaalSouls",
        "VaalStoredUses",
        "SoulGainPreventionDuration",
        "Cooldown",
        "StoredUses",
        "AttackSpeedMultiplier",
        "ManaReservationFlat",
        "ManaReservationPercent",
        "LifeReservationFlat",
        "LifeReservationPercent",
        "AttackTime",
    )

    # Fields to copy from GrantedEffectStatSetsPerLevel.dat64
    _GESSPL_COPY = (
        "SpellCritChance",
        "AttackCritChance",
        "BaseMultiplier",
        "DamageEffectiveness",
    )

    _SKILL_COLUMN_MAP: ColumnMap = (
        (
            "CostAmounts",
            {
                "template": "cost_amounts",
                "default": [],
                "condition": lambda v: v and v[0] is not None,
                "format": lambda v: ",".join(map(str, v)),
            },
        ),
        (
            "CostTypes",
            {
                "template": "cost_types",
                "default": [],
                "condition": lambda v: v and v[0] is not None,
                "format": lambda v: ",".join(game_id(r) for r in v),
            },
        ),
        (
            "CostMultiplier",
            {
                "template": "cost_multiplier",
                "format": lambda v: "{0:n}".format(v),
                "skip_active": True,
            },
        ),
        (
            "StoredUses",
            {
                "template": "stored_uses",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v),
            },
        ),
        (
            "Cooldown",
            {
                "template": "cooldown",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v / 1000),
            },
        ),
        (
            "VaalSouls",
            {
                "template": "vaal_souls_requirement",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v),
            },
        ),
        (
            "VaalStoredUses",
            {
                "template": "vaal_stored_uses",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v),
            },
        ),
        (
            "SoulGainPreventionDuration",
            {
                "template": "vaal_soul_gain_prevention_time",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v / 1000),
            },
        ),
        (
            "SpellCritChance",
            {
                "template": "critical_strike_chance",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v / 100),
            },
        ),
        (
            "AttackCritChance",
            {
                "template": "critical_strike_chance",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v / 100),
            },
        ),
        (
            "DamageEffectiveness",
            {
                "template": "damage_effectiveness",
                "format": lambda v: "{0:n}".format(v / 100 + 100),
            },
        ),
        (
            "BaseMultiplier",
            {
                "template": "damage_multiplier",
                "format": lambda v: "{0:n}".format(v / 100 + 100),
            },
        ),
        (
            "AttackSpeedMultiplier",
            {
                "template": "attack_speed_multiplier",
                "format": lambda v: "{0:n}".format(v + 100),
            },
        ),
        (
            "BaseDuration",
            {
                "template": "duration",
                "default": 0,
                "format": lambda v: "{0:n}".format(v / 1000),
            },
        ),
        (
            "ManaReservationFlat",
            {
                "template": "mana_reservation_flat",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v),
            },
        ),
        (
            "ManaReservationPercent",
            {
                "template": "mana_reservation_percent",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v / 100),
            },
        ),
        (
            "LifeReservationFlat",
            {
                "template": "life_reservation_flat",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v),
            },
        ),
        (
            "LifeReservationPercent",
            {
                "template": "life_reservation_percent",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v / 100),
            },
        ),
        (
            "AttackTime",
            {
                "template": "attack_time",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v / 1000),
            },
        ),
    )

    _GEM_EFFECT_COLUMNS = [
        "GrantedEffect",
        "GrantedEffect2",
        "GrantedEffectHardmode",
        "GrantedEffect2Hardmode",
    ]

    _skill_stat_filters: StatFilterFile | None

    def __init__(
        self,
        base_path: str | os.PathLike[str],
        parsed_args: BuilderOptions | None = None,
    ) -> None:
        super().__init__(base_path=base_path, parsed_args=parsed_args)
        self._skill_stat_filters = None

    @property
    def skill_stat_filter(self) -> StatFilterFile:
        """

        Returns
        -------
        StatFilterFile
        """
        if self._skill_stat_filters is None:
            self._skill_stat_filters = StatFilterFile()
            self._skill_stat_filters.read(
                self.file_system.get_file("Metadata/StatDescriptions/skillpopup_stat_filters.txt")
            )

        return self._skill_stat_filters

    def _write_stats(
        self,
        infobox: MutableMapping[str, object],
        stats_and_values: Iterable[tuple[object, object]],
        global_prefix: str,
    ) -> None:
        for i, val in enumerate(stats_and_values):
            prefix = "%sstat%s_" % (global_prefix, (i + 1))
            infobox[prefix + "id"] = val[0]
            infobox[prefix + "value"] = val[1]

    def _translate_stats(
        self,
        stats: list[str],
        values: Mapping[str, int] | Sequence[object],
        trans_file: TranslationFile,
        data: dict[str, object],
        stat_order: dict[str, int],
    ) -> OrderedDict[str, None]:
        stats_output: OrderedDict[str, None] = OrderedDict()

        translation_input = dict(values) if isinstance(values, Mapping) else list(values)
        trans_rslt = trans_file.get_translation(
            tags=stats,
            values=translation_input,
            full_result=True,
            lang=get_language(),
        )
        data["_tr"] = trans_rslt

        stats_table: dict[str, StatEntry] = {}
        data["stats"] = stats_table

        for j, stats in enumerate(trans_rslt.found_ids):
            values: list[StatInput] = list(trans_rslt.values[j])
            stats = list(stats)
            values_parsed = list(trans_rslt.values_parsed[j])
            # Skip zero stats again, since some translations might
            # provide them
            while True:
                try:
                    index = values.index(0)
                except ValueError:
                    break

                try:
                    del values[index]
                except IndexError:
                    pass

                try:
                    del values_parsed[index]
                except IndexError:
                    pass

                try:
                    del stats[index]
                except IndexError:
                    pass
            if trans_rslt.values[j] == 0:
                continue
            k = "__".join(stats)
            stats_output[k] = None
            stats_table[k] = {
                "line": trans_rslt.found_lines[j],
                "stats": stats,
                "values": values,
                "values_parsed": values_parsed,
            }
            stat_order[k] = trans_rslt.tf_indices[j]
        for stat, value in trans_rslt.missing:
            warnings.warn(f"Missing translation for {stat}")
            stats_output[stat] = None
            stats_table[stat] = {
                "line": "",
                "stats": [
                    stat,
                ],
                "values": [
                    value,
                ],
                "values_parsed": [
                    value,
                ],
            }
            stat_order[stat] = -1
        return stats_output

    def _skill(self, gra_eff, infobox: OrderedDict, parsed_args, max_level=None):
        if "GrantedEffect" not in self.rr["GrantedEffectsPerLevel.dat64"].index:
            self.rr["GrantedEffectsPerLevel.dat64"].build_index("GrantedEffect")
        gra_eff_per_lvl = {}  # Use dict because we want to index by level
        for row in self.rr["GrantedEffectsPerLevel.dat64"].index["GrantedEffect"][gra_eff]:
            gra_eff_per_lvl[row["Level"]] = row
        if len(gra_eff_per_lvl) == 0:
            console('No levels found for "%s". Skipping.' % game_id(gra_eff), msg=Msg.error)
            return

        stat_set = gra_eff["StatSet"]
        if "StatSet" not in self.rr["GrantedEffectStatSetsPerLevel.dat64"].index:
            self.rr["GrantedEffectStatSetsPerLevel.dat64"].build_index("StatSet")
        gra_eff_stats_pl = {}
        for row in self.rr["GrantedEffectStatSetsPerLevel.dat64"].index["StatSet"][stat_set]:
            gra_eff_stats_pl[row["GemLevel"]] = row
        if len(gra_eff_stats_pl) == 0:
            console('No level stats found for "%s". Skipping.' % game_id(gra_eff), msg=Msg.error)
            return

        act_skill = gra_eff["ActiveSkill"]
        if act_skill:
            try:
                base_skill_id = (
                    game_id(act_skill["TransfigureBase"])
                    if act_skill["TransfigureBase"]
                    else game_id(act_skill)
                )
                tf = self.tc[self.skill_stat_filter.skills[base_skill_id].translation_file_path]
            except KeyError as e:
                warnings.warn("Missing active skill in stat files: %s" % e.args[0])
                tf = self.tc["skill_stat_descriptions.csd"]
        else:
            tf = self.tc["gem_stat_descriptions.csd"]

        # reformat the datas we need
        level_data: list[dict[str, object]] = []
        stat_key_order: dict[str, OrderedDict[str, None]] = {
            "stats": OrderedDict(),
        }
        stat_order: dict[str, int] = {}

        # GrantedEffectStatSets.dat64
        const_stats = [game_id(untr_stat) for untr_stat in stat_set["ConstantStats"]]
        impl_stats = [game_id(untr_stat) for untr_stat in stat_set["ImplicitStats"]]
        const_stat_vals = stat_set["ConstantStatsValues"]
        impl_stat_vals = [1 for i in range(len(impl_stats))]

        # Copy per-level stats into level_data
        # Can't assume that gra_eff_per_lvl and gra_eff_stats_pl have the
        # same level numbers, so iterate over all of the levels from both.
        levels = sorted(gra_eff_per_lvl.keys() | gra_eff_stats_pl.keys())
        lvl_effects = None
        lvl_stats = None
        for level in levels:
            data: defaultdict[str, object] = defaultdict(lambda: None)

            # If a gra_eff_per_lvl record exists for the current level, use it;
            # otherwise, use the previous one.
            if level in gra_eff_per_lvl:
                lvl_effects = gra_eff_per_lvl[level]
            if lvl_effects is None:
                console(
                    f'Missing level data for "{game_id(gra_eff)}" at level {level}. Skipping.',
                    msg=Msg.error,
                )
                return
            for column in self._GEPL_COPY:
                data[column] = lvl_effects[column]

            # If a gra_eff_stats_pl record exists for the current level, use it;
            # otherwise, use the previous one.
            if level in gra_eff_stats_pl:
                lvl_stats = gra_eff_stats_pl[level]
            if lvl_stats is None:
                console(
                    f'Missing level stats data for "{game_id(gra_eff)}" at level {level}. Skipping.',
                    msg=Msg.error,
                )
                return
            for column in self._GESSPL_COPY:
                data[column] = lvl_stats[column]

            data["Level"] = level
            data["PlayerLevelReq"] = max(lvl_effects["PlayerLevelReq"], lvl_stats["PlayerLevelReq"])

            stats: list[str] = [
                game_id(r)
                for stat_index, r in enumerate(lvl_stats["FloatStats"])
                if stat_index < len(lvl_stats["BaseResolvedValues"])
            ] + [game_id(r) for r in lvl_stats["AdditionalStats"]]
            values = defaultdict(lambda: 0)
            for k, v in zip(
                stats + const_stats + impl_stats,
                lvl_stats["BaseResolvedValues"]
                + lvl_stats["AdditionalStatsValues"]
                + const_stat_vals
                + impl_stat_vals,
                strict=False,
            ):
                values[k] = values[k] + v

            # Remove 0 (unused) stats
            # This will remove all +0 gem level entries.
            stats = [stat for stat in stats if values[stat]]

            translated_stats = self._translate_stats(
                stats,
                values,
                tf,
                data,
                stat_order,
            )
            for tr_stat in translated_stats:
                stat_key_order["stats"][tr_stat] = translated_stats[tr_stat]

            level_data.append(data)

        max_level = len(level_data) if max_level is None else min(max_level, len(level_data))

        # Find static & dynamic stats..

        static: StatGroups = {
            # columns are standard attributes that every skill has
            "columns": set(self._GEPL_COPY + self._GESSPL_COPY),
            # stats are specific to this skill
            "stats": OrderedDict(stat_key_order["stats"]),
            "stat_keys": set(),
        }
        dynamic: StatGroups = {
            "columns": set(),
            "stats": OrderedDict(),
            "stat_keys": set(),
        }

        # Grab the data from the first row of per-level gem data.
        last = level_data[0]

        for data in level_data[1:]:
            for key in list(static["columns"]):
                in_last = key in last
                in_data = key in data
                if not in_last and not in_data:
                    continue
                if in_last != in_data or last[key] != data[key]:
                    static["columns"].remove(key)
                    dynamic["columns"].add(key)
            last_stats = _row_stats(last)
            data_stats = _row_stats(data)
            for key in list(static["stats"]):
                in_last = key in last_stats
                in_data = key in data_stats
                if not in_last and not in_data:
                    continue

                # Consider a stat dynamic if it changes presence
                # or value between levels.
                if in_last != in_data or (last_stats[key]["values"] != data_stats[key]["values"]):
                    del static["stats"][key]
                    dynamic["stats"][key] = None
                    stat_entry = last_stats.get(key)
                    if stat_entry is None:
                        stat_entry = data_stats[key]
                    dynamic["stat_keys"].update(stat_entry["stats"])
            last = data

        # GrantedEffectStatSets.dat64
        const_data: dict[str, object] = {}
        const_tr_stats = self._translate_stats(
            [stat for stat in const_stats + impl_stats if stat not in dynamic["stat_keys"]],
            dict(zip(const_stats + impl_stats, const_stat_vals + impl_stat_vals, strict=False)),
            tf,
            const_data,
            stat_order,
        )

        # Later code that generates the infobox expects static stats to be in static,
        # and to have values in level 0 of the gem.
        # It also expects them to be in the master list in stat_key_order
        const_stats_table = _row_stats(const_data)
        first_level_stats = _row_stats(level_data[0])
        for tr_stat in const_tr_stats:
            static["stats"][tr_stat] = const_tr_stats[tr_stat]
            static["stat_keys"].update(const_stats_table[tr_stat]["stats"])
            first_level_stats[tr_stat] = const_stats_table[tr_stat]
            stat_key_order["stats"][tr_stat] = const_tr_stats[tr_stat]

        stat_key_order["stats"] = OrderedDict(
            sorted(
                sorted(stat_key_order["stats"].items(), key=lambda item: item[0]),
                key=lambda item: stat_order[item[0]],
            )
        )

        # Copy BaseDuration Data to skill_level's 'BaseDuration' node where the infobox expects it
        # Add 'BaseDuration' to the list of dynamic columns.
        if "base_skill_effect_duration" in dynamic["stats"]:
            dynamic["columns"].add("BaseDuration")
            for row in level_data:
                row_stats = _row_stats(row)
                if "base_skill_effect_duration" in row_stats:
                    row["BaseDuration"] = row_stats["base_skill_effect_duration"]["values"][0]
        elif "base_skill_effect_duration" in static["stats"]:
            static["columns"].add("BaseDuration")
            level_data[0]["BaseDuration"] = first_level_stats["base_skill_effect_duration"][
                "values"
            ][0]

        #
        # Output handling for gem infobox
        #

        # From ActiveSkills.dat64
        if act_skill:
            if act_skill["Description"]:
                infobox["gem_description"] = parser.process_keywords(
                    "<br>".join(act_skill["Description"].splitlines())
                )
            if act_skill["DisplayedName"]:
                infobox["active_skill_name"] = act_skill["DisplayedName"]
            if act_skill["WeaponRestriction_ItemClassesKeys"]:
                infobox["item_class_id_restriction"] = ", ".join(
                    [game_id(c) for c in act_skill["WeaponRestriction_ItemClassesKeys"]]
                )

        # From GrantedEffects.dat64
        infobox["skill_id"] = game_id(gra_eff)
        if gra_eff["IsSupport"]:
            infobox["is_support"] = True
        else:
            infobox["cast_time"] = gra_eff["CastTime"] / 1000
        if gra_eff["SupportGemLetter"]:
            infobox["support_gem_letter"] = gra_eff["SupportGemLetter"]
        if gra_eff["Attribute"] != constants.ATTRIBUTES.NONE:
            infobox["primary_attribute"] = gra_eff["Attribute"].name_lower

        if max_level > 1:
            infobox["max_level"] = max_level

        #
        # Quality stats
        #
        qual_stats = []
        for row in self.rr["GrantedEffectQualityStats.dat64"]:
            if row["GrantedEffectsKey"] == gra_eff:
                qual_stats.append(row)

        for row in qual_stats:
            prefix = "quality_type1_"

            # Quality stat data
            quality_stat_ids: list[str] = [game_id(r) for r in row["StatsKeys"]]

            abs_stats = [abs(v) for v in row["StatsValuesPermille"]]
            lowest = max(50, min(1000, min(abs_stats)))
            breakpoints = [str(v) for v in sorted({1000 / v for v in abs_stats if v and v < 1000})]

            bp_tr = tf.get_translation(
                tags=quality_stat_ids,
                values=[v / lowest for v in row["StatsValuesPermille"]],
                full_result=True,
                lang=get_language(),
            )
            q40_tr = tf.get_translation(
                tags=quality_stat_ids,
                values=[v / 25 for v in row["StatsValuesPermille"]],
                full_result=True,
                lang=get_language(),
            )

            # Use the translation that shows the most values
            # e.g. "(5-100)% chance to not pierce" rather than "Cannot pierce"
            qtr = (
                q40_tr
                if sum(len(ts.tags) for ts in q40_tr.string_instances)
                >= sum(len(ts.tags) for ts in bp_tr.string_instances)
                else bp_tr
            )

            lines = []
            for ts in qtr.string_instances:
                values: list[StatInput] = []
                for stat_id in ts.parent.parent.ids:
                    try:
                        raw_value = row["StatsValuesPermille"][quality_stat_ids.index(stat_id)]
                        if not isinstance(raw_value, (int, float)):
                            raise TypeError("Expected a numeric permille stat value")
                        values.append(StatRange(raw_value / 1000, raw_value / 50))
                    except ValueError:
                        values.append(0)
                lines.extend(
                    ts.format_string(
                        values=values,
                        is_range=[bool(v) for v in values],
                        custom_formatter=str,
                    ).string.split("\n")
                )

            infobox[prefix + "stat_text"] = parser.process_keywords(self._format_lines(lines))
            if breakpoints:
                infobox[prefix + "breakpoints"] = ",".join(breakpoints)

            self._write_stats(
                infobox,
                zip(quality_stat_ids, row["StatsValuesPermille"], strict=False),
                prefix,
            )

        #
        # Special Static Stats like Costs or Duration
        #

        # Don't add columns that are zero/default
        for column, column_data in self._SKILL_COLUMN_MAP:
            if column not in static["columns"]:
                continue

            default = column_data.get("default")
            if column in gra_eff_per_lvl[levels[0]]:
                raw_value = gra_eff_per_lvl[levels[0]][column]
            elif column in gra_eff_stats_pl[levels[0]]:
                raw_value = gra_eff_stats_pl[levels[0]][column]
            else:
                raw_value = level_data[0][column]

            if default is not None and raw_value == column_data["default"]:
                continue

            df = column_data.get("skip_active")
            if df is not None and not gra_eff["IsSupport"]:
                continue
            formatter = column_data["format"]
            if formatter is None:
                raise TypeError("Skill column entries must define a formatter")
            infobox["static_" + column_data["template"]] = formatter(raw_value)

        # Normal stats
        # TODO: Loop properly - some stats not available at level 0
        stats = []
        values = []
        lines = []
        for key in stat_key_order["stats"]:
            if key in static["stats"]:
                try:
                    sdict = first_level_stats[key]
                except KeyError:
                    sdict = _row_stats(level_data[-1])[key]
                line = (
                    None
                    if any(stat_key in dynamic["stat_keys"] for stat_key in sdict["stats"])
                    else sdict["line"]
                )
                stats.extend(sdict["stats"])
                values.extend(sdict["values"])
            elif key in dynamic["stats"]:
                try:
                    stat_dict_max = _row_stats(level_data[max_level - 1])[key]
                except (KeyError, IndexError):
                    maxerr = True
                else:
                    maxerr = False

                # Stat was 0
                try:
                    stat_dict = first_level_stats[key]
                except (KeyError, IndexError):
                    minerr = True
                else:
                    minerr = False

                if not maxerr and not minerr:
                    stat_ids = stat_dict["stats"]
                elif maxerr and not minerr:
                    stat_ids = stat_dict["stats"]
                    stat_dict_max = {"values": [0] * len(stat_ids)}
                elif not maxerr and minerr:
                    stat_ids = stat_dict_max["stats"]
                    stat_dict = {"values": [0] * len(stat_ids)}
                elif maxerr and minerr:
                    console(
                        f'{game_id(gra_eff)} - Neither min or max level value available for "{key}".'
                        " Investigate.",
                        msg=Msg.warning,
                    )
                    continue

                tr_values = []
                for j, value in enumerate(stat_dict["values"]):
                    tr_values.append((value, stat_dict_max["values"][j]))

                # Should only be one
                line = tf.get_translation(stat_ids, tr_values, lang=get_language())
                line = line[0] if line else ""

            if line:
                lines.append(line)

        self._write_stats(infobox, zip(stats, values, strict=False), "static_")

        # Add the attack damage stat from the game data
        if act_skill:
            field_stats = (
                # (
                #     ('DamageEffectiveness', ),
                #     ('active_skill_attack_damage_final_permyriad', ),
                #     0,
                # ),
                # (
                #     ('BaseMultiplier', ),
                #     ('active_skill_attack_damage_final_permyriad', ),
                #     0,
                # ),
                # (
                #    ('BaseDuration', ),
                #    ('base_skill_effect_duration', ),
                #    0,
                # ),
            )
            added = []
            for value_keys, tags, default in field_stats:
                values = [
                    (level_data[0][key], level_data[max_level - 1][key]) for key in value_keys
                ]
                # Account for default (0 = 100%)
                if values[0] != default:
                    added.extend(
                        tf.get_translation(
                            tags=tags,
                            values=values,
                            lang=get_language(),
                        )
                    )

            if added:
                lines = added + lines

        infobox["stat_text"] = parser.process_keywords(self._format_lines(lines))

        #
        # Output handling for progression
        #

        # Body
        for i, row in enumerate(level_data):
            prefix = "level%s" % (i + 1)
            infobox[prefix] = row["Level"]

            # In 3.21 the level requirement is a float so we need to cast it to int
            level_requirement = row.get("PlayerLevelReq")
            if isinstance(level_requirement, (int, float)):
                if level_requirement % 1 == 0:
                    row["PlayerLevelReq"] = int(level_requirement)
                else:
                    # If its not a whole number, raise error, just to be safe
                    console(
                        f"{game_id(gra_eff)} level requirement for level {row['Level']}"
                        f" is {level_requirement}",
                        msg=Msg.warning,
                    )

            prefix += "_"
            infobox[prefix + "level_requirement"] = row["PlayerLevelReq"]

            # Column handling
            for column, column_data in self._SKILL_COLUMN_MAP:
                if column not in dynamic["columns"] or row[column] is None:
                    continue
                if "condition" in column_data and not column_data["condition"](row[column]):
                    continue
                # Removed the check of defaults on purpose, makes sense
                # to add the info since it is dynamically changed
                infobox[prefix + column_data["template"]] = column_data["format"](row[column])

            # Stat handling
            lines = []
            values = []
            stats = []
            for key in stat_key_order["stats"]:
                if key not in dynamic["stats"]:
                    continue

                try:
                    stat_dict = _row_stats(row)[key]
                # No need to add stat that don't exist at specific levels
                except KeyError:
                    continue
                # Don't add empty lines
                if stat_dict["line"]:
                    lines.append(stat_dict["line"])
                stats.extend(stat_dict["stats"])
                values.extend(stat_dict["values"])
            if lines:
                infobox[prefix + "stat_text"] = parser.strip_keywords(self._format_lines(lines))
            self._write_stats(
                infobox,
                [
                    (s, v)
                    for s, v in zip(stats, values, strict=False)
                    if s not in static["stat_keys"]
                ],
                prefix,
            )

        # Skill icon
        if act_skill:
            skill_name = act_skill["DisplayedName"]
            base_skill_name = (
                act_skill["TransfigureBase"]["DisplayedName"]
                if act_skill["TransfigureBase"]
                else skill_name
            )
            skill_icon = act_skill["Icon_DDSFile"]
            base_skill_icon = (
                act_skill["TransfigureBase"]["Icon_DDSFile"]
                if act_skill["TransfigureBase"]
                else skill_icon
            )
            icon_name = skill_name if skill_icon != base_skill_icon else base_skill_name
            if parsed_args.store_images:
                if skill_icon:
                    self._write_dds(
                        data=self.file_system.get_file(skill_icon),
                        out_path=os.path.join(
                            self._img_path, "%s skill icon.dds" % (icon_name or game_id(gra_eff))
                        ),
                        parsed_args=parsed_args,
                    )
            if icon_name != skill_name:
                infobox["skill_icon"] = icon_name


class SkillParser(SkillSelection[ExporterResult], SkillParserShared):
    def by_gem(self, parsed_args):
        return self.export(
            parsed_args,
            self._effects_from_gems(
                self._column_index_filter(
                    dat_file_name="GemEffects.dat64",
                    column_id="Id",
                    arg_list=parsed_args.name,
                )
                if parsed_args.name
                else self.rr["GemEffects.dat64"]
            ),
        )

    def _effects_from_named_skills(self, active_skills):
        table = self.rr["GrantedEffects.dat64"]
        table.ensure_index("ActiveSkill")
        index = table.index["ActiveSkill"]
        return unique_effects(
            effect for skill in active_skills if skill["DisplayedName"] for effect in index[skill]
        )

    def _effects_from_gems(self, gem_effects):
        return unique_effects(
            effect
            for gem in gem_effects
            for key in self._GEM_EFFECT_COLUMNS
            if (effect := gem[key])
        )

    def export(self, parsed_args, skills):
        self._image_init(parsed_args=parsed_args)
        console("Found %s skills, parsing..." % len(skills))
        for key in self._GEM_EFFECT_COLUMNS:
            self.rr["GemEffects.dat64"].build_index(key)
        self.rr["SkillGems.dat64"].build_index("GemEffects")
        self.rr["ItemExperiencePerLevel.dat64"].build_index("ItemExperienceType")
        r = ExporterResult()
        for skill in skills:
            data = OrderedDict()
            max_level = None
            gem_effect = next(
                (
                    next(iter(self.rr["GemEffects.dat64"].index[key][skill]))
                    for key in self._GEM_EFFECT_COLUMNS
                    if skill in self.rr["GemEffects.dat64"].index[key]
                ),
                None,
            )
            skill_gem = (
                next(iter(self.rr["SkillGems.dat64"].index["GemEffects"][gem_effect]), None)
                if gem_effect
                else None
            )
            if gem_effect and gem_effect["SupportText"]:
                data["gem_description"] = parser.process_keywords(
                    "<br>".join(gem_effect["SupportText"].splitlines())
                )
            if skill_gem:
                levels = self.rr["ItemExperiencePerLevel.dat64"].index["ItemExperienceType"][
                    skill_gem["ExperienceProgression"]
                ]
                max_level = len(levels) if levels else 1

            try:
                self._skill(
                    gra_eff=skill, infobox=data, parsed_args=parsed_args, max_level=max_level
                )
            except Exception:
                console(
                    f'Error when parsing skill "{game_id(skill)}" at {skill.rowid}:', msg=Msg.error
                )
                console(traceback.format_exc(), msg=Msg.error)

            cond = WikiCondition(
                data=data,
                cmdargs=parsed_args,
            )
            if "skill_id" not in data:
                continue
            r.add_result(
                text=cond,
                out_file="skill_%s.txt" % data["skill_id"],
                wiki_page=[
                    {
                        "page": "Skill:" + self._format_wiki_title(data["skill_id"]),
                        "condition": cond,
                    },
                ],
                wiki_message="Skill updater",
            )

        return r
