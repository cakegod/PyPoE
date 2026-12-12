"""
Wiki Export Handler

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/poe2wiki/parser.py                            |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Base classes and related functions for Wiki Export Handlers.

Agreement
===============================================================================

See PyPoE/LICENSE

Documentation
===============================================================================

Classes
-------------------------------------------------------------------------------

.. autoclass:: BaseParser

.. autoclass:: WikiCondition

.. autoclass:: TagHandler

Functions
-------------------------------------------------------------------------------

.. autofunction:: find_template

.. autofunction:: format_result_rows

.. autofunction:: make_inter_wiki_links

.. autofunction:: parse_and_handle_description_tags
"""

# =============================================================================
# Imports
# =============================================================================

import re
import warnings
from functools import partial
from math import copysign

from PyPoE.cli.exporter.poe2wiki import TARGET
from PyPoE.cli.exporter.settings import get_default_config
from PyPoE.cli.exporter.util import open_game_data
from PyPoE.cli.exporter.wiki_common.parser import WikiParser
from PyPoE.cli.exporter.wiki_common.templates import (
    DEFAULT_INDENT,
    WikiCondition,
    apply_simple_column_map,
    find_template,
    format_result_rows,
)
from PyPoE.poe import poe2constants as constants
from PyPoE.poe.file.translations import MissingIdentifierWarning
from PyPoE.poe.sim.mods import get_mod_translation_file
from PyPoE.poe.text import parse_description_tags

# =============================================================================
# Globals
# =============================================================================

__all__ = [
    "DEFAULT_INDENT",
    "BaseParser",
    "WikiCondition",
    "TagHandler",
    "find_template",
    "format_result_rows",
    "make_inter_wiki_links",
    "parse_and_handle_description_tags",
    "process_keywords",
    "strip_keywords",
    "apply_simple_column_map",
]


