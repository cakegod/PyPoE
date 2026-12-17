"""PoE 1 exceptions for item selection and wiki titles."""

from collections.abc import Iterable, Iterator

from PyPoE.wiki.items import (
    HEIST_TEST_ITEMS,
    LEGACY_MAP_FRAGMENTS,
    ItemTitles,
    named_items,
    numbered_items,
)
from PyPoE.wiki.selection import ItemExclusions

_PANTHEON_PAGES = {
    f"Metadata/Items/PantheonSouls/PantheonSoul{god}Upgrade{tier}": f"Captured Soul ({name} upgrade {tier} of 3)"
    for god, name in (
        ("BrineKing", "The Brine King"),
        ("Arakaali", "Arakaali"),
        ("Solaris", "Solaris"),
        ("Lunaris", "Lunaris"),
    )
    for tier in range(1, 4)
} | {
    f"Metadata/Items/PantheonSouls/PantheonSoul{god}Upgrade1": f"Captured Soul ({god} upgrade)"
    for god in (
        "Abberath",
        "Gruthkul",
        "Yugul",
        "Shakari",
        "Tukohama",
        "Ralakesh",
        "Garukhan",
        "Ryslatha",
    )
}

_SUFFIXES = {
    "English": {
        # Skill Gems
        "Metadata/Items/Gems/SkillGemArcaneCloak": "",
        "Metadata/Items/Gems/SkillGemPortal": " (skill gem)",
        "Metadata/Items/Gems/SkillGemConvocationNew": "",
        "Metadata/Items/Gems/SkillGemConvocation": " (legacy)",
        # Support Gems
        "Metadata/Items/Gems/SkillGemEnergyBlade": "",
        "Metadata/Items/Gems/SkillGemChannelledSnipe": "",
        # Helmets
        "Metadata/Items/Armours/Helmets/HelmetStrInt4": "",  # Crusader Helmet
        "Metadata/Items/Armours/Helmets/HelmetStrDex12": "",  # Conquest Helmet
        # One Hand Axes
        "Metadata/Items/Weapons/OneHandWeapons/OneHandAxes/OneHandAxe22": "",  # Infernal Axe
        # One Hand Swords
        "Metadata/Items/Weapons/OneHandWeapons/OneHandSwords/StormBladeOneHand": " (One Handed Sword)",
        # Two Hand Swords
        "Metadata/Items/Weapons/TwoHandWeapons/TwoHandSwords/StormBladeTwoHand": " (Two Handed Sword)",
        # Boots
        "Metadata/Items/Armours/Boots/BootsInt4": "",  # Scholar Boots
        "Metadata/Items/Armours/Boots/BootsStrInt7": "",  # Legion Boots
        "Metadata/Items/Armours/Boots/BootsAtlas1": " (Cold and Lightning Resistance)",
        "Metadata/Items/Armours/Boots/BootsAtlas2": " (Fire and Cold Resistance)",
        "Metadata/Items/Armours/Boots/BootsAtlas3": " (Fire and Lightning Resistance)",
        "Metadata/Items/Armours/Boots/BootsStrInt8": "",  # Crusader Boots
        "Metadata/Items/Armours/Boots/BootsInt11": "",  # Warlock Boots
        # Gloves
        "Metadata/Items/Armours/Gloves/GlovesStrInt7": "",  # Legion Gloves
        "Metadata/Items/Armours/Gloves/GlovesStrInt8": "",  # Crusader Gloves
        "Metadata/Items/Armours/Gloves/GlovesInt11": "",  # Warlock Gloves
        # Quivers
        **dict.fromkeys(numbered_items("Quivers/QuiverNew", (1, 7, 3, 6, 2, 10, 5, 8)), ""),
        **dict.fromkeys(numbered_items("Quivers/Quiver", range(6, 14)), " (legacy)"),
        "Metadata/Items/Quivers/QuiverDescent": " (Descent)",
        # Rings
        # Two-Stone Ring
        "Metadata/Items/Rings/Ring12": " (ruby and topaz)",
        "Metadata/Items/Rings/Ring13": " (sapphire and topaz)",
        "Metadata/Items/Rings/Ring14": " (ruby and sapphire)",
        # Shadowed Ring
        "Metadata/Items/Rings/RingK5a": " (fire and cold)",
        "Metadata/Items/Rings/RingK5b": " (fire and lightning)",
        "Metadata/Items/Rings/RingK5c": " (cold and lightning)",
        # Ring (Kalandra's Touch base type)
        "Metadata/Items/Rings/MirrorRing": " (base type)",
        # Amulets
        "Metadata/Items/Amulets/Talismans/Talisman2_6_1": " (Fire Damage taken as Cold Damage)",
        "Metadata/Items/Amulets/Talismans/Talisman2_6_2": " (Fire Damage taken as Lightning Damage)",
        "Metadata/Items/Amulets/Talismans/Talisman2_6_3": " (Cold Damage taken as Fire Damage)",
        "Metadata/Items/Amulets/Talismans/Talisman2_6_4": " (Cold Damage taken as Lightning Damage)",
        "Metadata/Items/Amulets/Talismans/Talisman2_6_5": " (Lightning Damage taken as Cold Damage)",
        "Metadata/Items/Amulets/Talismans/Talisman2_6_6": " (Lightning Damage taken as Fire Damage)",
        "Metadata/Items/Amulets/Talismans/Talisman3_6_1": " (Power Charge on Kill)",
        "Metadata/Items/Amulets/Talismans/Talisman3_6_2": " (Frenzy Charge on Kill)",
        "Metadata/Items/Amulets/Talismans/Talisman3_6_3": " (Endurance Charge on Kill)",
        "Metadata/Items/Amulets/Talismans/Talisman1_1": " (legacy)",
        "Metadata/Items/Amulets/Talismans/TalismanBlackMaw": "",
        "Metadata/Items/Amulets/Talismans/Talisman4": " (legacy)",
        "Metadata/Items/Amulets/Talismans/TalismanGreatwolf": "",
        # Currency items
        "Metadata/Items/Currency/CurrencySilverCoin": " (Prophecy)",
        "Metadata/Items/Currency/CurrencyAncestralSilverCoin": "",
        "Metadata/Items/Currency/CurrencyAfflictionOrbHardMode": " (generic)",
        # Invitations
        "Metadata/Items/MapFragments/Maven/MavenMapAtlas1": " (quest item)",
        "Metadata/Items/MapFragments/Primordial/QuestTangleKey": " (quest item)",
        "Metadata/Items/MapFragments/Primordial/QuestTangleBossKey": " (quest item)",
        "Metadata/Items/MapFragments/Primordial/QuestCleansingFireKey": " (quest item)",
        "Metadata/Items/MapFragments/Primordial/QuestCleansingFireBossKey": " (quest item)",
        # Item pieces
        **{
            f"Metadata/Items/UniqueFragments/FragmentUnique{family}_{part}": f" ({part} of {total})"
            for family, total in (
                ("Shield1", 4),
                ("Sword1", 3),
                ("Staff1", 3),
                ("Belt1", 2),
                ("Quiver1", 3),
                ("Helmet1", 3),
                ("Map26", 4),
                ("Amulet1", 4),
            )
            for part in range(1, total + 1)
        },
        # Quest items
        **{
            f"Metadata/Items/QuestItems/GoldenPages/Page{page}": f" ({page} of 4)"
            for page in range(1, 5)
        },
        "Metadata/Items/QuestItems/Act7/KisharaStar": " (quest item)",
        "Metadata/Items/QuestItems/Act11/DominusKey": " (quest item)",
        "Metadata/Items/QuestItems/AllFlameLantern1": " (quest item)",
        # Heist equipment
        "Metadata/Items/Heist/HeistEquipmentCloak3": "",  # Hooded Cloak
        # Sanctified relics
        "Metadata/Items/Relics/SanctumSpecialRelic1": " (strength)",
        "Metadata/Items/Relics/SanctumSpecialRelic2": " (dexterity)",
        "Metadata/Items/Relics/SanctumSpecialRelic3": " (intelligence)",
        # Corpse items
        "Metadata/Items/ItemisedCorpses/HydraMid": " (corpse item)",
        "Metadata/Items/ItemisedCorpses/OakMid": " (corpse item)",
    },
}

