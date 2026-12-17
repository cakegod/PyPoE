"""PoE 2 item data: selection exceptions, titles, levels and language strings."""

from PyPoE.wiki.item_fields import COMMON_WEAPONS
from PyPoE.wiki.items import (
    HEIST_TEST_ITEMS,
    LEGACY_MAP_FRAGMENTS,
    ItemTitles,
    named_items,
    numbered_items,
)
from PyPoE.wiki.selection import ItemExclusions

# Show implicit resistances in the local picker without assigning wiki titles.
DRAFT_SUFFIXES = {
    "Metadata/Items/Rings/FourRing13a": " (Fire and Cold)",
    "Metadata/Items/Rings/FourRing13b": " (Fire and Lightning)",
    "Metadata/Items/Rings/FourRing13c": " (Cold and Lightning)",
}

_ATLAS_BOOK = "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBook"
# The first book targets the series page. Keep its numbered client name in the infobox.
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


def _variants(prefix: str, *rows: tuple[str, str | None, bool]):
    """Full ID, English title suffix and exclusion. None defers to regular name handling."""
    return tuple((prefix + name, suffix, excluded) for name, suffix, excluded in rows)


# An explicit empty suffix selects the unsuffixed title even when names collide.
_DEFAULT_ATTACKS = _variants(
    "Metadata/Items/Gem/SkillGemPlayerDefault",
    ("1HAxe", " (one hand)", True),
    ("2HAxe", " (two hand)", True),
    ("AxeAxe", " (dual wield)", True),
    ("1HSword", " (one hand)", True),
    ("2HSword", " (two hand)", True),
    ("SwordSword", " (dual wield)", True),
    ("1HMace", " (one hand)", False),
    ("2HMace", " (two hand)", False),
    ("MaceMace", " (dual wield)", False),
    ("Quarterstaff", None, False),
    ("Flail", None, True),
    ("Unarmed", None, False),
    ("Bow", None, False),
    ("Crossbow", None, False),
    ("Spear", "", False),
    ("Dagger", "", True),
    ("DaggerDagger", " (dual wield)", True),
    ("Claw", "", True),
    ("ClawClaw", " (dual wield)", True),
)

_SPECIALISATION_BOOKS = _variants(
    "Metadata/Items/QuestItems/Gallows/",
    ("Act1/CrowbellSkillBook", " (The Crowbell)", False),
    ("Act1/UnaSkillBook", " (The Lost Lute)", True),
    ("Act2/SerpentClanCasterBossDrop", " (Kabala, Constrictor Queen)", True),
    ("Act2/FinalLetterSkillBook", " (Tradition's Toll)", True),
    ("Act3/QuadrillaSkillBook", " (Mighty Silverfist)", True),
    ("Act4/BlindBeastSkillBook", None, False),
    ("Interlude/FrozenPrisonerSkillBook", None, False),
    ("Interlude/IceTusksSkillBook", " (Howling Winds)", False),
    ("Interlude/InterludePart2SkillBook", " (Clearing the Way)", False),
    ("Interlude/InterludeFinalSkillBook", " (Interlude)", False),
)