class BaseParser(WikiParser):
    target = TARGET

    def _tag_handler(self):
        return TagHandler(self.rr)

    def process_keywords(self, text):
        return process_keywords(text, rr=self.rr)

    def _get_stats(self, stats=None, values=None, mod=None, translation_file=None):
        if translation_file is None:
            if mod is None:
                raise ValueError(
                    "Can not automatically determine translation file if mod is not set"
                )
            else:
                translation_file = get_mod_translation_file(mod, constants)
        if stats is None or values is None:
            if mod is None:
                raise ValueError("Mod must be set if any of stats or values aren't set")
            else:
                stats = []
                values = []
                for i in constants.MOD_STATS_RANGE:
                    k = mod["StatsKey%s" % i]
                    if k is None:
                        continue

                    stat = k["Id"]
                    value = mod["Stat%sMin" % i], mod["Stat%sMax" % i]

                    if value[0] == 0 and value[1] == 0:
                        continue

                    stats.append(stat)
                    values.append(value)
        if mod is not None:
            values = dict(
                (stat, self._fix_sign(value, mod["Id"], stat)) for stat, value in zip(stats, values)
            )

        result = self.tc[translation_file].get_translation(
            stats,
            values,
            full_result=True,
            lang=self.lang,
        )
        out = []

        if mod and mod["Domain"] == constants.MOD_DOMAIN.MONSTER:
            default = self.tc["stat_descriptions.csd"].get_translation(
                result.source_ids, result.source_values, full_result=True, lang=self.lang
            )
            temp_ids = []
            temp_trans = []

            for i, tr in enumerate(default.found):
                for j, tr2 in enumerate(result.found):
                    if tr.ids != tr2.ids:
                        continue

                    r1 = tr.get_language(self.lang).format_string(default.values[i])
                    r2 = tr2.get_language(self.lang).format_string(result.values[j])
                    if r1 and r2 and r1[0] != r2[0]:
                        temp_trans.append(self._format_detailed(r1[0], r2[0]))
                    elif r2 and r2[0]:
                        temp_trans.append(self._format_hidden(r2[0]))
                    temp_ids.append(tr.ids)

                is_missing = False
                for tid in tr.ids:
                    if tid in result.missing_ids:
                        is_missing = True
                        break

                if not is_missing:
                    continue

                r1 = tr.get_language(self.lang).format_string(default.values[i])
                if r1 and r1[0]:
                    temp_trans.append(self._format_hidden(r1[0]))
                    temp_ids.append(tr.ids)

                for tid in tr.ids:
                    try:
                        i = result.missing_ids.index(tid)
                    except ValueError:
                        continue
                    del result.missing_ids[i]
                    del result.missing_values[i]

            index = 0
            for i, tr in enumerate(result.found):
                try:
                    index = temp_ids.index(tr.ids)
                except ValueError:
                    temp_ids.insert(index, tr.ids)
                    temp_trans.insert(
                        index,
                        self._link(tr.get_language(self.lang).format_string(result.values[i])[0]),
                    )
                else:
                    pass

            for line in temp_trans:
                if line:
                    out.append(line)
        else:
            for i, line in enumerate(result.lines):
                if line:
                    # Append "(Hidden)" to custom hidden stats
                    if "custom_hidden" in result.extra_strings[i]:
                        line = self._format_custom_hidden(line)

                    out.append(self._link(line))

        # Warn about missing translations
        if result.missing_ids:
            warnings.warn(
                f'Mod {mod["Id"] if mod is not None else "??"}: Missing translations for ids'
                f" {result.missing_ids} and values {result.missing_values}",
                MissingIdentifierWarning,
            )

        finalout = []
        for line in out:
            if "\n" in line:
                # By request differentiate between breaks from the source file
                # and different stats
                finalout.append("<br>".join(line.split("\n")))
            else:
                finalout.append(line)

        return finalout

    _INVERTED_STAT_SIGNS = {
        "base_maximum_life": -1,
        "base_maximum_mana": -1,
        "base_maximum_energy_shield": -1,
        "base_cold_damage_resistance_%": -1,
        "base_fire_damage_resistance_%": -1,
        "base_lightning_damage_resistance_%": -1,
        "base_mana_cost_+_with_non_channelling_skills": +1,
        "base_mana_cost_+_with_channelling_skills": +1,
        "base_minimum_endurance_charges": -1,
        "base_minimum_frenzy_charges": -1,
        "base_minimum_power_charges": -1,
    }

    def _fix_sign(self, values: tuple[int, int], mod_id: str, stat: str):
        if "Inverted" in mod_id and stat in self._INVERTED_STAT_SIGNS:
            sign = self._INVERTED_STAT_SIGNS[stat]
            return int(copysign(values[0], sign)), int(copysign(values[1], sign))
        else:
            return values


