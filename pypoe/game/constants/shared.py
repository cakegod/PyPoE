"""Game constants whose values agree across both clients."""

from __future__ import annotations

from enum import Enum
from typing import ClassVar, TypeVar, final

from pypoe.support.enums import NumericEnum, NumericEnumMeta

_EnumT = TypeVar("_EnumT", bound=Enum)

__all__ = [
    "BETRAYAL_UPGRADE_SLOTS",
    "COMMON_MOD_TRANSLATIONS",
    "DELVE_UPGRADE_TYPE",
    "GAME_MODES",
    "MOD_MAX_STATS",
    "MOD_SELL_PRICES",
    "MOD_STATS_RANGE",
    "MOD_STAT_COLUMNS",
    "PASSIVE_SKILL_TYPES",
    "RARITY",
    "SOCKET_COLOUR",
    "WORDLISTS",
    "BetrayalUpgradeSlots",
    "DelveUpgradeType",
    "GameModes",
    "PassiveSkillTypes",
    "SocketColour",
    "named_enum_member",
]


def named_enum_member(
    cls: type[_EnumT], identifier: int, lower: str, **attributes: object
) -> _EnumT:
    obj = object.__new__(cls)
    for name, value in {
        "_value_": identifier,
        "id": identifier,
        "name_lower": lower,
        **attributes,
    }.items():
        setattr(obj, name, value)
    return obj


MOD_MAX_STATS = 8
MOD_STATS_RANGE = range(1, MOD_MAX_STATS + 1)
# PoE 1 key, PoE 2 key and the bounds of the same physical slot.
MOD_STAT_COLUMNS = tuple(
    (f"StatsKey{i}", f"Stat{i}", f"Stat{i}Min", f"Stat{i}Max") for i in MOD_STATS_RANGE
)


class BetrayalUpgradeSlots(NumericEnum):
    """BetrayalUpgrades.dat equipment slots."""

    HELMET = 0
    BOOTS = 1
    GLOVES = 2
    BACK = 3
    WEAPON = 4
    NONE = 5


@final
class SocketColour(Enum):
    """Socket colours have both a single-letter code and a numeric ID."""

    # IDs are from CharacterStartItems.dat->Sockets and game testing
    R = ("R", 1)
    G = ("G", 2)
    B = ("B", 3)
    # The numeric ID for white is unconfirmed.
    W = ("W", 4)
    RED = R
    GREEN = G
    BLUE = B
    WHITE = W

    char: ClassVar[str]
    id: ClassVar[int]

    def __new__(cls, char: str, identifier: int) -> SocketColour:
        obj = object.__new__(cls)
        obj._value_ = char
        object.__setattr__(obj, "char", char)
        object.__setattr__(obj, "id", identifier)
        return obj


@final
class RARITY(Enum, metaclass=NumericEnumMeta):
    """Item rarity, including its numeric code, lower-case name and colour."""

    id: ClassVar[int]
    name_lower: ClassVar[str]
    colour: ClassVar[str]

    NORMAL = (0, "normal", "white")
    MAGIC = (1, "magic", "blue")
    RARE = (2, "rare", "yellow")
    UNIQUE = (3, "unique", "brown")
    ANY = (5, "any", "any")

    def __new__(cls, identifier: int, lower: str, colour: str) -> RARITY:
        return named_enum_member(cls, identifier, lower, colour=colour)


class WORDLISTS(NumericEnum):
    """Wordlists.dat categories for item and monster names."""

    ITEM_PREFIX = 1
    ITEM_SUFFIX = 2
    MONSTER_PREFIX = 3
    MONSTER_SUFFIX = 4
    MONSTER_TITLE = 5
    UNIQUE_ITEM = 6
    STRONGBOX_PREFIX = 7
    STRONGBOX_SUFFIX = 8
    ESSENCE = 9
    TEST = 10
    VILLAGER_PREFIX = 11
    VILLAGER_SUFFIX = 12
    MERCENARY_PREFIX = 13
    MERCENARY_SUFFIX = 14


class DelveUpgradeType(NumericEnum):
    """Upgrade categories from DelveUpgradeType.dat."""

    SULPHITE_CAPACITY = 0
    FLARE_CAPACITY = 1
    DYNAMITE_CAPACITY = 2
    LIGHT_RADIUS = 3
    FLARE_RADIUS = 4
    DYNAMITE_RADIUS = 5
    UNKNOWN = 6
    DYNAMITE_DAMAGE = 7
    DARKNESS_RESISTANCE = 8
    FLARE_DURATION = 9

    SULFITE_CAPACITY = SULPHITE_CAPACITY


class PassiveSkillTypes(NumericEnum):
    CHARACTER = 0
    ATLAS = 1
    GENESIS = 2


class GameModes(NumericEnum):
    ALL = 0
    NORMAL = 1
    RUTHLESS = 2


