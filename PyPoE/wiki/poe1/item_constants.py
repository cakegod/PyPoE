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
        # Serrated Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew1": "",
        "Metadata/Items/Quivers/Quiver6": " (legacy)",
        "Metadata/Items/Quivers/QuiverDescent": " (Descent)",
        # Two-Point Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew7": "",
        "Metadata/Items/Quivers/Quiver7": " (legacy)",
        # Sharktooth Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew3": "",
        "Metadata/Items/Quivers/Quiver8": " (legacy)",
        # Blunt Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew6": "",
        "Metadata/Items/Quivers/Quiver9": " (legacy)",
        # Fire Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew2": "",
        "Metadata/Items/Quivers/Quiver10": " (legacy)",
        # Broadhead Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew10": "",
        "Metadata/Items/Quivers/Quiver11": " (legacy)",
        # Penetrating Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew5": "",
        "Metadata/Items/Quivers/Quiver12": " (legacy)",
        # Spike-Point Arrow Quiver
        "Metadata/Items/Quivers/QuiverNew8": "",
        "Metadata/Items/Quivers/Quiver13": " (legacy)",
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
        "Metadata/Items/Gems/SupportGemHarrowingThrong",
        "Metadata/Items/Gems/SupportGemEdify",
        "Metadata/Items/Gems/SupportGemMagnetism",
        "Metadata/Items/Gems/SkillGemVaalSplitArrow",
        "Metadata/Items/Gems/SupportGemWard",
        # Royale Gear
        "Metadata/Items/Weapons/OneHandWeapons/Wands/Wand1Royale",
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/Bow1Royale",
        *numbered_items("Rings/RingRoyale", range(1, 5)),
        "Metadata/Items/Amulets/AmuletRoyale1",
        *numbered_items("Belts/BeltRoyale", range(1, 4)),
        "Metadata/Items/Flasks/FlaskLife1Royale",
        "Metadata/Items/Flasks/FlaskLife2Royale",
        "Metadata/Items/Flasks/FlaskLife3Royale",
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
        "Metadata/Items/MicrotransactionCurrency/MicrotransactionWrapper1x1",
        "Metadata/Items/MicrotransactionCurrency/MicrotransactionWrapper1x2",
        *numbered_items("MicrotransactionCurrency/MicrotransactionWrapper2x", range(1, 4)),
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionRemoveCosmetic",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionSpectralThrowEbony",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionFirstBlood",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionTitanPlate",
        *numbered_items(
            "MicrotransactionSkillEffects/MicrotransactionStatueSummonSkeletons", range(2, 5)
        ),
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionAlternatePortal",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionBloodSlam",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionNewRaiseSpectre",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionNewRaiseZombie",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionNewTotem",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionPlinthWarp",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionWhiteWeapon",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionYellowWeapon",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionHeartWeapon2015",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionPortalSteam1",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionTestCharacterPortrait",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionTestCharacterPortrait2",
        *numbered_items("MicrotransactionSkillEffects/MicrotransactionAuraEffect", range(1, 5)),
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionBloodRavenSummonRagingSpirit",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMarkOfThePhoenixPurple",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionWuqiWeaponEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionBlackguardCape",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemonhandClaw",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDivineShield",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionEldritchWings",
        *numbered_items(
            "MicrotransactionSkillEffects/MicrotransactionCelestialAuraEffect", range(1, 4)
        ),
        *numbered_items(
            "MicrotransactionItemEffects/MicrotransactionSoulstealerWings", range(1, 5)
        ),
        *numbered_items(
            "MicrotransactionItemEffects/MicrotransactionZenithBackAttachment", range(1, 4)
        ),
        *numbered_items("MicrotransactionItemEffects/MicrotransactionOrionWings", range(1, 4)),
        *numbered_items(
            "MicrotransactionCharacterEffects/MicrotransactionImaginationCharacterEffect",
            range(1, 4),
        ),
        *numbered_items(
            "MicrotransactionItemEffects/MicrotransactionGlimmerwoodWings", range(1, 4)
        ),
        *numbered_items(
            "MicrotransactionCharacterEffects/MicrotransactionCelestialTentaclesCharacterEffect",
            range(1, 4),
        ),
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMarkOfTheWarriorWings",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionFireBallFrame",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionLightningBallFrame",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionIceBallFrame",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrystalHelmet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrystalBoots",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrystalGloves",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrystalBodyArmour",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrystalBackAttachment",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMadmanHelmet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMadmanBoots",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMadmanGloves",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMadmanBodyArmour",
        *numbered_items(
            "MicrotransactionItemEffects/MicrotransactionStalkerWingsUpgrade", range(1, 4)
        ),
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDragonHunterHelmetAttachment",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionBlueDragonPortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrusaderPortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionAltDunShield",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionDarkDeicidePortraitFrame",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionKitavaWings",
        (
            "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionBenevolenceCharacterEffect"
        ),
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionEternalSyndicatePortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionHighPriestWeapon",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionSurvivorsGoggles",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionChieftainHelmet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionChieftainBoots",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionChieftainGloves",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionChieftainBodyArmour",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionReaperPortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDoomGauntletShield",
        (
            "Metadata/Items/MicrotransactionItemEffects/MicrotransactionChieftainApparitionPortalEffect"
        ),
        (
            "Metadata/Items/MicrotransactionItemEffects/MicrotransactionInfernalSteamPoweredPortalEffect"
        ),
        *numbered_items("Pets/Eyeball", range(1, 6)),
        *numbered_items("Pets/CaneToad", range(2, 7)),
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionStygianInfernalBlowEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionCelestialSweepEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionNightfallDualStrikeEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSunriseNecrolordHelmet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSunriseNecrolordBoots",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSunriseNecrolordGloves",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSunriseNecrolordBodyArmour",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSunriseNecrolordCloak",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSunriseNecrolordWings",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionMyrmidonHydrosphereEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDragonSwordPortalEffect",
        "Metadata/Items/Pets/AmberCatPet",
        "Metadata/Items/Pets/LargeInfernalBasilisk",
        "Metadata/Items/Pets/Merveil",
        "Metadata/Items/Pets/FootballPet",
        "Metadata/Items/Pets/ElderDarkseerPet",
        "Metadata/Items/Pets/SurvivorsHoundPet",
        "Metadata/Items/Pets/TwilightPegasusPet",
        "Metadata/Items/Pets/BuccaneerPet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionScourgeFootprintsEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionNullifierHood",
        *numbered_items(
            "MicrotransactionItemEffects/MicrotransactionOblivionBodyArmour", range(1, 4)
        ),
        "Metadata/Items/Pets/GoddessPet",
        "Metadata/Items/Pets/GargoyleAmaranthinePremium",
        "Metadata/Items/Pets/GargoyleAmaranthinePremiumExpired",
        "Metadata/Items/Pets/Hundun",
        "Metadata/Items/Pets/Taowu",
        "Metadata/Items/Pets/Taotie",
        "Metadata/Items/Pets/Qiongqi",
        "Metadata/Items/Pets/DaughterOfSinPet",
        "Metadata/Items/Pets/SpectralGryffonPet",
        "Metadata/Items/Pets/BladeSoulPet",
        "Metadata/Items/Pets/LunarRabbitPet",
        "Metadata/Items/Pets/GhostriderCompanionPet",
        "Metadata/Items/Pets/AlchemistCompanionPet",
        "Metadata/Items/Pets/AlchemistCompanionPetTemporary",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGreenLichHelmet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGreenLichBodyArmour",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGreenLichGloves",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGreenLichBoots",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGreenLichCloak",
        "Metadata/Items/MicrotransactionCurrency/MicrotransactionSalvageFragmentSmall",
        "Metadata/Items/MicrotransactionCurrency/MicrotransactionSalvageFragment",
        "Metadata/Items/MicrotransactionCurrency/MicrotransactionSalvageFragmentLarge",
        "Metadata/Items/MicrotransactionCurrency/TradeMarketTab",
        "Metadata/Items/MicrotransactionCurrency/TradeMarketBuyoutTab",
        "Metadata/Items/MicrotransactionCurrency/TradeMarketBuyoutTabTemporary",
        "Metadata/Items/MicrotransactionCurrency/MysteryBoxLightChaos",
        "Metadata/Items/MicrotransactionCurrency/MysteryBoxRadiant",
        "Metadata/Items/MicrotransactionCurrency/MysteryBoxGoddess",
        "Metadata/Items/MicrotransactionCurrency/MysteryBoxLunar",
        "Metadata/Items/MicrotransactionCurrency/MysteryBoxBladeSoul",
        "Metadata/Items/MicrotransactionCurrency/ProxyArcticAurora10",
        "Metadata/Items/MicrotransactionCurrency/ProxyFireworksClassic20",
        "Metadata/Items/MicrotransactionCurrency/ProxyFireworksDarkSoulercoaster15",
        *numbered_items("MicrotransactionCurrency/ProxySkinTransferPack", (5, 10, 50)),
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionAltLioneyesGlare",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionAlchemistsBelt",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionAnnihilationSmiteEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSurvivorsGogglesHelmetAttachment",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionReLinkQuary",
        *numbered_items("MicrotransactionItemEffects/MicrotransactionCathedralWings", range(1, 4)),
        "Metadata/Items/MicrotransactionCurrency/MicrotransactionPetConvertToBlueGhostrider",
        "Metadata/Items/MicrotransactionCurrency/HideoutMonsterStatueCreator",
        "Metadata/Items/Pets/Mimic",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionVoodooAsenathsGentleTouch",
        "Metadata/Items/Pets/HeritageHummingbirdPet",
        "Metadata/Items/Pets/AristocratCatPet",
        "Metadata/Items/Pets/AristocratLargeCatPet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionAristocratWeaponEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionOceanGreatbow",
        "Metadata/Items/Pets/AyeAyePet",
        "Metadata/Items/Pets/BlackWidowSpider",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionJadeMarohiErqi",
        "Metadata/Items/Pets/FangtoothMorayPet",
        "Metadata/Items/Pets/FaridunLizardPet",
        "Metadata/Items/Pets/FennecFoxPet",
        "Metadata/Items/Pets/FluffyMothPet",
        "Metadata/Items/Pets/LifeBatteryPet",
        "Metadata/Items/Pets/ManaBatteryPet",
        "Metadata/Items/Pets/NecroticCatPet",
        "Metadata/Items/Pets/PetRockVaal",
        "Metadata/Items/Pets/PetRockStatues",
        "Metadata/Items/Pets/WolverinePet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionPhoenixEggRiseofthePhoenix",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionArachnamagusPortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionPhantomPortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSmokePortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionTentacleApparitionPortalEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionBerserkerHelmet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCentipedeCorpseCloak",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionCorruptedCharacterEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionCrystalGreatbow",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDarkCollectorsSack",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDarkRustKingsWeapon",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionDemonicFireballEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionDemonicRainofArrowsEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionDruidicLochtonialCaress",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionElementalStaff",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionElvenKnightBodyArmour",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionElvenKnightBoots",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionElvenKnightGloves",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionElvenKnightHelmet",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionEtherealWeapon",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionReaperWeaponEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionFireflyCursor",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGiftCollectorsSack",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGlacialGreatbow",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGoldRustKingsWeapon",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGoldenGreatbow",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionGothicWeapon",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionJunkCollectorsSack",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionKnightmasterHood",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionKnightmasterWeaponEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMasqueradeCloak",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMossyGreatbow",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionOblivionGroundSlamEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionOblivionRainofArrowsEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionOmniscienceScalingBodyArmour",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionOnyxOblivionFireballEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionOnyxOblivionGroundSlamEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionOnyxOblivionRainofArrowsEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionOphidianCovenant",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionOxidizedRustKingsWeapon",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionPhantomAuraEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionPhantomWeaponEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionRustKingsWeapon",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionSawbladeLightningStrikeEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSharkFinBackAttachment",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSiegeGreatbow",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSilverGreatbow",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionTreasureCollectorsSack",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionVineReapEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionVulcanWeaponEffect",
        "Metadata/Items/Pets/GiantHornetPet",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionAlchemistPoisonousConcoctionEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionAuspiciousCycloneEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionAuspiciousFlameDashEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionAuspiciousToxicRainEffect",
        *numbered_items(
            "MicrotransactionSkillEffects/MicrotransactionCelestialNovaAuraEffect", range(1, 4)
        ),
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionDarkwoodHeraldEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionGhastlyMarinersTotem",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionGoreLacerateEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMoltenEarthshatterEffect",
        "Metadata/Items/MicrotransactionSkillEffects/MicrotransactionStarfallRageVortexEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSunDyadianDawn",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionFireworksSingapore",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionSilkweaversThreadOfHope",
        "Metadata/Items/Pets/ScorpionPurple",
        "Metadata/Items/Pets/FrogPurpleCrown",
        "Metadata/Items/Pets/WhiteTiger",
        *numbered_items(
            "MicrotransactionItemEffects/MicrotransactionBalefireOblivionWings", range(1, 4)
        ),
        *numbered_items(
            "MicrotransactionItemEffects/MicrotransactionGemlingSageWings", range(1, 4)
        ),
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMercurialWings",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMistWings",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionWinterDragonWings",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMistBodyArmour",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMistBoots",
        *numbered_items(
            "MicrotransactionCharacterEffects/MicrotransactionLithomancersCharacterEffect",
            range(1, 4),
        ),
        *numbered_items(
            "MicrotransactionCharacterEffects/MicrotransactionMarakethCharacterEffectUpgrade",
            range(1, 7),
        ),
        *numbered_items(
            "MicrotransactionCharacterEffects/MicrotransactionMercurialCharacterEffect", range(1, 4)
        ),
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionMistCharacterEffect",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionRedLanternCharacterEffect",
        "Metadata/Items/MicrotransactionCharacterEffects/MicrotransactionWinterDragonCharacterEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionMistFootprintsEffect",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionReaperFootprints",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionFieryHands",
        "Metadata/Items/MicrotransactionItemEffects/MicrotransactionDemonHandGloves",
        # Hideout decorations
        # Hideout totem test variants, not needed
        "Metadata/Items/Hideout/HideoutTotemPoleTest",
        *(f"Metadata/Items/Hideout/HideoutTotemPole{n}Test" for n in range(2, 25)),
        "Metadata/Items/Hideout/HideoutTeleport",
        "Metadata/Items/Hideout/HideoutTelepad",
        "Metadata/Items/Hideout/HideoutTeleportProxy",
        "Metadata/Items/Hideout/HideoutTeleportOwnerOnly",
        *numbered_items("Hideout/HideoutMiracleMapDevice", range(1, 4)),
        *numbered_items("Hideout/HideoutShengjingBuildingSupplies", range(1, 6)),
        "Metadata/Items/Hideout/HideoutSteampunkWalls",
        "Metadata/Items/Hideout/HideoutSteampunkWaypoint",
        "Metadata/Items/Hideout/HideoutSteampunkVats",
        "Metadata/Items/Hideout/HideoutSteampunkTables",
        "Metadata/Items/Hideout/HideoutSteampunkPipes",
        "Metadata/Items/Hideout/HideoutLionStatueKneeling2",
        # Currency items
        "Metadata/Items/Currency/CurrencyItemisedProphecy",
        "Metadata/Items/Currency/CurrencyLabyrinthEnchant",
        "Metadata/Items/Currency/CurrencyIncursionCorrupt1",
        "Metadata/Items/Currency/CurrencyIncursionCorrupt2",
        "Metadata/Items/Currency/CurrencyIncursionCorruptGem",
        "Metadata/Items/Currency/RunegraftMinionCannotAttack",
        "Metadata/Items/Currency/RunegraftMatchedSpeed",
        "Metadata/Items/Currency/RunegraftMinionCannotCast",
        "Metadata/Items/Currency/RunegraftTest",
        "Metadata/Items/Currency/AstrolabeSettlers",
        "Metadata/Items/Currency/CurrencyAfflictionOrbGeneric",
        "Metadata/Items/Currency/CurrencyAfflictionOrbProphecies",
        "Metadata/Items/Currency/CurrencyAfflictionOrbHarbinger",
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
        "Metadata/Items/Relics/Relic2x1",
        "Metadata/Items/Relics/Relic2x2",
        "Metadata/Items/Relics/Relic3x1",
        "Metadata/Items/Relics/Relic4x1",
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
        "Metadata/Items/MapFragments/CurrencyVaalFragments1Complete",
        "Metadata/Items/MapFragments/CurrencyVaalFragments2Complete",
        "Metadata/Items/MapFragments/CurrencyProphecyFragmentsComplete",
        "Metadata/Items/MapFragments/CurrencyShaperFragmentsComplete",
        "Metadata/Items/MapFragments/CurrencyElderFragmentsComplete",
        "Metadata/Items/MapFragments/CurrencyUberElderFragmentsComplete",
        "Metadata/Items/MapFragments/CurrencySirusFragmentsComplete",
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
        "Metadata/Items/Heist/QuestItems/HeistFinalObjectiveQuestWhakano3",
        "Metadata/Items/Heist/QuestItems/HeistFinalObjectiveQuestIsla3",
        "Metadata/Items/Heist/QuestContracts/HeistContractQuestNenet1",
        "Metadata/Items/Heist/QuestContracts/HeistContractQuestNenetRepeatable",
        "Metadata/Items/Masters/PirateTreasureKey",
        "Metadata/Items/QuestItems/AllFlameLanternDeepwater",
        # Misc
        "Metadata/Items/QuestItems/Labyrinth/Trinkets/VialOfPower",
        "Metadata/Items/QuestItems/Labyrinth/Trinkets/BlackRoseOfAnarchy",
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
