"""PoE 1 exceptions for item selection and wiki titles."""

from collections.abc import Iterator

from PyPoE.wiki.items import (
    LEGACY_MAP_FRAGMENTS,
    ItemTitles,
    heist_test_items,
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
        # Hideout decorations
        **dict.fromkeys(
            named_items(
                "Hideout/Hideout",
                """
                LightningCoil VollConfession RaptureDevice BeastLoreObject EncampmentLetters
                PrisonTorturedevice8 ColossusSword ChestVaal IncaPyramid RitualTotem
                CharredSkeleton VaalWhispySmoke
                """,
            ),
            " (hideout decoration)",
        ),
        "Metadata/Items/Hideout/HideoutLionStatueKneeling": "",  # Sitting Lion Statue
        "Metadata/Items/Hideout/HideoutChurchRuins": " (hideout decoration)",
        "Metadata/Items/Hideout/HideoutIncaLetter": " (hideout decoration)",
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
        # Cosmetic items
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionIronMaiden": " (helmet skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionInfernalAxe": " (weapon skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionColossusSword": "",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionLegionBoots": " (boots skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionLegionGloves": " (gloves skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionScholarBoots": " (boots skin)",
        "Metadata/Items/Pets/DemonLion": " (pet)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionHoodedCloak": " (armour attachment)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionArcaneCloak": " (armour attachment)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrusaderHelmet": " (helmet skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrusaderBoots": " (boots skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrusaderGloves": " (gloves skin)",
        "Metadata/Items/MicrotransactionCurrency/StashTab": " (consumable item)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsAuthority": " (weapon skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsBeacon": " (shield skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsBounty": " (belt skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsDominance": " (armour skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsEye": " (ring skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsImmortality": " (helmet skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsPresence": " (amulet skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsStride": " (boots skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsTouch": " (gloves skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemigodsTriumph": " (helmet skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionWarlockGloves": " (gloves skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionWarlockBoots": " (boots skin)",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionConquestHelmet": " (helmet skin)",
        # Quest items
        "Metadata/Items/QuestItems/GoldenPages/Page1": " (1 of 4)",
        "Metadata/Items/QuestItems/GoldenPages/Page2": " (2 of 4)",
        "Metadata/Items/QuestItems/GoldenPages/Page3": " (3 of 4)",
        "Metadata/Items/QuestItems/GoldenPages/Page4": " (4 of 4)",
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
    "Microtransaction": {
        r"Garena",
        r"Tencent",
        r"Jingwei",
        r"Chiyou",
        r"Auspicious.*Dragon",
        r"Jinli",
        r"MicrotransactionGoddess",
        r"MicrotransactionLunar",
        r"GodOfThunder",
        r"AltDeicide",
        r"Freya",
        r"Hasina",
        r"Skadi",
        r"Upgrade.*Scroll",
        r"Convert.*Scroll",
        r"Premium.*Pet",
        r"UnifiedAuraEffect",
        r"Wuzhiqi",
    },
    "InstanceLocalItem": {
        r"TradeProxy",
    },
}


def _box_items(kind: str, suffix: str = "") -> Iterator[str]:
    sizes = ("1x1", "1x2", "1x3", "1x4", "2x1", "2x2", "2x3", "2x4", "3x1", "3x2", "4x1")
    return (f"Metadata/Items/MicrotransactionCurrency/{kind}{size}{suffix}" for size in sizes)


def _map_quest_items(prefix: str) -> Iterator[str]:
    for tier in range(1, 8):
        yield f"Metadata/Items/QuestItems/{prefix}{tier}_1"
    yield from numbered_items(f"QuestItems/{prefix}8_", (1, 2))
    yield from numbered_items(f"QuestItems/{prefix}9_", (1, 2, 3))
    yield from numbered_items(f"QuestItems/{prefix}10_", (1, 2, 3))


def _scarabs(count: int, *kinds: str) -> Iterator[str]:
    numbers = tuple(map(str, range(1, count + 1)))
    return (f"Metadata/Items/Scarabs/Scarab{kind}{number}" for kind in kinds for number in numbers)


_ITEM_EFFECT = "MicrotransactionItemEffects/Microtransaction"
_SKILL_EFFECT = "MicrotransactionSkillEffects/Microtransaction"
_CHARACTER_EFFECT = "MicrotransactionCharacterEffects/Microtransaction"


def _tiered_effects(prefix: str, *effects: str, tiers: range = range(1, 4)) -> Iterator[str]:
    """Expand each cosmetic effect in tier order, normally 1 through 3."""
    for effect in effects:
        yield from numbered_items(prefix + effect, tiers)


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
        # Cosmetic items
        *_box_items("MysteryBox"),
        "Metadata/Items/MicrotransactionCurrency/MysteryBox3x3",
        *_box_items("HiddenItem"),
        *_box_items("HiddenItem", "Ritual"),
        *_box_items("GiftBox"),
        *named_items("MicrotransactionCurrency/Microtransaction", "Wrapper1x1 Wrapper1x2"),
        *numbered_items("MicrotransactionCurrency/MicrotransactionWrapper2x", range(1, 4)),
        *numbered_items("Pets/Eyeball", range(1, 6)),
        *numbered_items("Pets/CaneToad", range(2, 7)),
        *numbered_items("MicrotransactionCurrency/ProxySkinTransferPack", (5, 10, 50)),
        "Metadata/Items/MicrotransactionCurrency/MicrotransactionPetConvertToBlueGhostrider",
        "Metadata/Items/MicrotransactionCurrency/HideoutMonsterStatueCreator",
        *named_items(
            "Pets/",
            """
            AristocratCatPet AristocratLargeCatPet AyeAyePet BlackWidowSpider FrogPurpleCrown
            GiantHornetPet HeritageHummingbirdPet Mimic ScorpionPurple WhiteTiger
            """,
        ),
        *named_items(
            "MicrotransactionCurrency/",
            """
            MicrotransactionSalvageFragment MicrotransactionSalvageFragmentLarge
            MicrotransactionSalvageFragmentSmall MysteryBoxBladeSoul MysteryBoxGoddess
            MysteryBoxLightChaos MysteryBoxLunar MysteryBoxRadiant ProxyArcticAurora10
            ProxyFireworksClassic20 ProxyFireworksDarkSoulercoaster15 TradeMarketBuyoutTab
            TradeMarketBuyoutTabTemporary TradeMarketTab
            """,
        ),
        *named_items(
            "MicrotransactionItemEffects/Microtransaction",
            """
            OmniscienceScalingBodyArmour OphidianCovenant OxidizedRustKingsWeapon
            PhantomWeaponEffect RustKingsWeapon SharkFinBackAttachment SiegeGreatbow
            SilverGreatbow TreasureCollectorsSack VulcanWeaponEffect
            """,
        ),
        *named_items(
            "MicrotransactionSkillEffects/Microtransaction",
            """
            AlchemistPoisonousConcoctionEffect AuspiciousCycloneEffect
            AuspiciousFlameDashEffect AuspiciousToxicRainEffect OblivionGroundSlamEffect
            OblivionRainofArrowsEffect OnyxOblivionFireballEffect OnyxOblivionGroundSlamEffect
            OnyxOblivionRainofArrowsEffect PhantomAuraEffect SawbladeLightningStrikeEffect
            VineReapEffect
            """,
        ),
        *named_items(
            "Pets/",
            """
            AlchemistCompanionPet AlchemistCompanionPetTemporary AmberCatPet BladeSoulPet
            BuccaneerPet DaughterOfSinPet ElderDarkseerPet FangtoothMorayPet FaridunLizardPet
            FennecFoxPet FluffyMothPet FootballPet GargoyleAmaranthinePremium
            GargoyleAmaranthinePremiumExpired GhostriderCompanionPet GoddessPet Hundun
            LargeInfernalBasilisk LifeBatteryPet LunarRabbitPet ManaBatteryPet Merveil
            NecroticCatPet PetRockStatues PetRockVaal Qiongqi SpectralGryffonPet
            SurvivorsHoundPet Taotie Taowu TwilightPegasusPet WolverinePet
            """,
        ),
        *named_items(
            _CHARACTER_EFFECT,
            """
            BenevolenceCharacterEffect CorruptedCharacterEffect DarkDeicidePortraitFrame
            FireBallFrame FireworksSingapore IceBallFrame LightningBallFrame
            MistCharacterEffect RedLanternCharacterEffect WinterDragonCharacterEffect
            """,
        ),
        *_tiered_effects(
            _CHARACTER_EFFECT,
            "CelestialTentaclesCharacterEffect",
            "ImaginationCharacterEffect",
            "LithomancersCharacterEffect",
            "MercurialCharacterEffect",
        ),
        *_tiered_effects(_CHARACTER_EFFECT, "MarakethCharacterEffectUpgrade", tiers=range(1, 7)),
        *named_items(
            _ITEM_EFFECT,
            """
            AlchemistsBelt AltDunShield AltLioneyesGlare ArachnamagusPortalEffect
            AristocratWeaponEffect BerserkerHelmet BlackguardCape BlueDragonPortalEffect
            CentipedeCorpseCloak ChieftainApparitionPortalEffect ChieftainBodyArmour
            ChieftainBoots ChieftainGloves ChieftainHelmet CrusaderPortalEffect
            CrystalBackAttachment CrystalBodyArmour CrystalBoots CrystalGloves CrystalGreatbow
            CrystalHelmet DarkCollectorsSack DarkRustKingsWeapon DemonHandGloves DemonhandClaw
            DivineShield DoomGauntletShield DragonHunterHelmetAttachment
            DragonSwordPortalEffect EldritchWings ElementalStaff ElvenKnightBodyArmour
            ElvenKnightBoots ElvenKnightGloves ElvenKnightHelmet EternalSyndicatePortalEffect
            EtherealWeapon FieryHands FireflyCursor FirstBlood GiftCollectorsSack
            GlacialGreatbow GoldRustKingsWeapon GoldenGreatbow GothicWeapon
            GreenLichBodyArmour GreenLichBoots GreenLichCloak GreenLichGloves GreenLichHelmet
            HeartWeapon2015 HighPriestWeapon InfernalSteamPoweredPortalEffect JadeMarohiErqi
            JunkCollectorsSack KitavaWings KnightmasterHood KnightmasterWeaponEffect
            MadmanBodyArmour MadmanBoots MadmanGloves MadmanHelmet MarkOfThePhoenixPurple
            MarkOfTheWarriorWings MasqueradeCloak MercurialWings MistBodyArmour MistBoots
            MistFootprintsEffect MistWings MoltenEarthshatterEffect MossyGreatbow
            NullifierHood OceanGreatbow PhantomPortalEffect PhoenixEggRiseofthePhoenix
            PortalSteam1 ReLinkQuary ReaperFootprints ReaperPortalEffect ReaperWeaponEffect
            RemoveCosmetic ScourgeFootprintsEffect SilkweaversThreadOfHope SmokePortalEffect
            SunDyadianDawn SunriseNecrolordBodyArmour SunriseNecrolordBoots
            SunriseNecrolordCloak SunriseNecrolordGloves SunriseNecrolordHelmet
            SunriseNecrolordWings SurvivorsGogglesHelmetAttachment
            TentacleApparitionPortalEffect TestCharacterPortrait TestCharacterPortrait2
            TitanPlate VoodooAsenathsGentleTouch WhiteWeapon WinterDragonWings
            WuqiWeaponEffect YellowWeapon
            """,
        ),
        *_tiered_effects(
            _ITEM_EFFECT,
            "BalefireOblivionWings",
            "CathedralWings",
            "GemlingSageWings",
            "GlimmerwoodWings",
            "OblivionBodyArmour",
            "OrionWings",
            "StalkerWingsUpgrade",
            "ZenithBackAttachment",
        ),
        *_tiered_effects(_ITEM_EFFECT, "SoulstealerWings", tiers=range(1, 5)),
        *named_items(
            _SKILL_EFFECT,
            """
            AlternatePortal AnnihilationSmiteEffect BloodRavenSummonRagingSpirit BloodSlam
            CelestialSweepEffect DarkwoodHeraldEffect DemonicFireballEffect
            DemonicRainofArrowsEffect DruidicLochtonialCaress GhastlyMarinersTotem
            GoreLacerateEffect MyrmidonHydrosphereEffect NewRaiseSpectre NewRaiseZombie
            NewTotem NightfallDualStrikeEffect PlinthWarp SpectralThrowEbony
            StarfallRageVortexEffect StygianInfernalBlowEffect SurvivorsGoggles
            """,
        ),
        *_tiered_effects(_SKILL_EFFECT, "CelestialAuraEffect", "CelestialNovaAuraEffect"),
        *_tiered_effects(_SKILL_EFFECT, "AuraEffect", tiers=range(1, 5)),
        *_tiered_effects(_SKILL_EFFECT, "StatueSummonSkeletons", tiers=range(2, 5)),
        # Hideout decorations
        # Hideout totem test variants, not needed
        "Metadata/Items/Hideout/HideoutTotemPoleTest",
        *(f"Metadata/Items/Hideout/HideoutTotemPole{n}Test" for n in range(2, 25)),
        *named_items("Hideout/Hideout", "Teleport Telepad TeleportProxy TeleportOwnerOnly"),
        *numbered_items("Hideout/HideoutMiracleMapDevice", range(1, 4)),
        *numbered_items("Hideout/HideoutShengjingBuildingSupplies", range(1, 6)),
        "Metadata/Items/Hideout/HideoutSteampunkWalls",
        "Metadata/Items/Hideout/HideoutSteampunkWaypoint",
        "Metadata/Items/Hideout/HideoutSteampunkVats",
        "Metadata/Items/Hideout/HideoutSteampunkTables",
        "Metadata/Items/Hideout/HideoutSteampunkPipes",
        "Metadata/Items/Hideout/HideoutLionStatueKneeling2",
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
        *numbered_items("Delve/DelveSocketableCurrencyUpgrade", range(1, 5)),
        *numbered_items("Delve/DelveSocketableCurrencyReroll", range(1, 5)),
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
        *numbered_items("MapFragments/Maven/MavenMapOutsideTopLeft", range(1, 6)),
        *numbered_items("MapFragments/Maven/MavenMapInsideTopLeft", range(1, 6)),
        *numbered_items("MapFragments/Maven/MavenMapInsideTopRight", range(1, 6)),
        *numbered_items("MapFragments/Maven/MavenMapOutsideTopRight", range(1, 6)),
        *numbered_items("MapFragments/Maven/MavenMapOutsideBottomLeft", range(1, 6)),
        *numbered_items("MapFragments/Maven/MavenMapInsideBottomLeft", range(1, 6)),
        *numbered_items("MapFragments/Maven/MavenMapInsideBottomRight", range(1, 6)),
        *numbered_items("MapFragments/Maven/MavenMapOutsideBottomRight", range(1, 6)),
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
            "Breach",
            "Maps",
            "Uniques",
            "Beasts",
            "ShaperRares",
            "ElderRares",
            "Sulphite",
            "DivinationCards",
            "Torment",
            "Strongbox",
            "Harbinger",
            "Perandus",
            "Legion",
            "Metamorph",
            "Blight",
            "Abyss",
        ),
        # New scarabs (removed from the game in 3.30.0)
        *_scarabs(3, "UniquesNew", "SulphiteNew", "DivinationCardsNew", "Harvest"),
        *_scarabs(
            4,
            "BeastsNew",
            "InfluenceNew",
            "TormentNew",
            "HarbingerNew",
            "Anarchy",
            "Domination",
            "Ritual",
            "Incursion",
            "Betrayal",
            "Settlers",
            "Mercenaries",
        ),
        *_scarabs(
            5,
            "MapsNew",
            "StrongboxNew",
            "Expedition",
            "LegionNew",
            "AbyssNew",
            "Essence",
            "Beyond",
            "Ultimatum",
            "Delirium",
            "BlightNew",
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
        "Metadata/Items/Heist/QuestItems/HeistFinalObjectiveQuestFaustus1B",
        "Metadata/Items/Heist/QuestItems/HeistFinalObjectiveQuestFaustus3",
        "Metadata/Items/Heist/QuestItems/HeistFinalObjectiveQuestNenet1",
        "Metadata/Items/Heist/QuestItems/HeistFinalObjectiveQuestNenet2",
        "Metadata/Items/Heist/QuestItems/HeistFinalObjectiveQuestAdiyah3",
        *numbered_items("Heist/QuestItems/HeistFinalObjectiveQuestKurai", range(2, 5)),
        *named_items("Heist/QuestItems/HeistFinalObjectiveQuest", "Whakano3 Isla3"),
        *named_items("Heist/QuestContracts/HeistContractQuest", "Nenet1 NenetRepeatable"),
        "Metadata/Items/Masters/PirateTreasureKey",
        "Metadata/Items/QuestItems/AllFlameLanternDeepwater",
        # Misc
        *named_items("QuestItems/Labyrinth/Trinkets/", "VialOfPower BlackRoseOfAnarchy"),
        *heist_test_items(),
        "Metadata/Items/Weapons/OneHandWeapons/Daggers/EtherealBlade1",
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/EtherealBow1",
        "Metadata/Items/Armours/BodyArmours/BodyStrTemp",
        "Metadata/Items/Armours/Boots/BootsStrTemp",
        "Metadata/Items/Classic/MysteryLeaguestone",
        "Metadata/Items/Deepwater/ChartThermalVents",
    }
)

EXCLUSIONS = ItemExclusions.compile(_IDS, _CLASSES, _PATTERNS)