class TagHandler:
    """
    Provides tag handlers for use with :func:`parse_description_tags`

    Parameters
    ----------
    tag_handlers : dict[str, callable]
        dictionary containing tags and a callable function for passing to
        :func:`parse_description_tags`
    """

    _IL_FORMAT = "{{il|html=|%s}}"
    _C_FORMAT = "{{c|%s|%s}}"

    # Language should not be necessary as we are checking Words.dat['Text'],
    # while the translated name is in Text2
    UNIQ_FORMATS = {}

    CUSTOM_LINKS = {}

    def __init__(self, rr):
        """
        Parameters
        ----------
        rr : RelationalReader
            RelationalReader instance to use when looking up whether items are
            'real' for linking purposes
        """
        self.rr = rr
        self.rr["BaseItemTypes.dat64"].build_index("Name")
        self.rr["Words.dat64"].build_index("Text")

        self.tag_handlers = {}
        for key, func in self.__class__.tag_handlers.items():
            self.tag_handlers[key] = partial(func, self)

    def _check_link(self, string):
        if string in self.CUSTOM_LINKS:
            return self.CUSTOM_LINKS[string]
        if any(category["Text"] == string for category in self.rr["ItemClassCategories.dat64"]):
            return "[[%s]]" % string
        items = self.rr["BaseItemTypes.dat64"].index["Name"][string]
        if items:
            if len(items) > 1:
                return "[[%s]]" % string
            else:
                string = self._IL_FORMAT % string
        return string

    def _basic_handler(self, hstr, parameter, tid):
        return self._C_FORMAT % (tid, hstr)

    def _default_handler(self, hstr, parameter, tid):
        return self._C_FORMAT % (tid, self._check_link(hstr))

    def _link_handler(self, hstr, parameter, tid):
        return self._C_FORMAT % (tid, "[[%s]]" % hstr)

    def _unique_handler(self, hstr, parameter):
        words = self.rr["Words.dat64"].index["Text"][hstr]
        if words and words[0]["Wordlist"] == constants.WORDLISTS.UNIQUE_ITEM:
            # Check whether unique item name clashes with base item name
            items = self.rr["BaseItemTypes.dat64"].index["Name"][hstr]
            if len(items) > 0:
                hstr = "[[%s]]" % hstr
            elif hstr in self.UNIQ_FORMATS:
                hstr = self.UNIQ_FORMATS[hstr] % hstr
            else:
                hstr = self._IL_FORMAT % hstr
        else:
            hstr = self._check_link(hstr)
        return self._C_FORMAT % ("unique", hstr)

    def _currency_handler(self, hstr, parameter):
        if "x " in hstr:
            s = hstr.split("x ", maxsplit=1)
            return self._C_FORMAT % ("currency", "%sx %s" % (s[0], self._check_link(s[1])))
        else:
            return self._default_handler(hstr, parameter, "currency")

    def _pass_through_handler(self, hstr, parameter):
        return hstr

    def _italic_handler(self, hstr, parameter):
        return "''%s''" % hstr

    tag_handlers = {
        "normal": partial(_default_handler, tid="normal"),
        "default": partial(_default_handler, tid="default"),
        "augmented": partial(_default_handler, tid="augmented"),
        "enchanted": partial(_default_handler, tid="enchanted"),
        "size": _pass_through_handler,
        "smaller": _pass_through_handler,
        "gemitem": partial(_default_handler, tid="gem"),
        "currencyitem": _currency_handler,
        "whiteitem": partial(_default_handler, tid="white"),
        "magicitem": partial(_default_handler, tid="magic"),
        "rareitem": partial(_default_handler, tid="rare"),
        "uniqueitem": _unique_handler,
        "divination": partial(_default_handler, tid="divination"),
        "corrupted": partial(_link_handler, tid="corrupted"),
        "fractured": partial(_link_handler, tid="fractured"),
        "i": _italic_handler,
        "italic": _italic_handler,
    }


def make_inter_wiki_links(string):
    """PoE 2 links are resolved from keywords rather than inferred from plain text."""
    return string


