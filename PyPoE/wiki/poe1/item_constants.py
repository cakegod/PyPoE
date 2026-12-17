"""PoE 1 item selection and naming exceptions, relative to Metadata/Items/."""

from PyPoE.wiki.item_rules import LEGACY_ITEMS, ItemRule, family, item_rules

# Items that own the unqualified title even when other items share their name.
_BASE_NAMES = (
    *family("Gems/SkillGem", "ArcaneCloak ConvocationNew EnergyBlade ChannelledSnipe"),
    *family("Armours/Helmets/Helmet", "StrInt4 StrDex12"),
    *family("Armours/Boots/Boots", "Int4 StrInt7 StrInt8 Int11"),
    *family("Armours/Gloves/Gloves", "StrInt7 StrInt8 Int11"),
    *family("Quivers/QuiverNew", (1, 2, 3, 5, 6, 7, 8, 10)),
    *family("Amulets/Talismans/Talisman", "BlackMaw Greatwolf"),
    "Weapons/OneHandWeapons/OneHandAxes/OneHandAxe22",
    "Currency/CurrencyAncestralSilverCoin",
    "Heist/HeistEquipmentCloak3",
)

_MAJOR_GODS = {
    "BrineKing": "The Brine King",
    "Arakaali": "Arakaali",
    "Solaris": "Solaris",
    "Lunaris": "Lunaris",
}
_MINOR_GODS = (
    "Abberath",
    "Gruthkul",
    "Yugul",
    "Shakari",
    "Tukohama",
    "Ralakesh",
    "Garukhan",
    "Ryslatha",
)
_FRAGMENTS = {
    "Shield1": 4,
    "Sword1": 3,
    "Staff1": 3,
    "Belt1": 2,
    "Quiver1": 3,
    "Helmet1": 3,
    "Map26": 4,
    "Amulet1": 4,
}

_TITLES = {
    **dict.fromkeys(_BASE_NAMES, ItemRule("")),
    **dict.fromkeys(family("Quivers/Quiver", range(6, 14)), ItemRule("legacy")),
    "Gems/SkillGemPortal": ItemRule("skill gem"),
    "Gems/SkillGemConvocation": ItemRule("legacy"),
    "Weapons/OneHandWeapons/OneHandSwords/StormBladeOneHand": ItemRule("One Handed Sword"),
    "Weapons/TwoHandWeapons/TwoHandSwords/StormBladeTwoHand": ItemRule("Two Handed Sword"),
    "Armours/Boots/BootsAtlas1": ItemRule("Cold and Lightning Resistance"),
    "Armours/Boots/BootsAtlas2": ItemRule("Fire and Cold Resistance"),
    "Armours/Boots/BootsAtlas3": ItemRule("Fire and Lightning Resistance"),
    "Quivers/QuiverDescent": ItemRule("Descent"),
    "Rings/Ring12": ItemRule("ruby and topaz"),
    "Rings/Ring13": ItemRule("sapphire and topaz"),
    "Rings/Ring14": ItemRule("ruby and sapphire"),
    "Rings/RingK5a": ItemRule("fire and cold"),
    "Rings/RingK5b": ItemRule("fire and lightning"),
    "Rings/RingK5c": ItemRule("cold and lightning"),
    "Rings/MirrorRing": ItemRule("base type"),
    "Amulets/Talismans/Talisman1_1": ItemRule("legacy"),
    "Amulets/Talismans/Talisman4": ItemRule("legacy"),
    "Amulets/Talismans/Talisman2_6_1": ItemRule("Fire Damage taken as Cold Damage"),
    "Amulets/Talismans/Talisman2_6_2": ItemRule("Fire Damage taken as Lightning Damage"),
    "Amulets/Talismans/Talisman2_6_3": ItemRule("Cold Damage taken as Fire Damage"),
    "Amulets/Talismans/Talisman2_6_4": ItemRule("Cold Damage taken as Lightning Damage"),
    "Amulets/Talismans/Talisman2_6_5": ItemRule("Lightning Damage taken as Cold Damage"),
    "Amulets/Talismans/Talisman2_6_6": ItemRule("Lightning Damage taken as Fire Damage"),
    **{
        f"Amulets/Talismans/Talisman3_6_{i}": ItemRule(f"{charge} Charge on Kill")
        for i, charge in enumerate(("Power", "Frenzy", "Endurance"), 1)
    },
    "Currency/CurrencySilverCoin": ItemRule("Prophecy"),
    "Currency/CurrencyAfflictionOrbHardMode": ItemRule("generic"),
    "Relics/SanctumSpecialRelic1": ItemRule("strength"),
    "Relics/SanctumSpecialRelic2": ItemRule("dexterity"),
    "Relics/SanctumSpecialRelic3": ItemRule("intelligence"),
    "ItemisedCorpses/HydraMid": ItemRule("corpse item"),
    "ItemisedCorpses/OakMid": ItemRule("corpse item"),
    **{
        f"UniqueFragments/FragmentUnique{kind}_{part}": ItemRule(f"{part} of {total}")
        for kind, total in _FRAGMENTS.items()
        for part in range(1, total + 1)
    },
    **{f"QuestItems/GoldenPages/Page{i}": ItemRule(f"{i} of 4") for i in range(1, 5)},
    **dict.fromkeys(
        (
            "MapFragments/Maven/MavenMapAtlas1",
            *family(
                "MapFragments/Primordial/Quest",
                "TangleKey TangleBossKey CleansingFireKey CleansingFireBossKey",
            ),
            *family("QuestItems/", "Act7/KisharaStar Act11/DominusKey AllFlameLantern1"),
        ),
        ItemRule("quest item"),
    ),
    **{
        f"PantheonSouls/PantheonSoul{god}Upgrade{tier}": ItemRule(
            page=f"Captured Soul ({name} upgrade {tier} of 3)"
        )
        for god, name in _MAJOR_GODS.items()
        for tier in range(1, 4)
    },
    **{
        f"PantheonSouls/PantheonSoul{god}Upgrade1": ItemRule(page=f"Captured Soul ({god} upgrade)")
        for god in _MINOR_GODS
    },
}


