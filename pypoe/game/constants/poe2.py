"""PoE 2 enums and mappings used to interpret game records."""

from __future__ import annotations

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
)
from pypoe.support.enums import NumericEnum

__all__ = [
    "BETRAYAL_UPGRADE_SLOTS",
    "DELVE_UPGRADE_TYPE",
    "GAME_MODES",
    "GEM_STYLES",
    "ITEM_VISUAL_COMPOSITIONS",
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
    "DelveUpgradeType",
    "GameModes",
    "GemStyles",
    "ItemVisualCompositions",
    "ModDomain",
    "ModGenerationType",
    "PassiveSkillSizes",
    "PassiveSkillTypes",
    "SocketColour",
]


class ModDomain(NumericEnum):
    """Modifier domains in PoE 2 since 1.0."""

    ITEM = 1
    FLASK = 2
    MONSTER = 3
    CHEST = 4
    STRONGBOX = 5
    AREA = 6
    SANCTUM_RELIC = 8
    CRAFTED = 10
    MISC = 11
    ATLAS = 12
    LEAGUESTONE = 13
    MAP_DEVICE = 15
    DUMMY = 16
    DELVE_AREA = 18
    SYNTHESIS_A = 19
    SYNTHESIS_GLOBALS = 20
    SYNTHESIS_BONUS = 21
    AFFLICTION_JEWEL = 22
    HEIST_AREA = 23
    HEIST_NPC = 24
    HEIST_TRINKET = 25
    WATCHSTONE = 26
    VEILED = 27
    DESECRATED = 28
    REFORGED = 29
    CONQUERORS = 30
    EXPEDITION_RELIC = 31
    SENTINEL = 33
    MEMORY_LINE = 34
    SANCTIFIED_RELIC = 35
    TABLET = 36
    ULTIMATUM_KEY = 37
    VAULT_KEY = 38
    INCURSION_LIMB = 39
    ASSASSIN_COIN = 40


# 1.0 inserted Reforged and Conquerors before Expedition, then added Assassin Coins.
MOD_DOMAIN_0_5 = NumericEnum(
    "MOD_DOMAIN_0_5",
    {
        domain.name: domain.value - 2 if domain >= ModDomain.EXPEDITION_RELIC else domain.value
        for domain in ModDomain
        if domain not in {ModDomain.REFORGED, ModDomain.CONQUERORS, ModDomain.ASSASSIN_COIN}
    },
)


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
    ESSENCE = 11
    BESTIARY = 13
    DELVE_AREA = 14
    SYNTHESIS_A = 15
    SYNTHESIS_GLOBALS = 16
    SYNTHESIS_BONUS = 17
    BLIGHT = 18
    MONSTER_AFFLICTION = 20
    EXPEDITION_LOGBOOK = 23
    SCOURGE_GIMMICK = 26
    INSTILLED = 33
    AZMERI_EMPOWERED_MONSTER = 34


MOD_TRANSLATION_MAP = {
    **COMMON_MOD_TRANSLATIONS,
    "STRONGBOX": "chest_stat_descriptions.csd",
    "SYNTHESIS_A": "map_stat_descriptions.csd",
    "SYNTHESIS_BONUS": "map_stat_descriptions.csd",
    "HEIST_AREA": "map_stat_descriptions.csd",
    "SANCTUM_RELIC": "sanctum_relic_stat_descriptions.csd",
    "EXPEDITION_RELIC": "expedition_relic_special_stat_descriptions.csd",
    "TABLET": "tablet_stat_descriptions.csd",
}


class PassiveSkillSizes(NumericEnum):
    ATTRIBUTE = 1
    SMALL = 2
    NOTABLE = 3
    KEYSTONE = 4


class ItemVisualCompositions(NumericEnum):
    DEFAULT = 0
    FLASK = 1
    DIVCARD = 2


class GemStyles(NumericEnum):
    UNUSED_1 = 1
    UNUSED_2 = 2
    DEFAULT = 3


# Compatibility aliases for the legacy UPPER_CASE class names.
MOD_DOMAIN = ModDomain
MOD_GENERATION_TYPE = ModGenerationType
PASSIVE_SKILL_SIZES = PassiveSkillSizes
ITEM_VISUAL_COMPOSITIONS = ItemVisualCompositions
GEM_STYLES = GemStyles