_ICONS = {
    # Keep Gem/Gems, the lowercase staff path and the client spelling AscendanyMetaDeadeyeMarks.
    **dict.fromkeys(
        named_items(
            "Gem/SkillGemAscendancy",
            """
            AncestralSpirits BleedingConcoction BloodBoil DemonForm ElementalExpression
            ElementalStorm EncasedInJade ExplosiveConcoction FireSpellOnHit
            FulminatingConcoction InfuseWeapon IntoTheBreach LifeRemnants ManifestWeapon
            Meditate PoisonousConcoction RitualSacrifice ShatteringConcoction SorceryWard
            SummonInfernalHound SupportingFire TemperWeapon TemporalRift TimeFreeze TimeSnap
            UnboundAvatar Unleash
            """,
        ),
        "Ascendancy",
    ),
    **dict.fromkeys(
        named_items(
            "Gem/SkillGem",
            """
            TriggeredAbyssalApparition AscendanyMetaDeadeyeMarks AscendancyInevitableAgony
            """,
        ),
        "Ascendancy",
    ),
    **dict.fromkeys(
        named_items(
            "Gem/SkillGem",
            """
            BoneBlast ChaoticInfusion Malice ManaDrain Parry ShieldBlock
            PlayerDefaultSpearThrow BlinkSandPlayer UniqueEarthboundTriggeredSpark
            UniqueBreachLightningBolt SolarOrb CrossbowRequiem Spellslinger GeminiSurge
            PhantasmalArrow FeastOfFlesh Fulmination PinnacleOfPower
            """,
        ),
        "Item",
    ),
    **{key: "Item" for key, _, _ in _DEFAULT_ATTACKS},
    **dict.fromkeys(
        named_items(
            "Gems/SkillGem",
            """
            CastOnBlock CastOnCharmUse Chaosbolt CorpseCloud Discipline Firebolt
            FreezingShards LightningSpellOnHit PowerSiphon PurityOfFire PurityOfIce
            PurityOfLightning SigilOfPower SkeletalWarriorWeaponSkill VolatileDead
            LightningBolt HisFoulEmergence VileDisruption ScatteringCalamity HisWinnowingFlame
            ValakosCharge CracklingPalm EnervatingNova FuturePast GalvanicField Impurity
            """,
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
    **{key: "Book of Specialisation" for key, _, _ in _SPECIALISATION_BOOKS},
    **{
        f"{_ATLAS_BOOK}{kind}{number}": title
        for kind, last, title in _ATLAS_BOOKS
        # The generic series has sparse icon overrides, not a continuous range.
        for number in ((1, 3, 6, 9, 12, 15) if kind == "Generic" else range(1, last + 1))
    },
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
        # Uncut Gems
        "Metadata/Items/Gems/SkillGemUncut1": "Uncut Skill Gem",
        "Metadata/Items/Gems/SupportGemUncut1": "Uncut Support Gem",
        "Metadata/Items/Gems/ReservationGemUncut4": "Uncut Spirit Gem",
        "Metadata/Items/Gems/SkillGemUncutQuest1": "Uncut Skill Gem",
    }
}

_ELEMENTS = {"a": " (Fire)", "b": " (Cold)", "c": " (Lightning)"}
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
        **{key: suffix for key, suffix, _ in _DEFAULT_ATTACKS if suffix is not None},
        # Support Gems
        **dict.fromkeys(
            named_items(
                "Gems/SupportGem",
                "ArcaneSurge Electrocute Fork Glaciation Bludgeon Maim Conduction",
            ),
            " (support gem)",
        ),
        **dict.fromkeys(
            named_items("Gem/SupportGem", "Hinder Impale Volatility Incision"), " (support gem)"
        ),
        "Metadata/Items/Gems/SupportGemUnleash": "",
        # Uncut Gems
        "Metadata/Items/Gems/SkillGemUncutQuest1": " (quest item)",
        # Body armours
        **{
            f"Metadata/Items/Armours/BodyArmours/FourBodyStrDex{number}{letter}{tier}": suffix
            for number, tier in ((4, "Endgame"), (12, ""))
            for letter, suffix in _ELEMENTS.items()
        },
        # Bucklers
        # Ornate
        "Metadata/Items/Armours/Shields/FourShieldDex3Endgame": "",
        "Metadata/Items/Armours/Shields/FourShieldDex11": " (unique only)",
        # Sceptres
        **{
            f"Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6{letter}": suffix
            for letter, suffix in _ELEMENTS.items()
        },
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptreUnique1": " (base type)",
        # Rings
        "Metadata/Items/Rings/FourRingBase": " (base type)",
        # Quest items
        **{key: suffix for key, suffix, _ in _SPECIALISATION_BOOKS if suffix is not None},
        "Metadata/Items/QuestItems/Gallows/Act1/ManorGargoyleDrop": "",
        "Metadata/Items/QuestItems/Gallows/Act1/ManorGargoyleDropCruel": " (Cruel)",
        # Map fragments
        "Metadata/Items/MapFragments/CurrencyAfflictionFragment": " (map fragment)",
    },
}

