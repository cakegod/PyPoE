"""PoE 2 item data: selection exceptions, titles, levels and language strings."""

from PyPoE.wiki.items import ItemTitles, numbered_items
from PyPoE.wiki.selection import ItemExclusions

# Show implicit resistances in the local picker without assigning wiki titles.
DRAFT_SUFFIXES = {
    "Metadata/Items/Rings/FourRing13a": " (Fire and Cold)",
    "Metadata/Items/Rings/FourRing13b": " (Fire and Lightning)",
    "Metadata/Items/Rings/FourRing13c": " (Cold and Lightning)",
}

_ICONS = {
    # Skill Gems
    # Ascendancy granted
    **dict.fromkeys(
        (
            f"Metadata/Items/Gem/{name}"
            for name in (
                "SkillGemAscendancyAncestralSpirits",
                "SkillGemAscendancyBleedingConcoction",
                "SkillGemAscendancyBloodBoil",
                "SkillGemAscendancyDemonForm",
                "SkillGemAscendancyElementalExpression",
                "SkillGemAscendancyElementalStorm",
                "SkillGemAscendancyEncasedInJade",
                "SkillGemAscendancyExplosiveConcoction",
                "SkillGemAscendancyFireSpellOnHit",
                "SkillGemAscendancyFulminatingConcoction",
                "SkillGemAscendancyInfuseWeapon",
                "SkillGemAscendancyIntoTheBreach",
                "SkillGemAscendancyLifeRemnants",
                "SkillGemAscendancyManifestWeapon",
                "SkillGemAscendancyMeditate",
                "SkillGemAscendancyPoisonousConcoction",
                "SkillGemAscendancyRitualSacrifice",
                "SkillGemAscendancyShatteringConcoction",
                "SkillGemAscendancySorceryWard",
                "SkillGemAscendancySummonInfernalHound",
                "SkillGemAscendancySupportingFire",
                "SkillGemAscendancyTemperWeapon",
                "SkillGemAscendancyTemporalRift",
                "SkillGemAscendancyTimeFreeze",
                "SkillGemAscendancyTimeSnap",
                "SkillGemAscendancyUnboundAvatar",
                "SkillGemAscendancyUnleash",
                "SkillGemTriggeredAbyssalApparition",
                "SkillGemAscendanyMetaDeadeyeMarks",
                "SkillGemAscendancyInevitableAgony",
            )
        ),
        "Ascendancy",
    ),
    # Item granted
    **dict.fromkeys(
        (
            f"Metadata/Items/Gem/{name}"
            for name in (
                "SkillGemBoneBlast",
                "SkillGemChaoticInfusion",
                "SkillGemMalice",
                "SkillGemManaDrain",
                "SkillGemParry",
                "SkillGemShieldBlock",
                "SkillGemPlayerDefaultSpearThrow",
                "SkillGemBlinkSandPlayer",
                "SkillGemUniqueEarthboundTriggeredSpark",
                "SkillGemUniqueBreachLightningBolt",
                "SkillGemSolarOrb",
                "SkillGemCrossbowRequiem",
                "SkillGemSpellslinger",
                "SkillGemGeminiSurge",
                "SkillGemPhantasmalArrow",
                "SkillGemFeastOfFlesh",
                "SkillGemFulmination",
                "SkillGemPinnacleOfPower",
                "SkillGemPlayerDefault1HAxe",
                "SkillGemPlayerDefault2HAxe",
                "SkillGemPlayerDefaultAxeAxe",
                "SkillGemPlayerDefault1HSword",
                "SkillGemPlayerDefault2HSword",
                "SkillGemPlayerDefaultSwordSword",
                "SkillGemPlayerDefault1HMace",
                "SkillGemPlayerDefault2HMace",
                "SkillGemPlayerDefaultMaceMace",
                "SkillGemPlayerDefaultQuarterstaff",
                "SkillGemPlayerDefaultFlail",
                "SkillGemPlayerDefaultUnarmed",
                "SkillGemPlayerDefaultBow",
                "SkillGemPlayerDefaultCrossbow",
                "SkillGemPlayerDefaultSpear",
                "SkillGemPlayerDefaultDagger",
                "SkillGemPlayerDefaultDaggerDagger",
                "SkillGemPlayerDefaultClaw",
                "SkillGemPlayerDefaultClawClaw",
            )
        ),
        "Item",
    ),
    **dict.fromkeys(
        (
            f"Metadata/Items/Gems/{name}"
            for name in (
                "SkillGemCastOnBlock",
                "SkillGemCastOnCharmUse",
                "SkillGemChaosbolt",
                "SkillGemCorpseCloud",
                "SkillGemDiscipline",
                "SkillGemFirebolt",
                "SkillGemFreezingShards",
                "SkillGemLightningSpellOnHit",
                "SkillGemPowerSiphon",
                "SkillGemPurityOfFire",
                "SkillGemPurityOfIce",
                "SkillGemPurityOfLightning",
                "SkillGemSigilOfPower",
                "SkillGemSkeletalWarriorWeaponSkill",
                "SkillGemVolatileDead",
                "SkillGemLightningBolt",
                "SkillGemHisFoulEmergence",
                "SkillGemVileDisruption",
                "SkillGemScatteringCalamity",
                "SkillGemHisWinnowingFlame",
                "SkillGemValakosCharge",
                "SkillGemCracklingPalm",
                "SkillGemEnervatingNova",
                "SkillGemFuturePast",
                "SkillGemGalvanicField",
                "SkillGemImpurity",
            )
        ),
        "Item",
    ),
    "Metadata/items/Gems/SkillGemStaffUnleash": "Item",
    "Metadata/items/Gems/SkillGemStaffConsecrate": "Item",
    # Body armours
    "Metadata/Items/Armours/BodyArmours/FourBodyStrDex4aEndgame": "Cloaked Mail",
    "Metadata/Items/Armours/BodyArmours/FourBodyStrDex4bEndgame": "Cloaked Mail",
    "Metadata/Items/Armours/BodyArmours/FourBodyStrDex4cEndgame": "Cloaked Mail",
    # Gloves
    "Metadata/Items/Armours/Gloves/FourGlovesInt3Cruel": "Stitched Gloves",
    "Metadata/Items/Armours/Gloves/FourGlovesInt7": "Leopold's Applause",
    # Bucklers
    "Metadata/Items/Armours/Shields/FourShieldDex3Endgame": "Plated Buckler",
    "Metadata/Items/Armours/Shields/FourShieldDex11": "Ornate Buckler",
    # Quest items
    "Metadata/Items/QuestItems/Gallows/Act1/CrowbellSkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Act1/UnaSkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Act2/SerpentClanCasterBossDrop": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Act2/FinalLetterSkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Act3/QuadrillaSkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Act4/BlindBeastSkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Interlude/FrozenPrisonerSkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Interlude/IceTusksSkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Interlude/InterludePart2SkillBook": "Book of Specialisation",
    "Metadata/Items/QuestItems/Gallows/Interlude/InterludeFinalSkillBook": "Book of Specialisation",
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookGeneric", (1, 3, 6, 9, 12, 15)),
        "Crystalline Core of Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookUniqueMaps", range(1, 6)),
        "Book of Unique Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookPinnacle", range(1, 5)),
        "Arbiter's Book of Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookBreach", range(1, 5)),
        "Otherworldly Book of Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookDelirium", range(1, 5)),
        "Deranging Book of Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookRitual", range(1, 5)),
        "Ritualistic Book of Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookExpedition", range(1, 5)),
        "Runic Book of Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookAbyss", range(1, 5)),
        "Lightless Book of Knowledge",
    ),
    **dict.fromkeys(
        numbered_items("QuestItems/SkillBooks/AtlasSkillBookBoss", range(1, 6)),
        "Vanquisher's Book of Knowledge",
    ),
    "Metadata/Items/QuestItems/Gallows/Act1/ManorGargoyleDropCruel": "Candlemass' Essence",
    "Metadata/Items/QuestItems/Gallows/Act3/GoldIdol4": "Golden Idol",
    "Metadata/Items/QuestItems/Gallows/Act3/GoldIdol5": "Grand Idol",
    "Metadata/Items/QuestItems/Gallows/Act3/GoldIdol6": "Glorious Idol",
    "Metadata/Items/QuestItems/Gallows/Act3/SnakeLadyPotionConsumable4": "Venom Draught of Stone",
    "Metadata/Items/QuestItems/Gallows/Act3/SnakeLadyPotionConsumable5": "Venom Draught of the Veil",
    "Metadata/Items/QuestItems/Gallows/Act3/SnakeLadyPotionConsumable6": "Venom Draught of Clarity",
}