TITLES = ItemTitles(
    suffixes=_SUFFIXES,
    pages={"English": _PANTHEON_PAGES},
    empty_suffix_sets_icon=True,
)

_CLASSES = {
    "Map",
    "NecropolisPack",
    "HiddenItem",
    "MapKey",
    "RemovedItem",
    "CocoonedItem",
    "GhostItem",
    "Viscera",
    "VisualBowArrow",
    "HideoutDoodad",
    "Microtransaction",
    "GiftBox",
}

_PATTERNS = {
    "Active Skill Gem": {
        r"Royale",
        r"GraftGem",
    },
    "Support Skill Gem": {
        r"Royale",
    },
    "StackableCurrency": {
        r"Tencent",
        r"RandomFossilOutcome",
    },
    "VaultKey": {
        r"Tencent",
    },
    "InstanceLocalItem": {
        r"TradeProxy",
    },
}


def _map_quest_items(prefix: str) -> Iterator[str]:
    for tier, count in enumerate((1, 1, 1, 1, 1, 1, 1, 2, 3, 3), 1):
        yield from numbered_items(f"QuestItems/{prefix}{tier}_", range(1, count + 1))


def _scarabs(count: int, kinds: str) -> Iterable[str]:
    return named_items("Scarabs/Scarab", kinds, tiers=range(1, count + 1))