TITLES = ItemTitles(
    suffixes=_SUFFIXES,
    pages={"English": {f"{_ATLAS_BOOK}{kind}1": title for kind, _, title in _ATLAS_BOOKS}},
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
        # Client IDs use both Gem/ and Gems/. AscendancyUnleash shares the staff skill ID.
        *(key for key, _, excluded in _DEFAULT_ATTACKS if excluded),
        *named_items(
            "Gem/SkillGem",
            """
            AscendancyUnleash DetonateMinion ElementalSiphon Hydra IceFragments
            PlayerDefaultSpearOffHand PlaytestAttack PlaytestSlam PlaytestSpell
            PrimalAvatar UniqueDuskVigilTriggeredBlazingCluster Unusable
            """,
        ),
        *named_items(
            "Gems/SkillGem",
            """
            CastCurseOnBlock CastOnDeath CastOnMeleeKill CastOnMeleeStun
            CastWhenDamageTaken CastWhenStunned CastWhileChannelling CorpsewadeCorpseCloud
            DarkPact DarkTempest DemonMagus Exsanguinate GraveCommand RunicTempering
            Shroud SkeletalWarrior SoulCrystal Soulrend SpinningInferno SummonBeast
            SummonMercenaryCompanion SummonSpectre Wither
            """,
        ),
        *named_items(
            "Gems/UniqueSkillGem", "HeraldOfAsh HeraldOfIce HeraldOfThunder WitheringPresence"
        ),
        *named_items(
            "Gems/SupportGem",
            """
            AftershockThree ChanceToFreeze Discombobulate FontofRage FrozenVortex
            Fusillade Infusion Invocation OverabundanceThree PersistenceThree ShockSiphon
            SpreadingFrost
            """,
        ),
        *named_items(
            "Gem/SupportGem",
            """
            AdhereThree AncestralCallThree AtzirisCommunion BloodintheEyes FlamePillar
            GreatwoodTwo Grudge HideOfHelbrym Hoarfrost Nadir RicochetThree Soulbreaker
            Undermine UnsteadyTempo
            """,
        ),
        "Metadata/Items/Gems/SupportEnervation",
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
        *named_items("Armours/BodyArmours/FourBody", "StrDex12a StrDex12b StrDex12c StrDex13"),
        # Helmets
        *named_items("Armours/Helmets/", "HelmetWreath1 HelmetDemigods1"),
        *named_items("Armours/Helmets/FourHelmet", "DexInt7 StrInt7 StrDex8 StrInt8"),
        *numbered_items("Armours/Helmets/FourHelmetStr", range(9, 12)),
        *named_items("Armours/Helmets/FourHelmet", "Int9 Int10"),
        # Gloves
        "Metadata/Items/Armours/Gloves/GlovesDemigods1",
        *named_items("Armours/Gloves/FourGloves", "Demigod StrInt5 StrInt6 Dex7 Dex8 Str8 Int8"),
        # Boots
        "Metadata/Items/Armours/Boots/BootsDemigods1",
        *named_items(
            "Armours/Boots/FourBoots",
            """
            Demigod StrDex5 StrInt5 StrDex6 DexInt6 StrInt6 Dex7 Str7 Int7 Dex8 Str8 Int8
            """,
        ),
        # Shields
        "Metadata/Items/Armours/Shields/ShieldDemigods",
        "Metadata/Items/Armours/Shields/FourShieldDemigod",
        *numbered_items("Armours/Shields/FourShieldStrDex", range(9, 12)),
        *numbered_items("Armours/Shields/FourShieldStrInt", range(9, 12)),
        *named_items("Armours/Shields/FourShield", "Str11 Str12"),
        # Bucklers
        "Metadata/Items/Armours/Shields/FourShieldDex13",
        # Foci
        *numbered_items("Armours/Focii/FourFocus", range(11, 14)),
        # Bows
        *named_items("Weapons/TwoHandWeapons/Bows/Four", "Bow9Endgame Bow11 Bow12"),
        # Crossbows
        *numbered_items("Weapons/TwoHandWeapons/Crossbows/FourCrossbow", range(11, 14)),
        # Quarterstaves
        *named_items("Weapons/TwoHandWeapons/Staves/Four", "Quarterstaff11 Quarterstaff12"),
        # Staves
        *numbered_items("Weapons/TwoHandWeapons/Staves/FourStaff", (4, 7, 9, 13, 14)),
        # Wands
        *numbered_items("Weapons/OneHandWeapons/Wands/FourWand", range(9, 13)),
        # Sceptres
        *numbered_items("Weapons/OneHandWeapons/Sceptres/FourSceptre", (3, 5, 7, 8, 9, 11, 12, 13)),
        # Maces
        "Metadata/Items/Weapons/OneHandWeapons/OneHandMaces/FourOneHandMace11",
        *named_items("Weapons/TwoHandWeapons/TwoHandMaces/Four", "TwoHandMace11 TwoHandMace12"),
        # Fishing rods
        "Metadata/Items/Weapons/TwoHandWeapon/FishingRods/FishingRod1",
        # Currency items
        *named_items(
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
            """,
        ),
        "Metadata/Items/MapFragments/CurrencyHarvestBossKey",
        "Metadata/Items/Heist/HeistCoin",
        *named_items("Currency/CurrencyHeist", "ArmourEnchant WeaponEnchant"),
        *named_items("AtlasExiles/AddModToRare", "Crusader Hunter Redeemer Warlord"),
        "Metadata/Items/AtlasExiles/ApplyInfluence",
        *named_items(
            "Currency/Currency",
            """
            MapQuality ItemisedProphecy PerandusCoin ItemiseSextantModifier RespecShapersOrb
            ToucanFeather KiwiFeather VultureFeather PeacockFeather SkillGemToken IncursionCorrupt1
            """,
        ),
        # New 0.4.0
        "Metadata/Items/Currency/CurrencyIncursionExtractAllSocketablesBench",
        # SoulCores
        # Tempered runes
        *named_items("SoulCores/", "RunePhysicalLesser RunePhysical RunePhysicalGreater"),
        # Vault key items
        *named_items(
            "MapFragments/",
            """
            VaultKeySanctumBase ClassicVaultKey UberShaperVaultKey UberUberElderVaultKey
            UberVenariusVaultKey UberSirusVaultKey UberMavenVaultKey UberSearingExarchVaultKey
            UberEaterOfWorldsVaultKey VaalVaultKey VoidbornVaultKey TencentVoidbornVaultKey
            340VaultKey
            """,
        ),
        # Quest items
        # Books merged into 1
        *(key for key, _, excluded in _SPECIALISATION_BOOKS if excluded),
        *(
            f"{_ATLAS_BOOK}{kind}{number}"
            for kind, last, _ in _ATLAS_BOOKS
            for number in range(2, last + 1)
        ),
        *named_items(
            "QuestItems/Gallows/",
            """
            Act1/FinnsPotion Act2/BurningHeart Act2/DjinnFlaskEmpty Act2/DjinnFlaskFull
            Act2/MaggotHusk Act3/BogWitchSkillBook Act4/PrisonerRegeneratingLiver
            Act4/HalfDigestedSulphite Act4/ScourgeOfTheSkiesTalons
            Interlude/QimarWaterVial_02 Interlude/QimarWaterVial_03
            """,
        ),
        # Old from PoE1
        *named_items(
            "QuestItems/SkillBooks/",
            """
            DelevelBook AtlasSkillBookElder AtlasSkillBookMaven AtlasSkillBookTangle
            AtlasSkillBookCleansingFire AtlasSkillBookInfiniteHunger AtlasSkillBookBlackStar
            """,
        ),
        *numbered_items("QuestItems/SkillBooks/Descent2_", range(1, 5)),
        "Metadata/Items/QuestItems/Act11/MavenMapDeviceAlteration",
        "Metadata/Items/QuestItems/Act11/TangleMapDeviceAlteration",
        "Metadata/Items/QuestItems/Act11/CleansingFireMapDeviceAlteration",
        "Metadata/Items/QuestItems/Sentinel/Controller",
        # Instance items
        *named_items("QuestItems/Gallows/Act4/", "PrisonKey Shovel"),
        # Misc
        # New in PoE2
        "Metadata/Items/Ultimatum/UltimatumKeySpecial",
        *named_items("Sanctum/", "SanctumBronzeKeyDrop SanctumSilverKeyDrop SanctumGoldKeyDrop"),
        *named_items("QuestItems/Gallows/Act3/", "VaalKeyGemMedium2 VaalKeyGemMedium3"),
        *numbered_items("QuestItems/Gallows/Act3/VaalKeyGem", range(2, 6)),
        # Old from PoE1
        *HEIST_TEST_ITEMS,
        "Metadata/Items/Weapons/OneHandWeapons/OneHandSwords/StormBladeOneHand",
        "Metadata/Items/Weapons/TwoHandWeapons/TwoHandSwords/StormBladeTwoHand",
        "Metadata/Items/Weapons/OneHandWeapons/Daggers/EtherealBlade1",
        "Metadata/items/Weapons/OneHandWeapons/OneHandSwords/OneHandSwordDemigods1",
        "Metadata/Items/Classic/MysteryLeaguestone",
        *named_items("MapFragments/Currency", "FragmentPantheonFlask MavenKey MavenKeyFragment"),
        "Metadata/Items/MapFragments/RitualFragment",
        *LEGACY_MAP_FRAGMENTS,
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
    **dict.fromkeys(
        named_items("Weapons/OneHandWeapons/Sceptres/FourSceptre", "6a 6b 6c Unique1"), 24
    ),
}

REQUIRED_LEVEL_BY_ID = {
    # Amulets
    "Metadata/Items/Amulets/FourAmulet8": 24,
    # Staves
    "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourStaff3": 1,
}

WEAPON_CLASSES = (*COMMON_WEAPONS, "Talisman", "Spear", "Crossbow", "Flail")
# Spear adds a fixed throw. Caster items can roll inherent skills without weapon stats.
INHERENT_SKILL_LEVEL_CLASSES = (set(WEAPON_CLASSES) - {"Spear"}) | {"Sceptre", "Wand", "Staff"}
# The effect table has rows above 20, but 0.3.0 caps inherent skill rolls at 20.
INHERENT_SKILL_MAX_LEVEL = 20
INHERENT_SKILL_FIXED_LEVELS = {"ShieldBlockPlayer", "ParryPlayer", "SpearThrowPlayer"}
