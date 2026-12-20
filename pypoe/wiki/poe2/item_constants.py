"""PoE 2 item selection and naming exceptions, relative to Metadata/Items/."""

lazy from collections.abc import Iterator

from pypoe.wiki.gem_constants import GEM_ITEM_CLASSES
from pypoe.wiki.item_fields import COMMON_WEAPONS
from pypoe.wiki.item_rules import LEGACY_ITEMS, ItemRule, family, item_rules

# Only distinguish the implicit resistances in the local picker, never on the wiki.
DRAFT_SUFFIXES = {
    "Metadata/Items/Rings/FourRing13a": " (Fire and Cold)",
    "Metadata/Items/Rings/FourRing13b": " (Fire and Lightning)",
    "Metadata/Items/Rings/FourRing13c": " (Cold and Lightning)",
}

_ATLAS_BOOKS = (
    ("Generic", 15, "Crystalline Core of Knowledge"),
    ("UniqueMaps", 5, "Book of Unique Knowledge"),
    ("Pinnacle", 4, "Arbiter's Book of Knowledge"),
    ("Breach", 4, "Otherworldly Book of Knowledge"),
    ("Delirium", 4, "Deranging Book of Knowledge"),
    ("Ritual", 4, "Ritualistic Book of Knowledge"),
    ("Expedition", 4, "Runic Book of Knowledge"),
    ("Abyss", 4, "Lightless Book of Knowledge"),
    ("Boss", 5, "Vanquisher's Book of Knowledge"),
)


def _atlas_books() -> Iterator[tuple[str, ItemRule]]:
    # The first book targets the series page. Only certain generic books share its icon.
    for kind, last, title in _ATLAS_BOOKS:
        for i in range(1, last + 1):
            shared = kind != "Generic" or i in {1, 3, 6, 9, 12, 15}
            yield (
                f"QuestItems/SkillBooks/AtlasSkillBook{kind}{i}",
                ItemRule(
                    page=title if i == 1 else None, icon=title if shared else None, exclude=i != 1
                ),
            )


_BOOK = "Book of Specialisation"
_QUESTS = {
    "Act1/CrowbellSkillBook": ItemRule("The Crowbell", icon=_BOOK),
    "Act1/UnaSkillBook": ItemRule("The Lost Lute", icon=_BOOK, exclude=True),
    "Act2/SerpentClanCasterBossDrop": ItemRule(
        "Kabala, Constrictor Queen", icon=_BOOK, exclude=True
    ),
    "Act2/FinalLetterSkillBook": ItemRule("Tradition's Toll", icon=_BOOK, exclude=True),
    "Act3/QuadrillaSkillBook": ItemRule("Mighty Silverfist", icon=_BOOK, exclude=True),
    "Act4/BlindBeastSkillBook": ItemRule(icon=_BOOK),
    "Act4/YamaBossSkillBook": ItemRule("Yama The White", icon=_BOOK),
    "Interlude/FrozenPrisonerSkillBook": ItemRule(icon=_BOOK),
    "Interlude/IceTusksSkillBook": ItemRule("Howling Winds", icon=_BOOK),
    "Interlude/InterludePart2SkillBook": ItemRule("Clearing the Way", icon=_BOOK),
    "Interlude/InterludeFinalSkillBook": ItemRule("Interlude", icon=_BOOK),
    "Act1/ManorGargoyleDrop": ItemRule(""),
    "Act1/ManorGargoyleDropCruel": ItemRule("Cruel", icon="Candlemass' Essence"),
    "Act3/GoldIdol4": ItemRule(icon="Golden Idol"),
    "Act3/GoldIdol5": ItemRule(icon="Grand Idol"),
    "Act3/GoldIdol6": ItemRule(icon="Glorious Idol"),
    "Act3/SnakeLadyPotionConsumable4": ItemRule(icon="Venom Draught of Stone"),
    "Act3/SnakeLadyPotionConsumable5": ItemRule(icon="Venom Draught of the Veil"),
    "Act3/SnakeLadyPotionConsumable6": ItemRule(icon="Venom Draught of Clarity"),
}

_ELEMENTS = {"a": "Fire", "b": "Cold", "c": "Lightning"}