_IDS = frozenset(
    {
        # Skill Gems
        *named_items(
            "Gems/SkillGem",
            """
            Backstab BlindingAura Blitz BloodOffering BloodWhirl BoneArmour CaptureMonster
            CoilingAssault ComboStrike DamageInfusion DeathAura DiscorectangleSlam
            ElementalProjectiles Envy FireWeapon GluttonyOfElements HeraldOfBlood
            IceFire Icefire Ignite InfernalSwarm InfernalSweep LightningChannel LightningCircle
            LightningTendrilsChannelled NewBladeVortex NewPunishment NewShockNova
            ProjectilePortal QuickBlock RendingSteel Replicate RighteousLightning Riptide
            SerpentStrike ShadowBlades SlashTotem SliceAndDice Snipe SpectralSpinningWeapon
            StaticTether SummonSkeletonsChannelled TouchOfGod VaalFireTrap VaalFleshOffering
            VaalHeavyStrike VaalSweep VortexMine WandTeleport NewPhaseRun NewArcticArmour
            FlammableShot CallOfTheWild PlaytestAttack PlaytestSpell PlaytestSlam
            """,
        ),
        "Metadata/Items/Gem/SkillGemCallMercenary",
        *named_items("Gems/SupportGem", "HarrowingThrong Edify Magnetism Ward"),
        "Metadata/Items/Gems/SkillGemVaalSplitArrow",
        # Royale Gear
        "Metadata/Items/Weapons/OneHandWeapons/Wands/Wand1Royale",
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/Bow1Royale",
        *numbered_items("Rings/RingRoyale", range(1, 5)),
        "Metadata/Items/Amulets/AmuletRoyale1",
        *numbered_items("Belts/BeltRoyale", range(1, 4)),
        *named_items("Flasks/", "FlaskLife1Royale FlaskLife2Royale FlaskLife3Royale"),
        # Support Gems
        *named_items(
            "Gems/SupportGem",
            """
            CastLinkedCursesOnCurse HandcastRapidFire Split Return TemporaryForTutorial
            VaalSoulHarvesting Conflagration DivineBlessing Earthbreaker
            """,
        ),
        # Currency items
        *named_items(
            "Currency/Currency",
            """
            ItemisedProphecy LabyrinthEnchant IncursionCorrupt1 IncursionCorrupt2
            IncursionCorruptGem AfflictionOrbGeneric AfflictionOrbProphecies
            AfflictionOrbHarbinger
            """,
        ),
        *named_items(
            "Currency/",
            """
            RunegraftMinionCannotAttack RunegraftMatchedSpeed RunegraftMinionCannotCast
            RunegraftTest AstrolabeSettlers
            """,
        ),
        "Metadata/Items/Deepwater/DeepwaterAtlasEncounterCurrency",
        # Non-stackable resonators from before 3.8.0
        *named_items("Delve/DelveSocketableCurrency", "Upgrade Reroll", tiers=range(1, 5)),
        # Non-stackable incubators from before 3.16.0
        *named_items(
            "Currency/CurrencyIncubation",
            """
            Essence Currency Uniques Maps UniqueMaps Abyss Fragments Scarabs EssenceHigh
            Fossils Perandus Divination Talismans LabyrinthHelm Armour6Linked CurrencyMid
            UniqueLeague ArmourShaperElder WeaponShaperElder TrinketShaperElder MapElder
            Breach HarbingerShard Gem Generic GemLow Bestiary Blight Metamorph Delirium
            """,
        ),
        *LEGACY_MAP_FRAGMENTS,
        # Watchstones (removed from the game in 3.17.0)
        "Metadata/Items/AtlasUpgrades/AtlasRegionUpgradeFinal",
        *(
            f"Metadata/Items/AtlasUpgrades/{kind}{tier}_{region}"
            for kind, tiers in (("AtlasRegionUpgrade", 4), ("AtlasUpgradeCraftable", 3))
            for tier in range(1, tiers + 1)
            for region in range(1, 9)
        ),
        # Old Maven invitations (removed from the game in 3.17.0)
        *(
            f"Metadata/Items/MapFragments/Maven/MavenMap{ring}{corner}{tier}"
            for ring in ("Inside", "Outside")
            for corner in ("TopLeft", "TopRight", "BottomLeft", "BottomRight")
            for tier in range(1, 6)
        ),
        *numbered_items("MapFragments/Maven/MavenMapVoid", range(1, 7)),
        # Invocations (only present for sanctum league)
        *named_items(
            "Currency/SanctumCurrency",
            """
            Acrobatics AncestralBond ArrowDancing AvatarOfFire BloodMagic CallToArms Conduit
            CrimsonDance DivineShield EldritchBattery ElementalEquilibrium ElementalOverload
            EternalYouth GhostDance GhostReaver GlancingBlows Doomsday ImbalancedGuard
            IronGrip IronReflexes IronWill LetheShade Magebane MindoverMatter
            MinionInstability PainAttunement PerfectAgony PointBlank PreciseTechnique
            ResoluteTechnique Runebinder Solipsism SupremeEgo TheAgnostic TheImpaler
            UnwaveringStance VaalPact VersatileCombatant WickedWard WindDancer ZealotsOath
            """,
        ),
        # Old Sanctum relics, maybe?
        *numbered_items("Relics/Relic1x", range(2, 5)),
        *named_items("Relics/", "Relic2x1 Relic2x2 Relic3x1 Relic4x1"),
        # Old scarabs (removed from the game in 3.24.0)
        *_scarabs(
            4,
            """
            Breach Maps Uniques Beasts ShaperRares ElderRares Sulphite DivinationCards
            Torment Strongbox Harbinger Perandus Legion Metamorph Blight Abyss
            """,
        ),
        # New scarabs (removed from the game in 3.30.0)
        *_scarabs(3, "UniquesNew SulphiteNew DivinationCardsNew Harvest"),
        *_scarabs(
            4,
            """
            BeastsNew InfluenceNew TormentNew HarbingerNew Anarchy Domination Ritual
            Incursion Betrayal Settlers Mercenaries
            """,
        ),
        *_scarabs(
            5,
            """
            MapsNew StrongboxNew Expedition LegionNew AbyssNew Essence Beyond Ultimatum
            Delirium BlightNew
            """,
        ),
        *_scarabs(6, "BreachNew"),
        *_scarabs(7, "Uber"),
        *_scarabs(11, "Misc"),
        "Metadata/Items/Currency/CurrencyStackedScarab",
        # Map fragments
        *named_items(
            "MapFragments/Currency",
            """
            VaalFragments1Complete VaalFragments2Complete ProphecyFragmentsComplete
            ShaperFragmentsComplete ElderFragmentsComplete UberElderFragmentsComplete
            SirusFragmentsComplete
            """,
        ),
        "Metadata/Items/MapFragments/RatsAllflamePack",
        *numbered_items("MapFragments/Maven/MavenMapAtlas", range(2, 6)),
        # Corpse items
        *(
            f"Metadata/Items/ItemisedCorpses/{corpse}{tier}"
            for corpse in ("Flameblaster", "ForgeHound", "SlammerDemon", "DeathKnight")
            for tier in ("Low", "Mid", "High")
        ),
        # Quest items
        *_map_quest_items("ShaperMemoryFragments/ShaperMemoryFragment"),
        *_map_quest_items("MapUpgrades/MapUpgradeTier"),
        "Metadata/Items/QuestItems/MapUpgrades/MapUpgradeTierTo16",
        *named_items(
            "Heist/QuestItems/HeistFinalObjectiveQuest",
            "Faustus1B Faustus3 Nenet1 Nenet2 Adiyah3 Kurai2 Kurai3 Kurai4 Whakano3 Isla3",
        ),
        *named_items("Heist/QuestContracts/HeistContractQuest", "Nenet1 NenetRepeatable"),
        "Metadata/Items/Masters/PirateTreasureKey",
        "Metadata/Items/QuestItems/AllFlameLanternDeepwater",
        # Misc
        *named_items("QuestItems/Labyrinth/Trinkets/", "VialOfPower BlackRoseOfAnarchy"),
        *HEIST_TEST_ITEMS,
        "Metadata/Items/Weapons/OneHandWeapons/Daggers/EtherealBlade1",
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/EtherealBow1",
        "Metadata/Items/Armours/BodyArmours/BodyStrTemp",
        "Metadata/Items/Armours/Boots/BootsStrTemp",
        "Metadata/Items/Classic/MysteryLeaguestone",
        "Metadata/Items/Deepwater/ChartThermalVents",
    }
)

EXCLUSIONS = ItemExclusions.compile(_IDS, _CLASSES, _PATTERNS)