_DISPLAY_NAMES = {
    "English": {
        # Support Gems
        "Metadata/Items/Gem/SupportGemLivingLightning": "Living Lightning I",
        "Metadata/Items/Gem/SupportGemAmbrosia": "Ambrosia I",
        "Metadata/Items/Gem/SupportGemSingleOut": "Mark for Death I",
        "Metadata/Items/Gems/SupportGemMarkOfSiphoning": "Mark of Siphoning I",
        "Metadata/Items/Gems/SupportGemThrillOfTheKill": "Thrill of the Kill I",
        "Metadata/Items/Gems/SupportGemExplosiveGrowth": "Accelerated Growth I",
        "Metadata/Items/Gems/SupportGemFanTheFlames": "Fan The Flames I",
        # Quest Items
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookGeneric1": "Crystalline Core of Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookUniqueMaps1": "Book of Unique Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookPinnacle1": "Arbiter's Book of Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookBreach1": "Otherworldly Book of Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookDelirium1": "Deranging Book of Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookRitual1": "Ritualistic Book of Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookExpedition1": "Runic Book of Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookAbyss1": "Lightless Book of Knowledge",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookBoss1": "Vanquisher's Book of Knowledge",
        # Uncut Gems
        "Metadata/Items/Gems/SkillGemUncut1": "Uncut Skill Gem",
        "Metadata/Items/Gems/SupportGemUncut1": "Uncut Support Gem",
        "Metadata/Items/Gems/ReservationGemUncut4": "Uncut Spirit Gem",
        "Metadata/Items/Gems/SkillGemUncutQuest1": "Uncut Skill Gem",
    }
}