_TITLES = {
    **dict(_atlas_books()),
    **{f"QuestItems/Gallows/{path}": rule for path, rule in _QUESTS.items()},
    "QuestItems/SoulCores/RuneBlankQuestConquerors": ItemRule("Conquerors", icon="Blank Rune"),
    # Historical artwork aliases for articles without a name. The gem exporter
    # itself takes names and variants directly from the selected client.
    "Gem/SupportGemLivingLightning": ItemRule(name="Living Lightning I"),
    "Gem/SupportGemAmbrosia": ItemRule(name="Ambrosia I"),
    "Gem/SupportGemSingleOut": ItemRule(name="Mark for Death I"),
    "Gems/SupportGemMarkOfSiphoning": ItemRule(name="Mark of Siphoning I"),
    "Gems/SupportGemThrillOfTheKill": ItemRule(name="Thrill of the Kill I"),
    "Gems/SupportGemExplosiveGrowth": ItemRule(name="Accelerated Growth I"),
    "Gems/SupportGemFanTheFlames": ItemRule(name="Fan The Flames I"),
    "Gems/SkillGemUncut1": ItemRule(name="Uncut Skill Gem"),
    "Gems/SupportGemUncut1": ItemRule(name="Uncut Support Gem"),
    "Gems/ReservationGemUncut4": ItemRule(name="Uncut Spirit Gem"),
    "Gems/SkillGemUncutQuest1": ItemRule("quest item", name="Uncut Skill Gem"),
    **{
        f"Armours/BodyArmours/FourBodyStrDex4{letter}Endgame": ItemRule(
            element, icon="Cloaked Mail"
        )
        for letter, element in _ELEMENTS.items()
    },
    **{
        f"Armours/BodyArmours/FourBodyStrDex12{letter}": ItemRule(element, exclude=True)
        for letter, element in _ELEMENTS.items()
    },
    **{
        f"Weapons/OneHandWeapons/Sceptres/FourSceptre6{letter}": ItemRule(element)
        for letter, element in _ELEMENTS.items()
    },
    "Armours/Gloves/FourGlovesInt3Cruel": ItemRule(icon="Stitched Gloves"),
    "Armours/Gloves/FourGlovesInt7": ItemRule(icon="Leopold's Applause"),
    "Armours/Shields/FourShieldDex3Endgame": ItemRule("", icon="Plated Buckler"),
    "Armours/Shields/FourShieldDex11": ItemRule("unique only", icon="Ornate Buckler"),
    "Weapons/OneHandWeapons/Sceptres/FourSceptreUnique1": ItemRule("base type"),
    "Rings/FourRingBase": ItemRule("base type"),
    "MapFragments/CurrencyAfflictionFragment": ItemRule("map fragment"),
    "Expedition/ExpeditionLogbook": ItemRule(exclude=True),
}

_CLASSES = {
    "HiddenItem",
    "AtlasUpgradeItem",
    "PantheonSoul",
    "MiscMapItem",
    "AssassinCoin",
    "UniqueFragment",
    "IncursionItem",
    "Incubator",
    "ArchnemesisMod",
    "SentinelDrone",
    "MemoryLine",
    "SanctumSpecialRelic",
    "SkillGemToken",
    # Delve entries from PoE 1
    "DelveSocketableCurrency",
    "DelveStackableSocketableCurrency",
    # Heist entries from PoE 1
    "HeistContract",
    "HeistEquipmentWeapon",
    "HeistEquipmentTool",
    "HeistEquipmentUtility",
    "HeistEquipmentReward",
    "HeistBlueprint",
    "Trinket",
    "HeistObjective",
    # MTX
    "HideoutDoodad",
    "Microtransaction",
    "GiftBox",
    "ConventionTreasure",
    # Unreleased equipment
    "Dagger",
    "Claw",
    "TrapTool",
    "Flail",
    "One Hand Sword",
    "Two Hand Sword",
    "One Hand Axe",
    "Two Hand Axe",
    "DivinationCard",
    # The gem exporter selects these independently, including uncut tiers.
    *GEM_ITEM_CLASSES,
    # Atziri's temple components
    "IncursionArm",
    "IncursionLeg",
}

_PATTERNS = {
    "StackableCurrency": [
        "CurrencyEldritch",
        "ScoutingReports",
        "CurrencySealMap",
        "CurrencyItemisedSextant",
        "CurrencyHellscape",
        "HarvestSeed",
        "CurrencyLegion",
        "CurrencyIncursionVial",
        "CurrencyDelveCrafting",
        "CurrencyBreach[^S]",
        "CurrencyHarbinger",
        "SentinelCurrency",
        "BestiaryNet",
        "RandomFossilOutcome",
        "CurrencyAddAtlasMod",
    ],
    "IncubatorStackable": ("CurrencyIncubation",),
    "MapFragment": [
        "Scarabs",
        "CurrencyOfferingToTheGoddess",
        "CurrencyLegion",
        "Maven/MavenMap",
        "CurrencyVaalFragment",
        "CurrencyElderFragment",
        "CurrencyShaperFragment",
        "CurrencyProphecyFragment",
        "CurrencyUberElderFragment",
        "CurrencySirusFragment",
    ],
    "Breachstone": ("CurrencyBreachFragment.+",),
    "QuestItem": [
        "SkillBooks/Book-a",
        "Heist/QuestItems",
        "Heist/QuestContracts",
        "ShaperMemoryFragments",
        "MapUpgrades",
        "Maven/MavenMap",
        "MapFragments/Primordial/Quest",
    ],
}