_KEYWORD_LINK_MAP = {
    # Keyword:
    #   default (string): Replace the default link that is the title/term by default.
    #   links (list): Optional links can be either strings or tuples ("text to check", "link").
    #     A tuple is useful for linking to sections on a page.
    #     Longer versions are not needed if the short is added or default.
    #     eg. if default is Hit then Hits -> [[Hit]]s, Hitting -> [[Hit]]ting.
    #   no_link (bool): Wheter keyword should not be linked to anywhere.
    #
    # NOTE: This is used by lua module exported for keywords.
    #       Any changes to the structure should be reflected in the wiki Module:Keyword.
    "Abyssalify": {
        "default": "Desecrated modifier",
        "links": [
            "Desecrate",
        ],
    },
    "Accuracy": {
        "links": [
            "Accurate",
        ],
    },
    "Aftershock": {
        "default": "Aftershock",
    },
    "Ailments": {
        "default": "Ailment",
    },
    "AilmentSpread": {
        "default": "Spread",
    },
    "AilmentThreshold": {
        "default": "Ailment",
        "links": [
            "Ailment Threshold",
        ],
    },
    "Allies": {
        "default": "Ally",
        "links": [
            "Allied",
            "Allies",
        ],
    },
    "Ammunition": {
        "default": "Ammunition",
        "links": [
            "Crossbow Ammunition Skill",
            "Ammunition Skill",
        ],
    },
    "AncestralBoost": {
        "links": [
            "Ancestrally Boosted",
        ],
    },
    "ArcaneSurge": {},
    "Archon": {
        "default": "Archon",
    },
    "ArmourBreak": {
        "links": [
            "Armour Break",
            "Armour Broken",
            "Break Armour",
            "Breaks Armour",
            "Breaking Armour",
            "Broken Armour",
            "Fully Armour Broken",
            "Fully Break",
            "Fully Broken Armour",
            "Fully Breaking Armour",
            "Fully Broken",
            "Break",
        ],
    },
    "ArmourOverbreak": {
        "default": "Armour Break",
    },
    "ArmouredShield": {
        "default": "Shield",
        "links": [
            "Armoured Shield",
        ],
    },
    "ArtificersOrb": {},
    "Attributes": {
        "default": "Attribute",
        "links": [
            "attribute",
        ],
    },
    "Attack": {
        "default": "Attack",
    },
    "Aura": {
        "default": "Aura",
    },
    "Axe": {
        "default": "Axe",
    },
    "AzmeriSpirit": {
        "default": "Azmerian wisp",
        "links": [
            "Azmerian Wisp",
            "Azmeri Spirit",
        ],
    },
    "Banner": {
        "default": "Banner",
        "links": [
            "Banner Skill",
        ],
    },
    "Bleeding": {
        "default": "Bleed",
        "links": [
            "Bleeding",
        ],
    },
    "BloodLoss": {},
    "BlueFlamesOfChayula": {
        "default": "Blue Flame of Chayula",
        "links": [
            "Blue Flames of Chayula",
        ],
    },
    "BooleanDamageRoll": {
        "default": "Damage",
    },
    "Bow": {
        "default": "Bow",
    },
    "BrokenStance": {},
    "Buckler": {
        "default": "Buckler",
    },
    "BuffEffect": {
        "default": "Buff",
    },
    "BuffMagnitude": {
        "default": "Magnitude",
    },
    "Burning": {
        "default": "Ignite",
        "links": [
            "Burn",
        ],
    },
    "Catalyst": {
        "default": "Catalyst",
    },
    "Channelling": {
        "links": [
            "Channelled",
        ],
    },
    "ChaosOrb": {},
    "Charges": {
        "default": "Charge",
        "links": [
            "Endurance Charge",
            "Frenzy Charge",
            "Power Charge",
        ],
    },
    "Charm": {
        "default": "Charm",
    },
    "ChilledGround": {},
    "Conditional": {
        "default": "Conditional",
        "links": [
            "Condition",
        ],
    },
    "ConsecratedGround": {},
    "ContainsAbyss": {},
    "ContainsBreach": {},
    "ContainsDelirium": {},
    "ContainsExpedition": {},
    "ContainsIrradiated": {},
    "ContainsRitual": {},
    "CooldownRecovery": {
        "default": "Cooldown",
        "links": [
            "Cooldown Recovery Rate",
            "Cooldowns Recover",
        ],
    },
    "Corpse": {
        "default": "Corpse",
    },
    "Corrupted": {
        "default": "Corrupted",
    },
    "CorruptedBlood": {},
    "Command": {
        "default": "Command",
    },
    "Companion": {
        "default": "Companion",
    },
    "Conversion": {
        "default": "Damage conversion",
        "links": [
            "Damage Conversion",
        ],
    },
    "Critical": {
        "default": "Critical hit",
        "links": [
            "Critical",
            "Critical Hit",
            "Critical Hit Chance",
            "Critically Hit",
            "Critically hit",
        ],
    },
    "CriticalDamageBonus": {},
    "CriticalWeakness": {},
    "Crossbow": {
        "default": "Crossbow",
    },
    "CrushingBlow": {
        "links": [
            "Crushing Blow",
        ],
    },
    "CullingStrike": {
        "default": "Culling strike",
        "links": [
            "Cull",
            "Culling Strike",
        ],
    },
    "Curse": {
        "default": "Curse",
    },
    "Dagger": {
        "default": "Dagger",
    },
    "DamageTypes": {
        "default": "Damage type",
        "links": [
            "Damage Type",
        ],
    },
    "DamagingAilments": {
        "links": [
            "Damaging Ailment",
        ],
    },
    "Debuff": {
        "default": "Debuff",
    },
    "DetonationTime": {
        "links": [
            "Detonate",
            "Detonation",
        ],
    },
    "Detonator": {
        "default": "Detonator",
        "links": [
            "Detonator Skill",
        ],
    },
    "DistilledEmotion": {
        "default": "Liquid emotion",
        "links": [
            "Liquid Emotion",
        ],
    },
    "DualWield": {
        "default": "Dual wielding",
        "links": [
            "Dual Wielding",
        ],
    },
    "EasyTargetDebuff": {},
    "Electrocute": {
        "default": "Electrocute",
        "links": [
            "Electrocution",
        ],
    },
    "ElementalAilments": {
        "default": "Elemental ailment",
        "links": [
            "Ailment",
            "Elemental Ailment",
        ],
    },
    "ElementalDamage": {
        "default": "Elemental damage",
        "links": [
            "Elemental",
            "Elemental Damage",
            "Elemental Hit Damage",
        ],
    },
    "ElementalGround": {
        "default": "Ground surface",
        "links": [
            "Elemental Ground Surfaces",
        ],
    },
    "ElementalInfusion": {
        "default": "Infusion",
        "links": [
            "Elemental Infusion",
            "Infused",
        ],
    },
    "Empowered": {
        "default": "Empowered skill",
        "links": [
            "Empower",
            "Empowered Skill",
        ],
    },
    "EnergyShield": {},
    "EnergyShieldLeech": {
        "default": "Energy shield leech",
        "links": [
            "Energy Shield Leech",
            "Energy Shield leech",
            "Leech Energy Shield",
            "Leech",
        ],
    },
    "EquipArmour": {
        "default": "Armour (equipment)",
        "links": [
            "Equippable Armour",
        ],
    },
    "ESRecharge": {
        "default": "Energy Shield",
        "links": [
            "Energy Shield Recharge",
        ],
    },
    "ESRechargeRate": {
        "default": "Energy Shield",
        "links": [
            "Energy Shield Recharge Rate",
        ],
    },
    "Essence": {
        "default": "Essence (encounter)",
    },
    "Evasion": {
        "links": [
            "Evasion Rating",
        ],
    },
    "ExpectedKnockback": {
        "links": [
            "Expected knockback",
        ],
    },
    "Exposure": {},
    "FasterESRechargeStart": {
        "default": "Energy Shield",
        "links": [
            "Faster Start of Energy Shield Recharge",
        ],
    },
    "FinalStrike": {},
    "Flail": {
        "default": "Flail",
    },
    "Flask": {
        "default": "Flask",
        "links": [
            "flask",
        ],
    },
    "FlameArchon": {
        "default": "Archon",
        "links": [
            "Flame Archon",
        ],
    },
    "FlamesOfChayula": {
        "links": [
            "Flame Of Chayula",
            "Flames Of Chayula",
            "Flames of Chayula",
        ],
    },
    "Focus": {
        "default": "Focus",
        "links": [
            "Foci",
        ],
    },
    "ForksCrit": {},
    "Freeze": {
        "links": [
            "Freezing",
        ],
    },
    "Grenade": {
        "default": "Grenade",
        "links": [
            "Grenade Skill",
        ],
    },
    "Hazard": {
        "default": "Hazard",
    },
    "HeavyStun": {
        "links": [
            "Heavily Stun",
        ],
    },
    "HeavyStunPlayer": {
        "default": "Heavy Stun",
        "links": [
            "Heavily Stun",
        ],
    },
    "HitDamage": {
        "default": "Hit",
        "links": [
            "Damaging Hit",
            "Damaging hit",
            "Hit Damage",
        ],
    },
    "IceArchon": {
        "default": "Archon",
        "links": [
            "Ice Archon",
        ],
    },
    "IceCrystals": {
        "default": "Ice Crystal",
    },
    "IceFragment": {
        "default": "Ice Fragment",
    },
    "Ignite": {
        "links": [
            "Igniting",
        ],
    },
    "IgnitedGround": {},
    "IgnoreResistances": {},
    "Invoke": {
        "default": "Invocation",
        "links": [
            "Invoke",
            "Invoking",
        ],
    },
    "ItemRarity": {
        "default": "Rarity",
        "links": [
            "Normal",
            "Rare",
            "Magic",
            "Unique",
        ],
    },
    "JaggedGround": {},
    "KillingBlow": {
        "default": "Kill",
        "links": [
            "Killing Blow",
        ],
    },
    "Knockback": {
        "links": [
            "Knock Back",
            "Knock back",
            "Knocking Back",
        ],
    },
    "LifeLeech": {
        "links": [
            "Leech Life",
            "Leech",
        ],
    },
    "LifeLoss": {},
    "LightningAilment": {
        "default": "Lightning Ailment",
        "links": [
            "Lightning ailment",
        ],
    },
    "LightningArchon": {
        "default": "Archon",
        "links": [
            "Lightning Archon",
        ],
    },
    "LightStun": {},
    "Logbook": {
        "default": "Logbook",
    },
    "LowLife": {},
    "Mace": {"default": "Mace"},
    "ManaLeech": {
        "links": [
            "Leech Mana",
            "Leech",
        ],
    },
    "MarkofAbyssalLord": {},
    "MartialWeapon": {
        "links": [
            "Martial Weapon",
            "Martial weapon",
            "martial weapon",
        ],
    },
    "MaximumResistances": {
        "default": "Maximum Resistance",
        "links": [
            "Maximum Resistance",
            "Maximum Fire Resistance",
            "Maximum Cold Resistance",
            "Maximum Lightning Resistance",
            "Maximum Chaos Resistance",
        ],
    },
    "Meta": {
        "default": "Meta Gem",
    },
    "MinionDeath": {
        "default": "Minion death",
    },
    "Minion": {
        "default": "Minion",
    },
    "MoltenFissure": {
        "default": "Molten fissure",
        "links": [
            "Molten Fissure",
        ],
    },
    "MonsterCategory": {
        "default": "Monster category",
        "links": [
            "Monster Category",
        ],
    },
    "MonsterModifiers": {
        "default": "Monster modifier",
        "links": [
            "Monster Modifier",
        ],
    },
    "NonDamagingAilments": {
        "links": [
            "Non-Damaging Ailment",
        ],
    },
    "Offering": {
        "default": "Offering",
        "links": [
            "Offering Skill",
        ],
    },
    "OilGround": {
        "default": "Oiled ground",
        "links": [
            "Oil Ground",
            "Oil ground",
        ],
    },
    "Omen": {
        "default": "Omen",
    },
    "OrbOfAlchemy": {},
    "OrbOfAlteration": {},
    "OrbOfChance": {},
    "OrbOfTransmutation": {},
    "OvercappedBlock": {
        "links": [
            "Overcapped Block",
        ],
    },
    "ParriedDebuff": {
        "default": "Parry",
        "links": [
            "Parried",
            "Parried Debuff",
        ],
    },
    "Payoff": {
        "default": "Payoff",
        "links": ["Payoff Skill"],
    },
    "Penetration": {
        "links": [
            "Resistance Penetration",
        ],
    },
    "PerfectionBuff": {},
    "PerfectTiming": {
        "links": [
            "Perfectly Timing",
        ],
    },
    "Physical": {
        "default": "Physical",
        "links": [
            "Physical Damage",
            "Physical damage",
        ],
    },
    "PlayerPossessed": {
        "default": "Azmerian wisp",
    },
    "Tablet": {
        "default": "Precursor tablet",
        "links": [
            "Precursor Tablet",
        ],
    },
    "PrimedElectrocution": {},
    "PrimedFreeze": {},
    "PrimedPin": {},
    "PrimedStun": {},
    "PurpleFlamesOfChayula": {
        "links": [
            "Purple Flames of Chayul",
        ],
    },
    "Quality": {
        "links": [
            "quality",
        ],
    },
    "Quarterstaff": {
        "default": "Quarterstaff",
        "links": [
            "Quarterstaves",
        ],
    },
    "Quiver": {
        "default": "Quiver",
    },
    "RageLeech": {
        "links": [
            "Leech Rage",
            "Leech",
        ],
    },
    "Rarity": {
        "links": [
            "Normal",
            "Rare",
            "Magic",
            "Unique",
        ],
    },
    "RegalOrb": {},
    "RedFlamesOfChayula": {
        "default": "Red Flame of Chayula",
        "links": [
            "Red Flames of Chayula",
        ],
    },
    "Relic": {
        "default": "Relic",
    },
    "Remnant": {
        "default": "Remnant",
    },
    "Resistances": {
        "default": "Resistance",
        "links": [
            "Resistances",
            "Elemental Resistance",
            "Fire Resistance",
            "Cold Resistance",
            "Lightning Resistance",
            "Chaos Resistance",
        ],
    },
    "ResistedBy": {
        "default": "Resistance",
    },
    "Reviving": {},
    "RivenArmour": {},
    "RogueExile": {
        "links": [
            "Rogue Exiles",
        ],
    },
    "Rune": {
        "default": "Rune",
    },
    "RunicInscription": {},
    "Sacrifice": {
        "default": "Sacrifice (keyword)",
    },
    "Sanctified": {
        "default": "Sanctified",
    },
    "Sceptre": {
        "default": "Sceptre",
    },
    "Shield": {
        "default": "Shield",
    },
    "ShockedGround": {},
    "SkillSpeed": {},
    "Slam": {
        "default": "Slam",
    },
    "SoulEater": {},
    "SoulEaterMonster": {
        "default": "Soul Eater",
    },
    "Spear": {
        "default": "Spear",
    },
    "Spell": {
        "default": "Spell",
    },
    "SpiritOfTheBearPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "SpiritOfTheBoarPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "SpiritOfTheCatPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "SpiritOfTheOwlPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "SpiritOfTheOxPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "SpiritOfTheSerpentPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "SpiritOfTheStagPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "SpiritOfTheWolfPossessedPlayer": {
        "default": "Azmerian wisp",
    },
    "Staff": {
        "default": "Staff",
        "links": [
            "Staves",
        ],
    },
    "StatConversion": {
        "default": "Stat conversion",
        "links": [
            "Stat Conversion",
        ],
    },
    "StatGain": {
        "default": "Gain",  # Should be different
    },
    "StunThreshold": {
        "default": "Stun Threshold",
    },
    "SunderedArmour": {
        "default": "Sundered Armour",
    },
    "SupportGem": {
        "default": "Support Gem",
    },
    "SurpassChance": {
        "default": "Surpassing chance",
        "links": [
            "Surpass Chance",
            "Surpass chance",
            "Surpassing Chance",
        ],
    },
    "Sword": {
        "default": "Sword",
    },
    "Talisman": {
        "default": "Talisman",
    },
    "ThornsRetaliation": {
        "default": "Thorns",
        "links": [
            "Retaliate with Thorns",
        ],
    },
    "Total": {
        "no_link": True,
    },
    "TotalPlus": {
        "no_link": True,
    },
    "Totem": {
        "default": "Totem",
    },
    "Trap": {
        "default": "Trap",
    },
    "Trigger": {
        "default": "Trigger",
    },
    "UnboundFury": {},
    "UnholyMight": {},
    "Wand": {
        "default": "Wand",
    },
    "Warcry": {
        "default": "Warcry",
        "links": [
            "Warcries",
            "Warcry Skill",
        ],
    },
    "Waystone": {
        "default": "Waystone",
    },
    "WeaponSetPassiveSkillPoints": {},
    "WeaponSets": {
        "default": "Weapon set",
        "links": [
            "Weapon Set",
        ],
    },
    "Wells": {
        "default": "Well",
    },
    "Withered": {
        "links": [
            "Wither",
        ],
    },
    "WitheringGround": {},
}