_SUFFIXES = {
    "English": {
        # Skill Gems
        "Metadata/Items/Gem/SkillGemAscendancyUnleash": " (Chronomancer skill)",
        "Metadata/items/Gems/SkillGemStaffUnleash": " (skill)",
        "Metadata/Items/Gems/SkillGemFlammability": " (skill gem)",
        "Metadata/Items/Gem/SkillGemUniqueBreachLightningBolt": " (Choir of the Storm)",
        "Metadata/Items/Gems/SkillGemLightningBolt": "",
        "Metadata/Items/Gem/SkillGemBlinkSandPlayer": " (Sands of Silk)",
        "Metadata/Items/Gem/SkillGemBlink": "",
        "Metadata/Items/Gem/SkillGemUniqueEarthboundTriggeredSpark": " (Earthbound)",
        "Metadata/Items/Gems/SkillGemSpark": "",
        "Metadata/Items/Gems/SkillGemBriarpatch": " (skill gem)",
        # Weapon attacks
        "Metadata/Items/Gem/SkillGemPlayerDefault1HAxe": " (one hand)",
        "Metadata/Items/Gem/SkillGemPlayerDefault2HAxe": " (two hand)",
        "Metadata/Items/Gem/SkillGemPlayerDefaultAxeAxe": " (dual wield)",
        "Metadata/Items/Gem/SkillGemPlayerDefault1HSword": " (one hand)",
        "Metadata/Items/Gem/SkillGemPlayerDefault2HSword": " (two hand)",
        "Metadata/Items/Gem/SkillGemPlayerDefaultSwordSword": " (dual wield)",
        "Metadata/Items/Gem/SkillGemPlayerDefault1HMace": " (one hand)",
        "Metadata/Items/Gem/SkillGemPlayerDefault2HMace": " (two hand)",
        "Metadata/Items/Gem/SkillGemPlayerDefaultMaceMace": " (dual wield)",
        "Metadata/Items/Gem/SkillGemPlayerDefaultSpear": "",
        "Metadata/Items/Gem/SkillGemPlayerDefaultDagger": "",
        "Metadata/Items/Gem/SkillGemPlayerDefaultDaggerDagger": " (dual wield)",
        "Metadata/Items/Gem/SkillGemPlayerDefaultClaw": "",
        "Metadata/Items/Gem/SkillGemPlayerDefaultClawClaw": " (dual wield)",
        # Support Gems
        "Metadata/Items/Gems/SupportGemArcaneSurge": " (support gem)",
        "Metadata/Items/Gems/SupportGemElectrocute": " (support gem)",
        "Metadata/Items/Gems/SupportGemFork": " (support gem)",
        "Metadata/Items/Gems/SupportGemGlaciation": " (support gem)",
        "Metadata/Items/Gem/SupportGemHinder": " (support gem)",
        "Metadata/Items/Gem/SupportGemImpale": " (support gem)",
        "Metadata/Items/Gems/SupportGemBludgeon": " (support gem)",
        "Metadata/Items/Gems/SupportGemMaim": " (support gem)",
        "Metadata/Items/Gems/SupportGemConduction": " (support gem)",
        "Metadata/Items/Gem/SupportGemVolatility": " (support gem)",
        "Metadata/Items/Gem/SupportGemIncision": " (support gem)",
        "Metadata/Items/Gems/SupportGemUnleash": "",
        # Uncut Gems
        "Metadata/Items/Gems/SkillGemUncutQuest1": " (quest item)",
        # Body armours
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex4aEndgame": " (Fire)",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex4bEndgame": " (Cold)",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex4cEndgame": " (Lightning)",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex12a": " (Fire)",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex12b": " (Cold)",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex12c": " (Lightning)",
        # Gloves
        # Bucklers
        # Ornate
        "Metadata/Items/Armours/Shields/FourShieldDex3Endgame": "",
        "Metadata/Items/Armours/Shields/FourShieldDex11": " (unique only)",
        # Sceptres
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6a": " (Fire)",
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6b": " (Cold)",
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6c": " (Lightning)",
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptreUnique1": " (base type)",
        # Rings
        "Metadata/Items/Rings/FourRingBase": " (base type)",
        # Quest items
        "Metadata/Items/QuestItems/Gallows/Act1/CrowbellSkillBook": " (The Crowbell)",
        "Metadata/Items/QuestItems/Gallows/Act1/UnaSkillBook": " (The Lost Lute)",
        "Metadata/Items/QuestItems/Gallows/Act2/SerpentClanCasterBossDrop": " (Kabala, Constrictor Queen)",
        "Metadata/Items/QuestItems/Gallows/Act2/FinalLetterSkillBook": " (Tradition's Toll)",
        "Metadata/Items/QuestItems/Gallows/Act3/QuadrillaSkillBook": " (Mighty Silverfist)",
        "Metadata/Items/QuestItems/Gallows/Interlude/IceTusksSkillBook": " (Howling Winds)",
        "Metadata/Items/QuestItems/Gallows/Interlude/InterludePart2SkillBook": " (Clearing the Way)",
        "Metadata/Items/QuestItems/Gallows/Interlude/InterludeFinalSkillBook": " (Interlude)",
        "Metadata/Items/QuestItems/Gallows/Act1/ManorGargoyleDrop": "",
        "Metadata/Items/QuestItems/Gallows/Act1/ManorGargoyleDropCruel": " (Cruel)",
        # Map fragments
        "Metadata/Items/MapFragments/CurrencyAfflictionFragment": " (map fragment)",
    },
}

TITLES = ItemTitles(
    suffixes=_SUFFIXES,
    names=_DISPLAY_NAMES,
    icons=_ICONS,
)