def _map_quest_items(prefix: str):
    for tier, count in enumerate((1, 1, 1, 1, 1, 1, 1, 2, 3, 3), 1):
        yield from family(f"QuestItems/{prefix}{tier}_", range(1, count + 1))


def _scarabs(count: int, kinds: str):
    return family("Scarabs/Scarab", kinds, tiers=range(1, count + 1))


_EXCLUDED = (
    # Skill Gems
    *family(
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
            VaalHeavyStrike VaalSplitArrow VaalSweep VortexMine WandTeleport NewPhaseRun
            NewArcticArmour FlammableShot CallOfTheWild PlaytestAttack PlaytestSpell PlaytestSlam
        """,
    ),
    "Gem/SkillGemCallMercenary",
    # Royale Gear
    "Weapons/OneHandWeapons/Wands/Wand1Royale",
    "Weapons/TwoHandWeapons/Bows/Bow1Royale",
    *family("Rings/RingRoyale", range(1, 5)),
    "Amulets/AmuletRoyale1",
    *family("Belts/BeltRoyale", range(1, 4)),
    *family("Flasks/", "FlaskLife1Royale FlaskLife2Royale FlaskLife3Royale"),
    # Support Gems
    *family(
        "Gems/SupportGem",
        """
            HarrowingThrong Edify Magnetism Ward
            CastLinkedCursesOnCurse HandcastRapidFire Split Return TemporaryForTutorial
            VaalSoulHarvesting Conflagration DivineBlessing Earthbreaker
        """,
    ),
    # Currency items
    *family(
        "Currency/Currency",
        """
            ItemisedProphecy LabyrinthEnchant IncursionCorrupt1 IncursionCorrupt2
            IncursionCorruptGem AfflictionOrbGeneric AfflictionOrbProphecies
            AfflictionOrbHarbinger
        """,
    ),
    *family(
        "Currency/",
        """
            RunegraftMinionCannotAttack RunegraftMatchedSpeed RunegraftMinionCannotCast
            RunegraftTest AstrolabeSettlers
        """,
    ),
    "Deepwater/DeepwaterAtlasEncounterCurrency",
    # Non-stackable resonators from before 3.8.0
    *family("Delve/DelveSocketableCurrency", "Upgrade Reroll", tiers=range(1, 5)),
    # Non-stackable incubators from before 3.16.0
    *family(
        "Currency/CurrencyIncubation",
        """
            Essence Currency Uniques Maps UniqueMaps Abyss Fragments Scarabs EssenceHigh
            Fossils Perandus Divination Talismans LabyrinthHelm Armour6Linked CurrencyMid
            UniqueLeague ArmourShaperElder WeaponShaperElder TrinketShaperElder MapElder
            Breach HarbingerShard Gem Generic GemLow Bestiary Blight Metamorph Delirium
        """,
    ),
    *LEGACY_ITEMS,
    # Watchstones (removed from the game in 3.17.0)
    "AtlasUpgrades/AtlasRegionUpgradeFinal",
    *(
        f"AtlasUpgrades/{kind}{tier}_{region}"
        for kind, tiers in (("AtlasRegionUpgrade", 4), ("AtlasUpgradeCraftable", 3))
        for tier in range(1, tiers + 1)
        for region in range(1, 9)
    ),
    # Old Maven invitations (removed from the game in 3.17.0)
    *(
        f"MapFragments/Maven/MavenMap{ring}{corner}{tier}"
        for ring in ("Inside", "Outside")
        for corner in ("TopLeft", "TopRight", "BottomLeft", "BottomRight")
        for tier in range(1, 6)
    ),
    *family("MapFragments/Maven/MavenMapVoid", range(1, 7)),
    # Invocations (only present for sanctum league)
    *family(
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
    *family("Relics/Relic1x", range(2, 5)),
    *family("Relics/", "Relic2x1 Relic2x2 Relic3x1 Relic4x1"),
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
    "Currency/CurrencyStackedScarab",
    # Map fragments
    *family(
        "MapFragments/Currency",
        """
            VaalFragments1Complete VaalFragments2Complete ProphecyFragmentsComplete
            ShaperFragmentsComplete ElderFragmentsComplete UberElderFragmentsComplete
            SirusFragmentsComplete
        """,
    ),
    "MapFragments/RatsAllflamePack",
    *family("MapFragments/Maven/MavenMapAtlas", range(2, 6)),
    # Corpse items
    *(
        f"ItemisedCorpses/{corpse}{tier}"
        for corpse in ("Flameblaster", "ForgeHound", "SlammerDemon", "DeathKnight")
        for tier in ("Low", "Mid", "High")
    ),
    # Quest items
    *_map_quest_items("ShaperMemoryFragments/ShaperMemoryFragment"),
    *_map_quest_items("MapUpgrades/MapUpgradeTier"),
    "QuestItems/MapUpgrades/MapUpgradeTierTo16",
    *family(
        "Heist/QuestItems/HeistFinalObjectiveQuest",
        "Faustus1B Faustus3 Nenet1 Nenet2 Adiyah3 Kurai2 Kurai3 Kurai4 Whakano3 Isla3",
    ),
    *family("Heist/QuestContracts/HeistContractQuest", "Nenet1 NenetRepeatable"),
    "Masters/PirateTreasureKey",
    "QuestItems/AllFlameLanternDeepwater",
    # Misc
    *family("QuestItems/Labyrinth/Trinkets/", "VialOfPower BlackRoseOfAnarchy"),
    "Weapons/OneHandWeapons/Daggers/EtherealBlade1",
    "Weapons/TwoHandWeapons/Bows/EtherealBow1",
    "Armours/BodyArmours/BodyStrTemp",
    "Armours/Boots/BootsStrTemp",
    "Classic/MysteryLeaguestone",
    "Deepwater/ChartThermalVents",
)

RULES, EXCLUSIONS = item_rules(
    _TITLES,
    excluded=_EXCLUDED,
    classes={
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
    },
    patterns={
        "Active Skill Gem": (
            "Royale",
            "GraftGem",
        ),
        "Support Skill Gem": ("Royale",),
        "StackableCurrency": (
            "Tencent",
            "RandomFossilOutcome",
        ),
        "VaultKey": ("Tencent",),
        "InstanceLocalItem": ("TradeProxy",),
    },
)