def get_keywords_rr():
    """Fallback for using process_keywords outside a parser."""
    game_data = open_game_data(get_default_config(), target=TARGET)
    return game_data.relational_reader()


# NOTE: Any changes here should be reflected in the wiki Module:Keyword
#       to ensure 100% compatibility.
def process_keywords(text: str, *, rr=None):
    if "[DNT" in text or "[UNUSED" in text:
        # Don't treat these tags as keywords
        return text
    text = text.replace("\r", "").replace("\n", "<br>")

    def resolve_link(key, display):
        """Resolve link using the _KEYWORD_LINK_MAP structure."""
        info = _KEYWORD_LINK_MAP.get(key)

        nonlocal rr
        if rr is None:
            rr = get_keywords_rr()
        try:
            # TODO: Might need to handle keys with different capitalisation
            term = rr["KeywordPopups.dat64"].index["Id"][key]["Term"]
        except KeyError:
            term = key

        # Get keyword title as link
        # Usually better than e.g. "DamagingAilments"
        if not info:
            return term

        # No link at all
        if info.get("no_link"):
            return None

        # If default equals the display, it should take priority
        default_link = info.get("default")
        if default_link and display == default_link:
            return default_link

        # Collect all candidate matches with suffix lengths
        candidates = []
        links = info.get("links", [])
        # Try to match against defined links
        for entry in links:
            # Tuple: ("text to check", "link")
            if isinstance(entry, (list, tuple)):
                check_text, link = entry

                if display == check_text:
                    return link

                if display.startswith(check_text):
                    suffix = display[len(check_text) :]
                    if "'" not in suffix and " " not in suffix:
                        candidates.append((len(suffix), link))

            # String: direct link
            elif isinstance(entry, str):
                if display == entry:
                    return entry

                if display.startswith(entry):
                    suffix = display[len(entry) :]
                    if "'" not in suffix and " " not in suffix:
                        candidates.append((len(suffix), entry))

        # If we found candidates, pick the one with the shortest suffix
        if candidates:
            candidates.sort(key=lambda x: x[0])
            return candidates[0][1]

        # Fallback to default if provided
        if default_link:
            return default_link

        # Final fallback to keyword title
        return term

    def replace_match(match):
        raw = match.group(1)

        # ---------------------------------------------
        # Case 1: [keyword|Display text]
        # ---------------------------------------------
        if "|" in raw:
            key, display = raw.split("|", 1)
            link = resolve_link(key, display)

            # 1. No link available → plain display
            if not link:
                return display

            # 2. Exact match: [Key|Key]
            if key == display:
                return f"[[{display}]]"

            # 3. Suffix case: [Key|Keywords] where "words" = suffix
            if display.startswith(link):
                suffix = display[len(link) :]
                if "'" not in suffix and " " not in suffix:
                    return f"[[{link}]]{suffix}"

            # 4. Exact match 2 (link)
            if link == display:
                return f"[[{display}]]"

            # 5. Regular link formatting
            return f"[[{link}|{display}]]"

        # ---------------------------------------------
        # Case 2: [keyword] (no pipe)
        # ---------------------------------------------
        key = raw
        link = resolve_link(key, key)

        if not link:
            return key
        if "(" in link:
            return f"[[{link}|{key}]]"
        return f"[[{key}]]"

    return re.sub(r"(?<!\[)\[([^\[\]]+?)\](?!\])", replace_match, text)


def strip_keywords(text: str):
    def replace_keyword(match):
        content = match.group(1)
        return content.split("|", 1)[-1] if "|" in content else content

    return re.sub(r"\[(.+?)\]", replace_keyword, text)


def parse_and_handle_description_tags(rr, text):
    """
    Parses and handles description texts

    Parameters
    ----------
    rr : RelationalReader
        RelationalReader instance to pass to TagHandler when parsing
    text : str
        Text which to parse

    Returns
    -------
    str
        Parsed texts with wiki templates/links
    """
    return (
        parse_description_tags(text)
        .handle_tags(TagHandler(rr).tag_handlers)
        .replace("{0}", "#")  # Numerical placeholder
        .replace("\n", "<br>")
        .replace("\r", "")
    )