_CLASSES = {
    "HiddenItem",
    "AtlasUpgradeItem",
    "PantheonSoul",
    "MiscMapItem",
    "UniqueFragment",
    "IncursionItem",
    "Incubator",
    "ArchnemesisMod",
    "SentinelDrone",
    "MemoryLine",
    "SanctumSpecialRelic",
    "SkillGemToken",
    # Delve (poe1)
    "DelveSocketableCurrency",
    "DelveStackableSocketableCurrency",
    # Heist (poe1)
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
    # Retired classes replaced by stackable items
    "PinnacleKey_OLD",
    "UncutSkillGem_OLD",
    "UncutSupportGem_OLD",
    "UncutReservationGem_OLD",
    # Not released yet
    "Dagger",
    "Claw",
    "TrapTool",
    "Flail",
    "One Hand Sword",
    "Two Hand Sword",
    "One Hand Axe",
    "Two Hand Axe",
    "DivinationCard",
    # Skills are not supported 100% yet
    "Active Skill Gem",
    "Meta Skill Gem",
    "Support Skill Gem",
    # 0.4.0 Atziri's temple stuff
    "IncursionArm",
    "IncursionLeg",
}

_PATTERNS = {
    "Active Skill Gem": {
        r"SkillGemUnknown",
    },
    "Support Skill Gem": {
        r"SupportGemUnknown",
    },
    "UncutSkillGemStackable": {
        r"SkillGemUncut(?!1$)\d+",
    },
    "UncutSupportGemStackable": {
        r"SupportGemUncut(?!1$)\d+",
    },
    "UncutReservationGemStackable": {
        r"ReservationGemUncut(?!4$)\d+",
    },
    "StackableCurrency": {
        r"CurrencyEldritch",
        r"ScoutingReports",
        r"CurrencySealMap",
        r"CurrencyItemisedSextant",
        r"CurrencyHellscape",
        r"HarvestSeed",
        r"CurrencyLegion",
        r"CurrencyIncursionVial",
        r"CurrencyDelveCrafting",
        r"CurrencyBreach[^S]",
        r"CurrencyHarbinger",
        r"SentinelCurrency",
        r"BestiaryNet",
        r"RandomFossilOutcome",
        r"CurrencyAddAtlasMod",
    },
    "IncubatorStackable": {
        r"CurrencyIncubation",
    },
    "MapFragment": {
        r"Scarabs",
        r"CurrencyOfferingToTheGoddess",
        r"CurrencyLegion",
        r"Maven/MavenMap",
        r"CurrencyVaalFragment",
        r"CurrencyElderFragment",
        r"CurrencyShaperFragment",
        r"CurrencyProphecyFragment",
        r"CurrencyUberElderFragment",
        r"CurrencySirusFragment",
    },
    "MiscMapItem": {
        r"Maven/MavenMap",
    },
    "Breachstone": {
        r"CurrencyBreachFragment.+",
    },
    "QuestItem": {
        r"SkillBooks/Book-a",
        r"Heist/QuestItems",
        r"Heist/QuestContracts",
        r"ShaperMemoryFragments",
        r"MapUpgrades",
        r"Maven/MavenMap",
        r"MapFragments/Primordial/Quest",
    },
}