COMMON_MOD_TRANSLATIONS = {
    "MONSTER": "monster_stat_descriptions.csd",
    "CHEST": "chest_stat_descriptions.csd",
    "AREA": "map_stat_descriptions.csd",
    "ATLAS": "atlas_stat_descriptions.csd",
    "LEAGUESTONE": "leaguestone_stat_descriptions.csd",
    "DELVE_AREA": "map_stat_descriptions.csd",
    "MAP_DEVICE": "map_stat_descriptions.csd",
    "CRAFTED": "map_stat_descriptions.csd",
    "HEIST_NPC": "heist_equipment_stat_descriptions.csd",
    "SENTINEL": "sentinel_stat_descriptions.csd",
}


def _price(quantity: int, *currencies: str) -> dict[str, int]:
    return {f"Metadata/Items/Currency/{name}": quantity for name in currencies}


# Vendor prices stopped shipping with the client in 3.5.0.
MOD_SELL_PRICES = {
    "Low": _price(1, "CurrencyRerollMagicShard"),
    "Medium": _price(3, "CurrencyRerollMagicShard"),
    "High": _price(5, "CurrencyRerollMagicShard"),
    "VeryHigh": _price(7, "CurrencyRerollMagicShard"),
    "Special": _price(1, "CurrencyUpgradeToRareShard"),
    "UniqueLow": _price(2, "CurrencyUpgradeToRareShard"),
    "UniqueMedium": _price(4, "CurrencyUpgradeToRareShard"),
    "UniqueHigh": _price(6, "CurrencyUpgradeToRareShard"),
    "UniqueVeryHigh": _price(8, "CurrencyUpgradeToRareShard"),
    "Kingmaker": _price(1, "CurrencyUpgradeMagicToRare"),
    "BreachFire": _price(3, "CurrencyBreachFireShard"),
    "BreachCold": _price(3, "CurrencyBreachColdShard"),
    "BreachLightning": _price(3, "CurrencyBreachLightningShard"),
    "BreachPhysical": _price(3, "CurrencyBreachPhysicalShard"),
    "BreachChaos": _price(3, "CurrencyBreachChaosShard"),
    "BreachFireUnleashed": _price(10, "CurrencyBreachFireShard"),
    "BreachColdUnleashed": _price(10, "CurrencyBreachColdShard"),
    "BreachLightningUnleashed": _price(10, "CurrencyBreachLightningShard"),
    "BreachPhysicalUnleashed": _price(10, "CurrencyBreachPhysicalShard"),
    # The client spells this entry "Breash".
    "BreashChaosUnleashed": _price(10, "CurrencyBreachChaosShard"),
    "DelveFossilSellPrice1": _price(3, "CurrencyRerollRare"),
    "DelveFossilSellPrice2": _price(1, "CurrencyAddModToRare"),
    "DelveFossilSellPrice3": _price(5, "CurrencyUpgradeToRare"),
    "DelveFossilSellPrice4": {"Metadata/Items/DivinationCards/DivinationCardDeck": 3},
    "DelveFossilSellPrice5": _price(
        5,
        "CurrencyIdentification",
        "CurrencyUpgradeToRare",
        "CurrencyUpgradeRandomly",
        "CurrencyUpgradeToMagic",
        "CurrencyRerollMagic",
    ),
    "DelveFossilSellPrice6": _price(5, "CurrencyRhoaFeather"),
    "DelveFossilSellPrice7": _price(
        1,
        "CurrencyWeaponQuality",
        "CurrencyIdentification",
        "CurrencyRerollRare",
        "CurrencyArmourQuality",
        "CurrencyUpgradeToRare",
        "CurrencyUpgradeRandomly",
        "CurrencyPassiveRefund",
        "CurrencyUpgradeToMagic",
        "CurrencyRerollMagic",
        "CurrencyConvertToNormal",
        "CurrencyAddModToMagic",
        "CurrencyPortal",
        "CurrencyFlaskQuality",
        "CurrencyGemQuality",
        "CurrencyRerollSocketColours",
        "CurrencyRerollSocketLinks",
        "CurrencyRerollSocketNumbers",
        "CurrencyMapQuality",
        "CurrencyCorrupt",
    ),
    "DelveFossilSellPrice8": _price(2, "CurrencyDuplicateShard"),
    "DelveFossilSellPrice9": _price(5, "CurrencyCorruptMonolith"),
    "VaalLegionJewel": {},
    "KaruiLegionJewel": {},
    "MarakethLegionJewel": {},
    "TemplarLegionJewel": {},
    "EternalEmpireLegionJewel": {},
}


# Compatibility aliases for the legacy UPPER_CASE class names.
BETRAYAL_UPGRADE_SLOTS = BetrayalUpgradeSlots
SOCKET_COLOUR = SocketColour
DELVE_UPGRADE_TYPE = DelveUpgradeType
PASSIVE_SKILL_TYPES = PassiveSkillTypes
GAME_MODES = GameModes