_EXCLUDED = (
    # Unreleased equipment. Only these members of each family are excluded.
    "Amulets/FourAmuletDelirium1",
    "Flasks/FourCharm13",
    *family("Armours/BodyArmours/FourBodyDexInt", range(8, 14)),
    *family(
        "Armours/BodyArmours/FourBody",
        """
            Demigod StrDex10 StrDex13 StrInt10 StrInt11 StrInt13
            Str11 Str13 Str15 Int11 Dex12 Dex13 Dex14
        """,
    ),
    *family(
        "Armours/Helmets/FourHelmet",
        "DexInt7 StrInt7 StrDex8 StrInt8 Str9 Str10 Str11 Int9 Int10",
    ),
    *family("Armours/Gloves/FourGloves", "Demigod StrInt5 StrInt6 Dex7 Dex8 Str8 Int8"),
    *family(
        "Armours/Boots/FourBoots",
        "Demigod StrDex5 StrInt5 StrDex6 DexInt6 StrInt6 Dex7 Str7 Int7 Dex8 Str8 Int8",
    ),
    *family("Armours/Shields/FourShield", "StrDex StrInt", tiers=range(9, 12)),
    *family("Armours/Shields/FourShield", "Demigod Str11 Str12 Dex13"),
    *family("Armours/Focii/FourFocus", range(11, 14)),
    *family("Weapons/TwoHandWeapons/Bows/FourBow", "9Endgame 11 12"),
    *family("Weapons/TwoHandWeapons/Crossbows/FourCrossbow", range(11, 14)),
    *family("Weapons/TwoHandWeapons/Staves/FourQuarterstaff", (11, 12)),
    *family("Weapons/TwoHandWeapons/Staves/FourStaff", (4, 7, 9, 13, 14)),
    *family("Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMace", (11, 12)),
    *family("Weapons/OneHandWeapons/Wands/FourWand", range(9, 13)),
    *family("Weapons/OneHandWeapons/Sceptres/FourSceptre", (3, 5, 7, 8, 9, 11, 12, 13)),
    "Weapons/OneHandWeapons/OneHandMaces/FourOneHandMace11",
    "Weapons/TwoHandWeapon/FishingRods/FishingRod1",
    # Currency items
    *family(
        "Currency/Currency",
        """
            IdentificationShard Portal PassiveRefund AtlasPassiveRefund ConvertToNormal
            UpgradeToRareShard RerollMagic RerollMagicShard RerollRareShard
            RerollUnique RerollUniqueShard AddModToRareShard FractureRareShard DuplicateShard
            RerollSocketColours RerollSocketLinks RerollImplicit RerollDefences
            StrongboxQuality StrongboxQualityShard StrongboxQualityInfused
            EnkindlingOrb InstillingOrb RerollSkillQualityType RerollSupportQualityType
            AddGemExperience RemoveModShard UpgradeMapTier UpgradeMapTierShard
            RerollMapType RerollMapTypeShard Imprint ImprintOrb ExtractOil
            ItemiseCapturedMonster ItemisedCapturedMonster
            UpgradeToRareAndSetSockets UpgradeToRareAndSetSocketsShard
            ConflictOrb UpgradeInfluenceMod SilverCoin RitualSplinter RitualStone
            HeistArmourEnchant HeistWeaponEnchant IncursionExtractAllSocketablesBench
            MapQuality ItemisedProphecy PerandusCoin ItemiseSextantModifier RespecShapersOrb
            ToucanFeather KiwiFeather VultureFeather PeacockFeather SkillGemToken IncursionCorrupt1
        """,
    ),
    "MapFragments/CurrencyHarvestBossKey",
    "Heist/HeistCoin",
    *family("AtlasExiles/AddModToRare", "Crusader Hunter Redeemer Warlord"),
    "AtlasExiles/ApplyInfluence",
    # Tempered runes
    *family("SoulCores/", "RunePhysicalLesser RunePhysical RunePhysicalGreater"),
    # Vault key items
    *family(
        "MapFragments/",
        """
            VaultKeySanctumBase ClassicVaultKey UberShaperVaultKey UberUberElderVaultKey
            UberVenariusVaultKey UberSirusVaultKey UberMavenVaultKey UberSearingExarchVaultKey
            UberEaterOfWorldsVaultKey VaalVaultKey VoidbornVaultKey TencentVoidbornVaultKey
            340VaultKey
        """,
    ),
    # Quest items
    *family(
        "QuestItems/Gallows/",
        """
            Act1/FinnsPotion Act2/BurningHeart Act2/DjinnFlaskEmpty Act2/DjinnFlaskFull
            Act2/MaggotHusk Act3/BogWitchSkillBook Act4/PrisonerRegeneratingLiver
            Act4/HalfDigestedSulphite Act4/ScourgeOfTheSkiesTalons
            Act3/VaalKeyGemMedium2 Act3/VaalKeyGemMedium3 Act3/VaalKeyGemMedium4
            Act3/FrostCore2 Act4/PrisonKey Act4/Shovel
            Interlude/QimarWaterVial_02 Interlude/QimarWaterVial_03
        """,
    ),
    *family("QuestItems/Gallows/Act3/VaalKeyGem", range(2, 6)),
    # Legacy PoE 1 books and map devices
    *family(
        "QuestItems/SkillBooks/",
        """
            DelevelBook AtlasSkillBookElder AtlasSkillBookMaven AtlasSkillBookTangle
            AtlasSkillBookCleansingFire AtlasSkillBookInfiniteHunger AtlasSkillBookBlackStar
        """,
    ),
    *family("QuestItems/SkillBooks/Descent2_", range(1, 5)),
    *family(
        "QuestItems/Act11/",
        "MavenMapDeviceAlteration TangleMapDeviceAlteration CleansingFireMapDeviceAlteration",
    ),
    # Map keys and fragments
    "Ultimatum/UltimatumKeySpecial",
    "Ultimatum/UltimatumKeyNew",
    "Ultimatum/UltimatumKeyInProgress",
    "Ultimatum/UltimatumKeySpecialNew",
    *family("Sanctum/", "SanctumBronzeKeyDrop SanctumSilverKeyDrop SanctumGoldKeyDrop"),
    "Classic/MysteryLeaguestone",
    *family("MapFragments/Currency", "FragmentPantheonFlask MavenKey MavenKeyFragment"),
    "MapFragments/RitualFragment",
    *LEGACY_ITEMS,
)