_IDS = frozenset(
    {
        # Skill Gems
        "Metadata/Items/Gem/SkillGemAscendancyUnleash",  # because have the same skill_id as staff one
        "Metadata/Items/Gem/SkillGemUnusable",
        "Metadata/Items/Gems/SkillGemSummonBeast",
        "Metadata/Items/Gems/SkillGemSummonSpectre",
        "Metadata/Items/Gems/SkillGemWither",
        "Metadata/Items/Gems/SkillGemCastOnDeath",
        "Metadata/Items/Gems/SkillGemCastOnMeleeKill",
        "Metadata/Items/Gems/SkillGemCastOnMeleeStun",
        "Metadata/Items/Gems/SkillGemCastWhenDamageTaken",
        "Metadata/Items/Gems/SkillGemCastWhenStunned",
        "Metadata/Items/Gems/SkillGemCastWhileChannelling",
        "Metadata/Items/Gems/SkillGemDarkPact",
        "Metadata/Items/Gems/SkillGemDemonMagus",
        "Metadata/Items/Gem/SkillGemDetonateMinion",
        "Metadata/Items/Gem/SkillGemElementalSiphon",
        "Metadata/Items/Gems/SkillGemExsanguinate",
        "Metadata/Items/Gem/SkillGemHydra",
        "Metadata/Items/Gems/SkillGemShroud",
        "Metadata/Items/Gems/SkillGemSoulrend",
        "Metadata/Items/Gems/SkillGemSpinningInferno",
        "Metadata/Items/Gems/SkillGemSummonMercenaryCompanion",
        "Metadata/Items/Gem/SkillGemPlaytestAttack",
        "Metadata/Items/Gem/SkillGemPlaytestSpell",
        "Metadata/Items/Gem/SkillGemPlaytestSlam",
        "Metadata/Items/Gem/SkillGemPlayerDefaultSpearOffHand",
        # Item granted versions
        "Metadata/Items/Gems/SkillGemSkeletalWarrior",
        "Metadata/Items/Gems/SkillGemCorpsewadeCorpseCloud",
        "Metadata/Items/Gem/SkillGemUniqueDuskVigilTriggeredBlazingCluster",
        "Metadata/Items/Gems/UniqueSkillGemHeraldOfAsh",
        "Metadata/Items/Gems/UniqueSkillGemHeraldOfIce",
        "Metadata/Items/Gems/UniqueSkillGemHeraldOfThunder",
        "Metadata/Items/Gems/UniqueSkillGemWitheringPresence",
        # New 0.3.0
        "Metadata/Items/Gem/SkillGemIceFragments",
        "Metadata/Items/Gems/SkillGemGraveCommand",
        "Metadata/Items/Gems/SkillGemDarkTempest",
        "Metadata/Items/Gems/SkillGemCastCurseOnBlock",
        "Metadata/Items/Gems/SkillGemSoulCrystal",
        # New 0.4.0
        "Metadata/Items/Gem/SkillGemPrimalAvatar",
        "Metadata/Items/Gems/SkillGemRunicTempering",
        # Unreleased weapon default attacks
        "Metadata/Items/Gem/SkillGemPlayerDefault1HAxe",
        "Metadata/Items/Gem/SkillGemPlayerDefault2HAxe",
        "Metadata/Items/Gem/SkillGemPlayerDefaultAxeAxe",
        "Metadata/Items/Gem/SkillGemPlayerDefault1HSword",
        "Metadata/Items/Gem/SkillGemPlayerDefault2HSword",
        "Metadata/Items/Gem/SkillGemPlayerDefaultSwordSword",
        "Metadata/Items/Gem/SkillGemPlayerDefaultFlail",
        "Metadata/Items/Gem/SkillGemPlayerDefaultDagger",
        "Metadata/Items/Gem/SkillGemPlayerDefaultDaggerDagger",
        "Metadata/Items/Gem/SkillGemPlayerDefaultClaw",
        "Metadata/Items/Gem/SkillGemPlayerDefaultClawClaw",
        # Support Gems
        "Metadata/Items/Gems/SupportGemChanceToFreeze",
        "Metadata/Items/Gems/SupportEnervation",
        "Metadata/Items/Gems/SupportGemFusillade",
        "Metadata/Items/Gems/SupportGemFrozenVortex",
        "Metadata/Items/Gems/SupportGemInfusion",
        "Metadata/Items/Gems/SupportGemInvocation",
        "Metadata/Items/Gem/SupportGemNadir",
        "Metadata/Items/Gem/SupportGemSoulbreaker",
        "Metadata/Items/Gems/SupportGemSpreadingFrost",
        "Metadata/Items/Gem/SupportGemUndermine",
        "Metadata/Items/Gem/SupportGemHoarfrost",
        "Metadata/Items/Gems/SupportGemShockSiphon",
        # New 0.3.0
        "Metadata/Items/Gem/SupportGemAdhereThree",
        "Metadata/Items/Gems/SupportGemAftershockThree",
        "Metadata/Items/Gem/SupportGemAncestralCallThree",
        "Metadata/Items/Gems/SupportGemDiscombobulate",  # EA only
        "Metadata/Items/Gem/SupportGemBloodintheEyes",  # EA only
        "Metadata/Items/Gems/SupportGemOverabundanceThree",
        "Metadata/Items/Gems/SupportGemPersistenceThree",
        "Metadata/Items/Gem/SupportGemGrudge",
        "Metadata/Items/Gem/SupportGemUnsteadyTempo",  # Removed
        # New 0.3.1
        "Metadata/Items/Gem/SupportGemFlamePillar",
        # New 0.4.0
        "Metadata/Items/Gem/SupportGemHideOfHelbrym",
        "Metadata/Items/Gem/SupportGemAtzirisCommunion",
        "Metadata/Items/Gem/SupportGemRicochetThree",  # EA only
        "Metadata/Items/Gem/SupportGemGreatwoodTwo",  # Removed
        "Metadata/Items/Gems/SupportGemFontofRage",  # Removed
        # Uncut Gems
        # Amulets
        "Metadata/Items/Amulets/FourAmuletDelirium1",
        # Rings
        "Metadata/Items/Rings/RingDemigods1",
        # Belts
        "Metadata/Items/Belts/BeltDemigods1",
        # Charms
        "Metadata/Items/Flasks/FourCharm13",
        # Body armours
        "Metadata/Items/Armours/BodyArmours/BodyDemigods1",
        "Metadata/Items/Armours/BodyArmours/FourBodyDemigod",
        *numbered_items("Armours/BodyArmours/FourBodyDexInt", range(8, 14)),
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex10",
        *numbered_items("Armours/BodyArmours/FourBodyStrInt", (10, 11, 13)),
        *numbered_items("Armours/BodyArmours/FourBodyStr", (11, 13, 15)),
        "Metadata/Items/Armours/BodyArmours/FourBodyInt11",
        *numbered_items("Armours/BodyArmours/FourBodyDex", range(12, 15)),
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex12a",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex12b",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex12c",
        "Metadata/Items/Armours/BodyArmours/FourBodyStrDex13",
        # Helmets
        "Metadata/Items/Armours/Helmets/HelmetWreath1",
        "Metadata/Items/Armours/Helmets/HelmetDemigods1",
        "Metadata/Items/Armours/Helmets/FourHelmetDexInt7",
        "Metadata/Items/Armours/Helmets/FourHelmetStrInt7",
        "Metadata/Items/Armours/Helmets/FourHelmetStrDex8",
        "Metadata/Items/Armours/Helmets/FourHelmetStrInt8",
        *numbered_items("Armours/Helmets/FourHelmetStr", range(9, 12)),
        "Metadata/Items/Armours/Helmets/FourHelmetInt9",
        "Metadata/Items/Armours/Helmets/FourHelmetInt10",
        # Gloves
        "Metadata/Items/Armours/Gloves/GlovesDemigods1",
        "Metadata/Items/Armours/Gloves/FourGlovesDemigod",
        "Metadata/Items/Armours/Gloves/FourGlovesStrInt5",
        "Metadata/Items/Armours/Gloves/FourGlovesStrInt6",
        "Metadata/Items/Armours/Gloves/FourGlovesDex7",
        "Metadata/Items/Armours/Gloves/FourGlovesDex8",
        "Metadata/Items/Armours/Gloves/FourGlovesStr8",
        "Metadata/Items/Armours/Gloves/FourGlovesInt8",
        # Boots
        "Metadata/Items/Armours/Boots/BootsDemigods1",
        "Metadata/Items/Armours/Boots/FourBootsDemigod",
        "Metadata/Items/Armours/Boots/FourBootsStrDex5",
        "Metadata/Items/Armours/Boots/FourBootsStrInt5",
        "Metadata/Items/Armours/Boots/FourBootsStrDex6",
        "Metadata/Items/Armours/Boots/FourBootsDexInt6",
        "Metadata/Items/Armours/Boots/FourBootsStrInt6",
        "Metadata/Items/Armours/Boots/FourBootsDex7",
        "Metadata/Items/Armours/Boots/FourBootsStr7",
        "Metadata/Items/Armours/Boots/FourBootsInt7",
        "Metadata/Items/Armours/Boots/FourBootsDex8",
        "Metadata/Items/Armours/Boots/FourBootsStr8",
        "Metadata/Items/Armours/Boots/FourBootsInt8",
        # Shields
        "Metadata/Items/Armours/Shields/ShieldDemigods",
        "Metadata/Items/Armours/Shields/FourShieldDemigod",
        *numbered_items("Armours/Shields/FourShieldStrDex", range(9, 12)),
        *numbered_items("Armours/Shields/FourShieldStrInt", range(9, 12)),
        "Metadata/Items/Armours/Shields/FourShieldStr11",
        "Metadata/Items/Armours/Shields/FourShieldStr12",
        # Bucklers
        "Metadata/Items/Armours/Shields/FourShieldDex13",
        # Foci
        *numbered_items("Armours/Focii/FourFocus", range(11, 14)),
        # Bows
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow9Endgame",
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow11",
        "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow12",
        # Crossbows
        *numbered_items("Weapons/TwoHandWeapons/Crossbows/FourCrossbow", range(11, 14)),
        # Quarterstaves
        "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff11",
        "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourQuarterstaff12",
        # Staves
        *numbered_items("Weapons/TwoHandWeapons/Staves/FourStaff", (4, 7, 9, 13, 14)),
        # Wands
        *numbered_items("Weapons/OneHandWeapons/Wands/FourWand", range(9, 13)),
        # Sceptres
        *numbered_items("Weapons/OneHandWeapons/Sceptres/FourSceptre", (3, 5, 7, 8, 9, 11, 12, 13)),
        # Maces
        "Metadata/Items/Weapons/OneHandWeapons/OneHandMaces/FourOneHandMace11",
        "Metadata/Items/Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMace11",
        "Metadata/Items/Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMace12",
        # Spears
        # EA only, mod have 50% while item 100%
        # "Metadata/Items/Weapons/OneHandWeapons/OneHandSpears/FourSpear12",
        # Fishing rods
        "Metadata/Items/Weapons/TwoHandWeapon/FishingRods/FishingRod1",
        # Currency items
        "Metadata/Items/Currency/CurrencyIdentificationShard",
        "Metadata/Items/Currency/CurrencyPortal",
        "Metadata/Items/Currency/CurrencyPassiveRefund",
        "Metadata/Items/Currency/CurrencyAtlasPassiveRefund",
        "Metadata/Items/Currency/CurrencyConvertToNormal",
        "Metadata/Items/Currency/CurrencyUpgradeToRareShard",
        "Metadata/Items/Currency/CurrencyRerollMagic",
        "Metadata/Items/Currency/CurrencyRerollMagicShard",
        "Metadata/Items/Currency/CurrencyRerollRareShard",
        "Metadata/Items/Currency/CurrencyRerollUnique",
        "Metadata/Items/Currency/CurrencyRerollUniqueShard",
        "Metadata/Items/Currency/CurrencyAddModToRareShard",
        "Metadata/Items/Currency/CurrencyFractureRareShard",
        "Metadata/Items/Currency/CurrencyDuplicateShard",
        "Metadata/Items/Currency/CurrencyRerollSocketColours",
        "Metadata/Items/Currency/CurrencyRerollSocketLinks",
        "Metadata/Items/Currency/CurrencyRerollImplicit",
        "Metadata/Items/Currency/CurrencyRerollDefences",
        "Metadata/Items/Currency/CurrencyStrongboxQuality",
        "Metadata/Items/Currency/CurrencyStrongboxQualityShard",
        "Metadata/Items/Currency/CurrencyStrongboxQualityInfused",
        "Metadata/Items/Currency/CurrencyEnkindlingOrb",
        "Metadata/Items/Currency/CurrencyInstillingOrb",
        "Metadata/Items/Currency/CurrencyRerollSkillQualityType",
        "Metadata/Items/Currency/CurrencyRerollSupportQualityType",
        "Metadata/Items/Currency/CurrencyAddGemExperience",
        "Metadata/Items/Currency/CurrencyRemoveModShard",
        "Metadata/Items/Currency/CurrencyUpgradeMapTier",
        "Metadata/Items/Currency/CurrencyUpgradeMapTierShard",
        "Metadata/Items/Currency/CurrencyRerollMapType",
        "Metadata/Items/Currency/CurrencyRerollMapTypeShard",
        "Metadata/Items/Currency/CurrencyImprint",
        "Metadata/Items/Currency/CurrencyImprintOrb",
        "Metadata/Items/Currency/CurrencyExtractOil",
        "Metadata/Items/Currency/CurrencyItemiseCapturedMonster",
        "Metadata/Items/Currency/CurrencyItemisedCapturedMonster",
        "Metadata/Items/Currency/CurrencyUpgradeToRareAndSetSockets",
        "Metadata/Items/Currency/CurrencyUpgradeToRareAndSetSocketsShard",
        "Metadata/Items/Currency/CurrencyConflictOrb",
        "Metadata/Items/Currency/CurrencyUpgradeInfluenceMod",
        "Metadata/Items/Currency/CurrencySilverCoin",
        "Metadata/Items/Currency/CurrencyRitualSplinter",
        "Metadata/Items/Currency/CurrencyRitualStone",
        "Metadata/Items/MapFragments/CurrencyHarvestBossKey",
        "Metadata/Items/Heist/HeistCoin",
        "Metadata/Items/Currency/CurrencyHeistArmourEnchant",
        "Metadata/Items/Currency/CurrencyHeistWeaponEnchant",
        "Metadata/Items/AtlasExiles/AddModToRareCrusader",
        "Metadata/Items/AtlasExiles/AddModToRareHunter",
        "Metadata/Items/AtlasExiles/AddModToRareRedeemer",
        "Metadata/Items/AtlasExiles/AddModToRareWarlord",
        "Metadata/Items/AtlasExiles/ApplyInfluence",
        "Metadata/Items/Currency/CurrencyMapQuality",
        "Metadata/Items/Currency/CurrencyItemisedProphecy",
        "Metadata/Items/Currency/CurrencyPerandusCoin",
        "Metadata/Items/Currency/CurrencyItemiseSextantModifier",
        "Metadata/Items/Currency/CurrencyRespecShapersOrb",
        "Metadata/Items/Currency/CurrencyToucanFeather",
        "Metadata/Items/Currency/CurrencyKiwiFeather",
        "Metadata/Items/Currency/CurrencyVultureFeather",
        "Metadata/Items/Currency/CurrencyPeacockFeather",
        "Metadata/Items/Currency/CurrencySkillGemToken",
        "Metadata/Items/Currency/CurrencyIncursionCorrupt1",
        # New 0.4.0
        "Metadata/Items/Currency/CurrencyIncursionExtractAllSocketablesBench",
        # SoulCores
        # Tempered runes
        "Metadata/Items/SoulCores/RunePhysicalLesser",
        "Metadata/Items/SoulCores/RunePhysical",
        "Metadata/Items/SoulCores/RunePhysicalGreater",
        # Vault key items
        "Metadata/Items/MapFragments/VaultKeySanctumBase",
        "Metadata/Items/MapFragments/ClassicVaultKey",
        "Metadata/Items/MapFragments/UberShaperVaultKey",
        "Metadata/Items/MapFragments/UberUberElderVaultKey",
        "Metadata/Items/MapFragments/UberVenariusVaultKey",
        "Metadata/Items/MapFragments/UberSirusVaultKey",
        "Metadata/Items/MapFragments/UberMavenVaultKey",
        "Metadata/Items/MapFragments/UberSearingExarchVaultKey",
        "Metadata/Items/MapFragments/UberEaterOfWorldsVaultKey",
        "Metadata/Items/MapFragments/VaalVaultKey",
        "Metadata/Items/MapFragments/VoidbornVaultKey",
        "Metadata/Items/MapFragments/TencentVoidbornVaultKey",
        "Metadata/Items/MapFragments/340VaultKey",
        # Quest items
        # Books merged into 1
        "Metadata/Items/QuestItems/Gallows/Act1/UnaSkillBook",
        "Metadata/Items/QuestItems/Gallows/Act2/SerpentClanCasterBossDrop",
        "Metadata/Items/QuestItems/Gallows/Act2/FinalLetterSkillBook",
        "Metadata/Items/QuestItems/Gallows/Act3/QuadrillaSkillBook",
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookGeneric", range(2, 16)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookUniqueMaps", range(2, 6)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookPinnacle", range(2, 5)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookBreach", range(2, 5)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookDelirium", range(2, 5)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookRitual", range(2, 5)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookExpedition", range(2, 5)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookAbyss", range(2, 5)),
        *numbered_items("QuestItems/SkillBooks/AtlasSkillBookBoss", range(2, 6)),
        # New in PoE2
        "Metadata/Items/QuestItems/Gallows/Act3/BogWitchSkillBook",
        "Metadata/Items/QuestItems/Gallows/Act1/FinnsPotion",
        "Metadata/Items/QuestItems/Gallows/Act2/BurningHeart",
        "Metadata/Items/QuestItems/Gallows/Act2/DjinnFlaskEmpty",
        "Metadata/Items/QuestItems/Gallows/Act2/DjinnFlaskFull",
        "Metadata/Items/QuestItems/Gallows/Act2/MaggotHusk",
        # New 0.3.0
        "Metadata/Items/QuestItems/Gallows/Interlude/QimarWaterVial_02",
        "Metadata/Items/QuestItems/Gallows/Interlude/QimarWaterVial_03",
        "Metadata/Items/QuestItems/Gallows/Act4/PrisonerRegeneratingLiver",
        "Metadata/Items/QuestItems/Gallows/Act4/HalfDigestedSulphite",
        "Metadata/Items/QuestItems/Gallows/Act4/ScourgeOfTheSkiesTalons",
        # Old from PoE1
        "Metadata/Items/QuestItems/SkillBooks/DelevelBook",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookElder",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookMaven",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookTangle",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookCleansingFire",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookInfiniteHunger",
        "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookBlackStar",
        *numbered_items("QuestItems/SkillBooks/Descent2_", range(1, 5)),
        "Metadata/Items/QuestItems/Act11/MavenMapDeviceAlteration",
        "Metadata/Items/QuestItems/Act11/TangleMapDeviceAlteration",
        "Metadata/Items/QuestItems/Act11/CleansingFireMapDeviceAlteration",
        "Metadata/Items/QuestItems/Sentinel/Controller",
        # Instance items
        "Metadata/Items/QuestItems/Gallows/Act4/PrisonKey",
        "Metadata/Items/QuestItems/Gallows/Act4/Shovel",
        # Misc
        # New in PoE2
        "Metadata/Items/Ultimatum/UltimatumKeySpecial",
        "Metadata/Items/Sanctum/SanctumBronzeKeyDrop",
        "Metadata/Items/Sanctum/SanctumSilverKeyDrop",
        "Metadata/Items/Sanctum/SanctumGoldKeyDrop",
        "Metadata/Items/QuestItems/Gallows/Act3/VaalKeyGemMedium2",
        "Metadata/Items/QuestItems/Gallows/Act3/VaalKeyGemMedium3",
        *numbered_items("QuestItems/Gallows/Act3/VaalKeyGem", range(2, 6)),
        # Old from PoE1
        "Metadata/Items/Heist/HeistEquipmentToolTest",
        "Metadata/Items/Heist/HeistEquipmentWeaponTest",
        "Metadata/Items/Heist/HeistEquipmentUtilityTest",
        "Metadata/Items/Heist/HeistEquipmentRewardTest",
        "Metadata/Items/Weapons/OneHandWeapons/OneHandSwords/StormBladeOneHand",
        "Metadata/Items/Weapons/TwoHandWeapons/TwoHandSwords/StormBladeTwoHand",
        "Metadata/Items/Weapons/OneHandWeapons/Daggers/EtherealBlade1",
        "Metadata/items/Weapons/OneHandWeapons/OneHandSwords/OneHandSwordDemigods1",
        "Metadata/Items/Classic/MysteryLeaguestone",
        "Metadata/Items/MapFragments/CurrencyFragmentPantheonFlask",
        "Metadata/Items/MapFragments/RitualFragment",
        "Metadata/Items/MapFragments/CurrencyMavenKey",
        "Metadata/Items/MapFragments/CurrencyMavenKeyFragment",
        # Old map fragments
        *numbered_items("MapFragments/VaalFragment1_", range(1, 5)),
        *numbered_items("MapFragments/VaalFragment2_", range(1, 5)),
        *numbered_items("MapFragments/ProphecyFragment", range(1, 5)),
        *numbered_items("MapFragments/ShaperFragment", range(1, 5)),
        "Metadata/Items/MapFragments/FragmentPantheonFlask",
        "Metadata/Items/MapFragments/BreachFragmentFire",
        "Metadata/Items/MapFragments/BreachFragmentCold",
        "Metadata/Items/MapFragments/BreachFragmentLightning",
        "Metadata/Items/MapFragments/BreachFragmentPhysical",
        "Metadata/Items/MapFragments/BreachFragmentChaos",
        "Metadata/Items/Labyrinth/OfferingToTheGoddess",
    }
)

