"""PoE 1 enums and mappings used to interpret game records."""

from __future__ import annotations

from enum import Enum
from typing import ClassVar, final

from pypoe.game.constants.shared import (
    BETRAYAL_UPGRADE_SLOTS,
    COMMON_MOD_TRANSLATIONS,
    DELVE_UPGRADE_TYPE,
    GAME_MODES,
    MOD_MAX_STATS,
    MOD_SELL_PRICES,
    MOD_STATS_RANGE,
    PASSIVE_SKILL_TYPES,
    RARITY,
    SOCKET_COLOUR,
    WORDLISTS,
    BetrayalUpgradeSlots,
    DelveUpgradeType,
    GameModes,
    PassiveSkillTypes,
    SocketColour,
    named_enum_member,
)
from pypoe.support.enums import NumericEnum, NumericEnumMeta

__all__ = [
    "ATTRIBUTES",
    "BETRAYAL_UPGRADE_SLOTS",
    "CARD_ANIMATED_EFFECTS",
    "DELVE_UPGRADE_TYPE",
    "GAME_MODES",
    "GEM_STYLES",
    "ITEM_VISUAL_COMPOSITIONS",
    "LIFEFORCE_TYPES",
    "MAP_GENERATION",
    "MOD_DOMAIN",
    "MOD_GENERATION_TYPE",
    "MOD_MAX_STATS",
    "MOD_SELL_PRICES",
    "MOD_STATS_RANGE",
    "PASSIVE_SKILL_SIZES",
    "PASSIVE_SKILL_TYPES",
    "RARITY",
    "SOCKET_COLOUR",
    "WORDLISTS",
    "BetrayalUpgradeSlots",
    "CardAnimatedEffects",
    "DelveUpgradeType",
    "GameModes",
    "GemStyles",
    "ItemVisualCompositions",
    "LifeforceTypes",
    "MapGeneration",
    "ModDomain",
    "ModGenerationType",
    "PassiveSkillSizes",
    "PassiveSkillTypes",
    "SocketColour",
]


@final
class ATTRIBUTES(Enum, metaclass=NumericEnumMeta):
    id: ClassVar[int]
    name_lower: ClassVar[str]
    abbr_lower: ClassVar[str]
    colour: ClassVar[str]

    STRENGTH = (1, "strength", "str", "red")
    DEXTERITY = (2, "dexterity", "dex", "green")
    INTELLIGENCE = (3, "intelligence", "int", "blue")
    NONE = (4, "none", "none", "white")

    def __new__(cls, identifier: int, lower: str, abbr: str, colour: str) -> ATTRIBUTES:
        return named_enum_member(cls, identifier, lower, abbr_lower=abbr, colour=colour)


class MapGeneration(NumericEnum):
    ORIGINAL = 1
    THE_AWAKENING = 2
    ATLAS_OF_WORLDS = 3
    WAR_FOR_THE_ATLAS = 4


MAP_SERIES_GENERATION_MAP = {
    "Map": MapGeneration.ORIGINAL,
    "Map2": MapGeneration.THE_AWAKENING,
    "MapAtlas": MapGeneration.ATLAS_OF_WORLDS,
    "MapWorlds": MapGeneration.WAR_FOR_THE_ATLAS,
}


class ModDomain(NumericEnum):
    """Modifier domains in PoE 1."""

    ITEM = 1
    FLASK = 2
    MONSTER = 3
    CHEST = 4
    AREA = 5
    TEMPLAR_RELIC = 7
    CRAFTED = 9
    JEWEL = 10
    ATLAS = 11
    LEAGUESTONE = 12
    ABYSS_JEWEL = 13
    MAP_DEVICE = 14
    DUMMY = 15
    DELVE = 16
    DELVE_AREA = 17
    SYNTHESIS_A = 18
    SYNTHESIS_GLOBALS = 19
    SYNTHESIS_BONUS = 20
    AFFLICTION_JEWEL = 21
    HEIST_AREA = 22
    HEIST_NPC = 23
    HEIST_TRINKET = 24
    WATCHSTONE = 25
    VEILED = 26
    EXPEDITION_RELIC = 27
    UNVEILED = 28
    PRIMORDIAL_ALTAR = 29
    SENTINEL = 30
    MEMORY_LINES = 31
    SANCTUM_RELIC = 32
    CRUCIBLE_REMNANT = 33
    TINCTURE = 34
    AFFLICTION_CHARM = 35
    NECROPOLIS_MONSTER = 36
    MAP_RELIC = 37
    BREQUEL_GRAFT = 38
    DEEPWATER_CHART = 39
    DEEPWATER_BORDER = 40
    MERCENARY = 41
    DUCAT_CRAFTED = 42
    HARVEST_TREE = 43
    LEGION_MONOLITH = 44


