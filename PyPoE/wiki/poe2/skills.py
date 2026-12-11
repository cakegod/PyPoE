"""Wiki lua exporter

This small script reads the data from quest rewards and exports it to a lua
table for use on the unofficial Path of Exile wiki located at:
https://poe2wiki.net
"""

import os
import posixpath
import traceback
import warnings
from collections import OrderedDict, defaultdict
from typing import cast

from PyPoE.cli.console import Msg, console
from PyPoE.game.formats.stat_filters import StatFilterFile
from PyPoE.game.formats.translations import StatRange, StatValue, TranslationFile
from PyPoE.game.simulation.poe2_formulas import gem_stat_requirement
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.poe2.skill_stats import quality_lines, section_values, stat_values
from PyPoE.wiki.selection import SkillSelection
from PyPoE.wiki.skill_effects import unique_effects

__all__ = ["SkillHandler"]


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
                "Gem name as displayed in game, or internal gem effect ID. "
                "Quote names containing spaces. Omit names to export all gem effects."
            ),
            nargs="*",
            type=str,
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])
        self.add_image_arguments(kwargs["parser"])
        kwargs["parser"].add_argument(
            "--allow-skill-gems",
            action="store_true",
            help="Disable the check that prevents skill gems skill from being exported.",
            dest="allow_skill_gems",
        )


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        "skill_screenshot",
        "skill_screenshot_file",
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
        "Level",
        "CostMultiplier",
        "CostAmounts",
        "VaalSouls",
        "VaalStoredUses",
        "SoulGainPreventionDuration",
        "Cooldown",
        "StoredUses",
        "AttackSpeedMultiplier",
        "Reservation",
        "AttackTime",
    )

    # Fields to copy from GrantedEffectStatSetsPerLevel.dat64
    _GESSPL_COPY = (
        "SpellCritChance",
        "AttackCritChance",
        "BaseMultiplier",
    )

    _SKILL_COLUMN_MAP = (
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
            "Reservation",
            {
                "template": "spirit_reservation_flat",
                "default": 0,
                "condition": lambda v: v,
                "format": lambda v: "{0:n}".format(v),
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
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._skill_stat_filters = None

    def _index_for(self, table_name, column):
        table = self.rr[table_name]
        table.ensure_index(column)
        return table.index[column]

    @property
    def skill_stat_filter(self):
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

    def _write_stats(self, infobox, stats_and_values, global_prefix):
        for i, val in enumerate(stats_and_values):
            prefix = "%sstat%s_" % (global_prefix, (i + 1))
            infobox[prefix + "id"] = val[0]
            infobox[prefix + "value"] = val[1]

    def _translate_stats(
        self,
        stats,
        values: list[StatValue] | dict[str, StatValue],
        trans_file: TranslationFile,
        data: defaultdict,
        stat_order: defaultdict,
    ) -> OrderedDict:
        stats_output: OrderedDict[str, None] = OrderedDict()

        trans_rslt = trans_file.get_translation(
            tags=stats,
            values=values,
            full_result=True,
            lang=self.lang,
        )
        data["_tr"] = trans_rslt

        data["stats"] = {}

        for j, stats in enumerate(trans_rslt.found_ids):
            values = list(trans_rslt.values[j])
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
            data["stats"]["__".join(stats)] = {
                "line": trans_rslt.found_lines[j],
                "stats": stats,
                "values": values,
                "values_parsed": values_parsed,
            }
            stat_order[k] = trans_rslt.tf_indices[j]
        for stat, value in trans_rslt.missing:
            warnings.warn(f"Missing translation for {stat}")
            stats_output[stat] = None
            data["stats"][stat] = {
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

    def _skill(
        self,
        gra_eff,
        infobox: OrderedDict,
        parsed_args,
        max_level=None,
        msg_name=None,
        skill_gem=None,
        gem_effect=None,
    ):
        if msg_name is None:
            msg_name = game_id(gra_eff)

        stat_set = gra_eff["StatSet"]

        gra_eff_per_lvl = sorted(
            self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect").get(gra_eff, ()),
            key=lambda row: row["Level"],
        )
        gra_eff_stats_pl = sorted(
            self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet").get(stat_set, ()),
            key=lambda row: row["GemLevel"],
        )

        if (not gra_eff_per_lvl) and (not gra_eff_stats_pl):
            console('No level progression found for "%s". Skipping.' % msg_name, msg=Msg.error)
            return

        act_skill = gra_eff["ActiveSkill"]
        if act_skill:
            tf = self.tc[act_skill["StatDescription"]]

            if parsed_args.store_images and act_skill["Icon_DDSFile"]:
                file_path = act_skill["Icon_DDSFile"]
                file_path_4k = posixpath.join(
                    posixpath.dirname(file_path), "4k", posixpath.basename(file_path)
                )
                try:
                    data = self.file_system.get_file(file_path_4k)
                except FileNotFoundError:
                    data = self.file_system.get_file(file_path)

                self._write_dds(
                    data=data,
                    out_path=os.path.join(self._img_path, "%s skill icon.dds" % msg_name),
                    parsed_args=parsed_args,
                )
        else:
            tf = self.tc["gem_stat_descriptions.csd"]

        # reformat the datas we need
        level_data = []
        stat_key_order = {
            "stats": OrderedDict(),
        }

        stat_order = defaultdict()

        # GrantedEffectStatSets.dat64
        const_stats = [game_id(untr_stat) for untr_stat in stat_set["ConstantStats"]]
        impl_stats = [game_id(untr_stat) for untr_stat in stat_set["ImplicitStats"]]
        const_stat_vals = stat_set["ConstantStatsValues"]
        impl_stat_vals = [1 for i in range(len(impl_stats))]

        # Copy per-level stats into level_data
        for i, lvl_stats in enumerate(gra_eff_stats_pl):
            data = defaultdict(lambda: None)
            if len(gra_eff_per_lvl) > i:
                lvl_effects = gra_eff_per_lvl[i]
            else:
                lvl_effects = None
                warnings.warn(
                    f"GrantedEffectsPerLevel is missing level {lvl_stats['GemLevel']} which"
                    " GrantedEffectStatSetsPerLevel has."
                )

            if lvl_effects is not None and lvl_effects["Level"] != lvl_stats["GemLevel"]:
                lvl_effects = None
                warnings.warn(
                    f"GrantedEffectsPerLevel is missing level {lvl_stats['GemLevel']} which"
                    " GrantedEffectStatSetsPerLevel has."
                )

            stats = [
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

            if lvl_effects is not None:
                for column in self._GEPL_COPY:
                    data[column] = lvl_effects[column]

            for column in self._GESSPL_COPY:
                data[column] = lvl_stats[column]

            level_data.append(data)

        max_level = len(level_data) if max_level is None else min(max_level, len(level_data))

        # Find static & dynamic stats..

        static = {
            # columns are standard attributes that every skill has
            "columns": set(self._GEPL_COPY + self._GESSPL_COPY),
            # stats are specific to this skill
            "stats": OrderedDict(stat_key_order["stats"]),
            "stat_keys": set(),
        }
        dynamic = {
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
            for key in list(static["stats"]):
                in_last = key in last["stats"]
                in_data = key in data["stats"]
                if not in_last and not in_data:
                    continue

                # Consider a stat dynamic if it changes presence
                # or value between levels.
                if in_last != in_data or (
                    last["stats"][key]["values"] != data["stats"][key]["values"]
                ):
                    del static["stats"][key]
                    dynamic["stats"][key] = None
                    dynamic["stat_keys"].update(
                        last["stats"].get(key, data["stats"].get(key))["stats"]
                    )
            last = data

        # GrantedEffectStatSets.dat64
        const_data = defaultdict()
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
        for tr_stat in const_tr_stats:
            static["stats"][tr_stat] = const_tr_stats[tr_stat]
            static["stat_keys"].update(const_data["stats"][tr_stat]["stats"])
            level_data[0]["stats"][tr_stat] = const_data["stats"][tr_stat]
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
                if "base_skill_effect_duration" in row["stats"]:
                    row["BaseDuration"] = row["stats"]["base_skill_effect_duration"]["values"][0]
        elif "base_skill_effect_duration" in static["stats"]:
            static["columns"].add("BaseDuration")
            level_data[0]["BaseDuration"] = level_data[0]["stats"]["base_skill_effect_duration"][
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
            if act_skill["WeaponRequirements"]:
                wieldable_classes = act_skill["WeaponRequirements"]["WieldableClasses"]
                infobox["item_class_id_restriction"] = ", ".join(
                    [game_id(wc["ItemClass"]) for wc in wieldable_classes]
                )

                # Text displayed in gem
                reqiured_eq = ""
                if act_skill["WeaponRequirements"]["String"]:
                    reqiured_eq = act_skill["WeaponRequirements"]["String"]["Text"]
                else:
                    wieldable = []
                    for wc in wieldable_classes:
                        if wc["ItemClass"]["ItemClassCategory"]:
                            wieldable.append(wc["ItemClass"]["ItemClassCategory"]["Text"])
                        else:
                            break
                    reqiured_eq = ", ".join(wieldable)

                infobox["equipment_requirement"] = parser.process_keywords(reqiured_eq)

        # From GrantedEffects.dat64
        infobox["skill_id"] = game_id(gra_eff)

        if gra_eff["IsSupport"]:
            infobox["is_support"] = True
        else:
            infobox["cast_time"] = gra_eff["CastTime"] / 1000

        if len(gra_eff["CostTypes"]) > 0:
            infobox["static_cost_types"] = ",".join(game_id(ct) for ct in gra_eff["CostTypes"])
            # cost_types are static so no need for 'static_'?
            # infobox["cost_types"] = ",".join(ct["Id"] for ct in gra_eff["CostTypes"])

        if max_level > 1:
            infobox["max_level"] = max_level

        #
        # Quality stats
        #
        qual_stats = self._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey").get(
            gra_eff, ()
        )

        if qual_stats:
            prefix = "quality_type1_"
            quality_values: dict[str, int] = {}
            lines = []
            for row in qual_stats:
                for stats_key, values_key in (
                    ("Stats", "StatsValuesPermille"),
                    ("AltStats", "AltStatValuesPermille"),
                ):
                    bonus: dict[str, int] = {
                        game_id(stat): amount
                        for stat, amount in zip(row[stats_key], row[values_key], strict=False)
                        if stat is not None and amount
                    }
                    lines.extend(quality_lines(tf, bonus, self.lang))
                    if stats_key == "Stats":
                        # Keep alternate bonuses in the tooltip without treating
                        # them as standard quality in the numeric template fields.
                        quality_values.update(bonus)
            if lines:
                infobox[prefix + "stat_text"] = parser.process_keywords(
                    self._format_lines(dict.fromkeys(lines))
                )
            breakpoints = sorted({1000 / abs(v) for v in quality_values.values() if abs(v) < 1000})
            if breakpoints:
                infobox[prefix + "breakpoints"] = ",".join(map(str, breakpoints))
            self._write_stats(infobox, quality_values.items(), prefix)

        #
        # Special Static Stats like Costs or Duration
        #

        # Don't add columns that are zero/default
        for column, column_data in self._SKILL_COLUMN_MAP:
            if column not in static["columns"]:
                continue

            default = column_data.get("default")
            if column in gra_eff_per_lvl[0]:
                raw_value = gra_eff_per_lvl[0][column]
            elif column in gra_eff_stats_pl[0]:
                raw_value = gra_eff_stats_pl[0][column]
            else:
                raw_value = level_data[0][column]

            if default is not None and raw_value == column_data["default"]:
                continue

            df = column_data.get("skip_active")
            if df is not None and not gra_eff["IsSupport"]:
                continue
            infobox["static_" + column_data["template"]] = column_data["format"](raw_value)

        # Normal stats
        # TODO: Loop properly - some stats not available at level 0
        stats = []
        values = []
        lines = []
        for key in stat_key_order["stats"]:
            if key in static["stats"]:
                try:
                    sdict = level_data[0]["stats"][key]
                except KeyError:
                    sdict = level_data[-1]["stats"][key]
                line = (
                    None
                    if any(stat_key in dynamic["stat_keys"] for stat_key in sdict["stats"])
                    else sdict["line"]
                )
                stats.extend(sdict["stats"])
                values.extend(sdict["values"])
            elif key in dynamic["stats"]:
                try:
                    stat_dict_max = level_data[max_level - 1]["stats"][key]
                except (KeyError, IndexError):
                    maxerr = True
                else:
                    maxerr = False

                # Stat was 0
                try:
                    stat_dict = level_data[0]["stats"][key]
                except (KeyError, IndexError):
                    minerr = True
                else:
                    minerr = False

                range_stat_ids: list[str]
                if not maxerr and not minerr:
                    range_stat_ids = cast(list[str], stat_dict["stats"])
                elif maxerr and not minerr:
                    range_stat_ids = cast(list[str], stat_dict["stats"])
                    stat_dict_max = {"values": [0] * len(range_stat_ids)}
                elif not maxerr and minerr:
                    range_stat_ids = cast(list[str], stat_dict_max["stats"])
                    stat_dict = {"values": [0] * len(range_stat_ids)}
                elif maxerr and minerr:
                    console(
                        f'{msg_name} - Neither min or max level value available for "{key}".'
                        " Investigate.",
                        msg=Msg.warning,
                    )
                    continue

                tr_values: list[StatValue] = []
                for j, value in enumerate(stat_dict["values"]):
                    tr_values.append(StatRange(value, stat_dict_max["values"][j]))

                # Should only be one
                line = tf.get_translation(range_stat_ids, tr_values, lang=self.lang)
                line = line[0] if line else ""

            if line:
                lines.append(line)

        self._write_stats(infobox, zip(stats, values, strict=False), "static_")

        primary_text = parser.process_keywords(self._format_lines(lines))
        infobox["stat_text"] = self._grouped_stat_text(
            gra_eff, gem_effect, tf, gra_eff_stats_pl[:max_level], primary_text
        )

        #
        # Output handling for progression
        #

        req_levels = ()
        if skill_gem and not gra_eff["IsSupport"]:
            req_levels = self._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType").get(
                skill_gem["ItemExperienceType"], ()
            )

        # Body
        for i, row in enumerate(level_data):
            # Break for now (only up to lvl 20) TODO: Remove
            if i == 20:
                break
            prefix = "level%s" % (i + 1)
            infobox[prefix] = row["Level"]
            prefix += "_"

            # Some effects have no SkillGems row or experience type.
            if skill_gem is not None and i < len(req_levels):
                infobox[prefix + "level_requirement"] = req_levels[i]["Level"]

                for attr, field in (
                    ("Str", "strength_requirement"),
                    ("Dex", "dexterity_requirement"),
                    ("Int", "intelligence_requirement"),
                ):
                    if skill_gem[attr]:
                        infobox[prefix + field] = gem_stat_requirement(
                            req_levels[i]["Level"], skill_gem[attr]
                        )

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
                    stat_dict = row["stats"][key]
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

    def _grouped_stat_text(self, effect, gem_effect, translation, levels, primary_text):
        additional_effects = gem_effect["AdditionalGrantedEffects"] if gem_effect else ()
        if not effect["AdditionalStatSets"] and not additional_effects:
            return primary_text

        def label_for(stat_set, default):
            return stat_set["Label"]["Text"] if stat_set["Label"] else default

        index = self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet")
        gem_levels = [row["GemLevel"] for row in levels]
        if not gem_levels:
            return primary_text

        def local_rows(stat_set):
            rows = {row["GemLevel"]: row for row in index.get(stat_set, ())}
            return [rows.get(level) for level in gem_levels]

        def inherited_rows(stat_set, rows):
            return [stat_values(stat_set, row) for row in rows]

        def section(stat_set, rows, inherited, tf, default_label):
            tags, values = section_values(stat_set, rows, inherited)
            translated = tf.get_translation(tags, values, full_result=True, lang=self.lang)
            lines = [
                line
                for _, line in sorted(
                    zip(translated.tf_indices, translated.found_lines, strict=True)
                )
                if line
            ]
            if not lines:
                return None
            return label_for(stat_set, default_label), parser.process_keywords(
                self._format_lines(lines)
            )

        primary_set = effect["StatSet"]
        sections = [(label_for(primary_set, ""), primary_text)] if primary_text else []
        inherited = inherited_rows(primary_set, levels)
        seen = {game_id(primary_set)}
        for extra in effect["AdditionalStatSets"]:
            if extra is None or game_id(extra) in seen:
                continue
            seen.add(game_id(extra))
            if result := section(extra, local_rows(extra), inherited, translation, ""):
                sections.append(result)

        empty = [{} for _ in levels]
        for granted in additional_effects:
            if not granted or not granted["StatSet"]:
                continue
            active = granted["ActiveSkill"]
            tf = self.tc[active["StatDescription"]] if active else translation
            default_label = active["DisplayedName"] if active else ""
            parent = granted["StatSet"]
            parent_rows = local_rows(parent)
            for stat_set in (parent, *granted["AdditionalStatSets"]):
                if stat_set is None or game_id(stat_set) in seen:
                    continue
                seen.add(game_id(stat_set))
                base = empty if stat_set == parent else inherited_rows(parent, parent_rows)
                if result := section(stat_set, local_rows(stat_set), base, tf, default_label):
                    sections.append(result)

        if len(sections) == 1 and sections[0][1] == primary_text:
            return primary_text
        # Module:Item already renders stat_text as wikitext; it needs no new arguments.
        return self._format_lines(
            f"'''{label}'''<br>{text}" if label else text for label, text in sections
        )


class SkillParser(SkillSelection[ExporterResult], SkillParserShared):
    # Selection and rendering load their own tables on demand.
    _files = []
    _LOCALIZED_TRANSLATIONS = True
    # Do not follow unrelated foreign keys (e.g. GemEffects -> Mods).
    # Use the actual schema column, not its virtual alias.
    _RELATION_COLUMNS = {
        "ActiveSkills.dat": ("WeaponRequirements",),
        "ActiveSkillWeaponRequirement.dat": ("WieldableClasses", "String"),
        "WieldableClasses.dat": ("ItemClass",),
        "ItemClasses.dat": ("ItemClassCategory",),
        "GemEffects.dat": ("GrantedEffect", "AdditionalGrantedEffects"),
        "GrantedEffects.dat": ("ActiveSkill", "StatSet", "CostTypes", "AdditionalStatSets"),
        "GrantedEffectsPerLevel.dat": ("GrantedEffect",),
        "GrantedEffectQualityStats.dat": ("GrantedEffect", "Stats", "AltStats"),
        "GrantedEffectStatSets.dat": ("ConstantStats", "ImplicitStats", "IgnoredStats", "Label"),
        "GrantedEffectStatSetsPerLevel.dat": ("StatSet", "FloatStats", "AdditionalStats"),
        "SkillGems.dat": ("BaseItemType", "GemEffects", "ItemExperienceType"),
        "ItemExperiencePerLevel.dat": ("ItemExperienceType",),
    }

    def by_gem(self, parsed_args):
        parsed_args.allow_skill_gems = True
        names = parsed_args.name
        # Older help examples showed a literal "name" before the gem names.
        if len(names) > 1 and names[0] == "name":
            names = names[1:]
        gem_effects = self._gem_effects_by_name(names) if names else self.rr["GemEffects.dat64"]
        return self.export(parsed_args, self._effects_from_gems(gem_effects))

    def _gem_effects_by_name(self, names):
        by_id = self._index_for("GemEffects.dat64", "Id")
        by_name = None
        effects = []
        missing = []
        for name in names:
            if matches := by_id.get(name):
                effects.extend(matches)
                continue
            if by_name is None:
                by_name = defaultdict(list)
                for gem in self.rr["SkillGems.dat64"]:
                    if base_item := gem["BaseItemType"]:
                        by_name[base_item["Name"].casefold()].extend(
                            effect for effect in gem["GemEffects"] if effect is not None
                        )
            if matches := by_name.get(name.casefold()):
                effects.extend(matches)
            else:
                missing.append(name)
        if missing:
            console("Gem names or effect IDs not found:\n" + "\n".join(missing), msg=Msg.warning)
        return effects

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
        r = ExporterResult()
        if not skills:
            return r
        gem_effect_indexes = [
            self._index_for("GemEffects.dat64", key) for key in self._GEM_EFFECT_COLUMNS
        ]
        skill_gem_index = self._index_for("SkillGems.dat64", "GemEffects")
        levels_index = self._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType")
        for skill in skills:
            data = OrderedDict()
            max_level = None
            gem_effect = next(
                (next(iter(index[skill])) for index in gem_effect_indexes if skill in index),
                None,
            )
            skill_gem = (
                next(iter(skill_gem_index.get(gem_effect, ())), None) if gem_effect else None
            )
            if gem_effect and gem_effect["SupportText"]:
                data["gem_description"] = parser.process_keywords(
                    "<br>".join(gem_effect["SupportText"].splitlines())
                )
            if skill_gem:
                if not parsed_args.allow_skill_gems:
                    console(
                        f'Skipping skill gem skill "{game_id(skill)}" at row {skill.rowid}',
                        msg=Msg.warning,
                    )
                    continue
                levels = levels_index.get(skill_gem["ItemExperienceType"], ())
                max_level = len(levels) if levels else None

            try:
                self._skill(
                    gra_eff=skill,
                    infobox=data,
                    parsed_args=parsed_args,
                    max_level=max_level,
                    skill_gem=skill_gem,
                    gem_effect=gem_effect,
                )
            except Exception:
                console(
                    f'Error when parsing skill "{game_id(skill)}" at {skill.rowid}:', msg=Msg.error
                )
                console(traceback.format_exc(), msg=Msg.error)
                continue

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