RULES, EXCLUSIONS = item_rules(_TITLES, excluded=_EXCLUDED, classes=_CLASSES, patterns=_PATTERNS)

IGNORE_DROP_LEVEL_CLASSES = ("Active Skill Gem", "Meta Skill Gem", "InstanceLocalItem")

# Reviewed metadata ID migrations where a client rename keeps the same item.
LEGACY_METADATA_ALIASES = {
    **{
        f"Metadata/Items/Pinnacle/PinnacleKey{i}": f"Metadata/Items/Pinnacle/BurningMonolithKey{i}"
        for i in (1, 2, 3)
    },
    **{
        f"Metadata/Items/Pinnacle/PinnacleKeyUber{i}": f"Metadata/Items/Pinnacle/BurningMonolithKeyUber{i}"
        for i in (1, 2, 3)
    },
    "Metadata/Items/Currency/CurrencyVerisiumMetalReroll": "Metadata/Items/Currency/CurrencyRerollRemnant",
    "Art/2DItems/Currency/Expedition2/ExpeditionLogbook5": "Metadata/Items/Expedition/Expedition2Logbook",
}

# Reviewed source rows that may legitimately lack a required component row.
MISSING_ATTRIBUTE_REQUIREMENTS = frozenset(
    {"Metadata/Items/Weapons/OneHandWeapons/OneHandMaces/FourOneHandMace14"}
)
OPTIONAL_OMEN_CURRENCY = frozenset({"Metadata/Items/Currency/OmenRecombination"})
OPTIONAL_SOULCORE_CURRENCY = frozenset({"Metadata/Items/SoulCores/RuneOlrothsLegacyKingsguard"})

WEAPON_CLASSES = (*COMMON_WEAPONS, "Talisman", "Spear", "Crossbow", "Flail")
# Spear adds a fixed throw. Caster items can roll inherent skills without weapon stats.
INHERENT_SKILL_LEVEL_CLASSES = (set(WEAPON_CLASSES) - {"Spear"}) | {"Sceptre", "Wand", "Staff"}
# The effect table has rows above 20, but 0.3.0 caps inherent skill rolls at 20.
INHERENT_SKILL_MAX_LEVEL = 20
INHERENT_SKILL_FIXED_LEVELS = {"ShieldBlockPlayer", "ParryPlayer", "SpearThrowPlayer"}