EXCLUSIONS = ItemExclusions.compile(_IDS, _CLASSES, _PATTERNS)

IGNORE_DROP_LEVEL_CLASSES = (
    "Active Skill Gem",
    "Meta Skill Gem",
    "InstanceLocalItem",
)

# For some reason these items have different drop level in game and in BaseItemTypes.dat
DROP_LEVEL_BY_ID = {
    # Amulets
    "Metadata/Items/Amulets/FourAmulet8": 22,
    # Sceptres
    "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6a": 24,
    "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6b": 24,
    "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6c": 24,
    "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptreUnique1": 24,
}

REQUIRED_LEVEL_BY_ID = {
    # Amulets
    "Metadata/Items/Amulets/FourAmulet8": 24,
    # Staves
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourStaff3": 1,
}

# Inherent skills on these item classes can roll levels 1-20.
INHERENT_SKILL_LEVEL_CLASSES = {
    "Claw",
    "Dagger",
    "One Hand Sword",
    "One Hand Axe",
    "One Hand Mace",
    "Bow",
    "Two Hand Sword",
    "Two Hand Axe",
    "Two Hand Mace",
    "Talisman",
    "FishingRod",
    "Warstaff",
    "Crossbow",
    "Flail",
    "Sceptre",
    "Wand",
    "Staff",
}
# The effect table has rows above 20, but 0.3.0 caps inherent skill rolls at 20.
INHERENT_SKILL_MAX_LEVEL = 20
INHERENT_SKILL_FIXED_LEVELS = {"ShieldBlockPlayer", "ParryPlayer", "SpearThrowPlayer"}

LANG = {
    "English": {
        "Low": "Low Tier",
        "Mid": "Mid Tier",
        "High": "High Tier",
        "Uber": "Max Tier",
        "decoration": "%s (%s %s decoration)",
        "decoration_wounded": "%s (%s %s decoration, Wounded)",
        "of": "%s of %s",
        "descent": "Descent",
    },
}