class ModGenerationType(NumericEnum):
    """How a modifier is generated, e.g. as a prefix, a suffix or a unique effect."""

    PREFIX = 1
    SUFFIX = 2
    UNIQUE = 3
    NEMESIS = 4
    CORRUPTED = 5
    BLOODLINES = 6
    TORMENT = 7
    TEMPEST = 8
    TALISMAN = 9
    ENCHANTMENT = 10
    ESSENCE = 11
    BESTIARY = 13
    DELVE_AREA = 14
    SYNTHESIS_A = 15
    SYNTHESIS_GLOBALS = 16
    SYNTHESIS_BONUS = 17
    BLIGHT = 18
    BLIGHT_TOWER = 19
    MONSTER_AFFLICTION = 20
    FLASK_ENCHANTMENT_ENKINDLING = 21
    FLASK_ENCHANTMENT_INSTILLING = 22
    EXPEDITION_LOGBOOK = 23
    SCOURGE_BENEFIT = 24
    SCOURGE_DETRIMENT = 25
    SCOURGE_GIMMICK = 26
    SEARING_EXARCH_IMPLICIT = 28
    EATER_OF_WORLDS_IMPLICIT = 29
    CRUCIBLE_TREE = 31
    CRUCIBLE_TREE_MUTATION = 32
    AZMERI_EMPOWERED_MONSTER = 33
    NECROPOLIS_MONSTER = 34
    NECROPOLIS_DEVOTED_MONSTER = 35
    MEMORY_ALTAR = 36
    DEEPWATER_VOYAGE_PLANNER = 37


MOD_TRANSLATION_MAP = {
    **COMMON_MOD_TRANSLATIONS,
    "WATCHSTONE": "atlas_stat_descriptions.csd",
    "EXPEDITION_RELIC": "expedition_relic_stat_descriptions.csd",
    "PRIMORDIAL_ALTAR": "primordial_altar_stat_descriptions.csd",
    "TEMPLAR_RELIC": "sanctum_relic_stat_descriptions.csd",
    "TINCTURE": "tincture_stat_descriptions.csd",
    "MAP_RELIC": "atlas_relic_stat_descriptions.csd",
    "BREQUEL_GRAFT": "graft_stat_descriptions.csd",
    "DEEPWATER_CHART": "map_stat_descriptions.csd",
    "DEEPWATER_BORDER": "deepwater_implicit_stat_descriptions.csd",
    "HARVEST_TREE": "harvest_stat_descriptions.csd",
    "LEGION_MONOLITH": "legion_stat_descriptions.csd",
}


class PassiveSkillSizes(NumericEnum):
    ATTRIBUTE = 1
    SMALL = 2
    NOTABLE = 3
    KEYSTONE = 4
    ABYSS_SPECIAL_ASCENDANCY_NOTABLE = 5


class ItemVisualCompositions(NumericEnum):
    DEFAULT = 0
    FLASK = 1
    DIVCARD = 2
    GEM = 3


class GemStyles(NumericEnum):
    TRANSFIGURED_X = 1
    TRANSFIGURED_Y = 2
    TRARTHAN = 3
    EXCEPTIONAL = 4
    DEFAULT = 5


@final
class CardAnimatedEffects(Enum, metaclass=NumericEnumMeta):
    id: ClassVar[int]
    name_lower: ClassVar[str]

    SHAPER = (0, "shaper")
    ELDER = (1, "elder")
    CRUSADER = (2, "crusader")
    EYRIE = (3, "redeemer")
    BASILISK = (4, "hunter")
    ADJUDICATOR = (5, "warlord")
    ZANA = (6, "zana")

    def __new__(cls, identifier: int, lower: str) -> CardAnimatedEffects:
        return named_enum_member(cls, identifier, lower)


@final
class LifeforceTypes(Enum, metaclass=NumericEnumMeta):
    id: ClassVar[int]
    name_lower: ClassVar[str]

    WILD = (1, "wild")
    VIVID = (2, "vivid")
    PRIMAL = (3, "primal")
    SACRED = (4, "sacred")
    RANCOUR = (5, "rancour")

    def __new__(cls, identifier: int, lower: str) -> LifeforceTypes:
        return named_enum_member(cls, identifier, lower)


# Compatibility aliases for the legacy UPPER_CASE class names.
MAP_GENERATION = MapGeneration
MOD_DOMAIN = ModDomain
MOD_GENERATION_TYPE = ModGenerationType
PASSIVE_SKILL_SIZES = PassiveSkillSizes
ITEM_VISUAL_COMPOSITIONS = ItemVisualCompositions
GEM_STYLES = GemStyles
CARD_ANIMATED_EFFECTS = CardAnimatedEffects
LIFEFORCE_TYPES = LifeforceTypes
