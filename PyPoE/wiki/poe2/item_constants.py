"""PoE 2 item selection and naming exceptions, relative to Metadata/Items/."""

from PyPoE.wiki.item_fields import COMMON_WEAPONS
from PyPoE.wiki.item_rules import LEGACY_ITEMS, ItemRule, family, item_rules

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


def _atlas_books():
    # The first book targets the series page. Only certain generic books share its icon.
    for kind, last, title in _ATLAS_BOOKS:
        for i in range(1, last + 1):
            shared = kind != "Generic" or i in (1, 3, 6, 9, 12, 15)
            yield (
                f"QuestItems/SkillBooks/AtlasSkillBook{kind}{i}",
                ItemRule(
                    page=title if i == 1 else None, icon=title if shared else None, exclude=i != 1
                ),
            )


def _default_attacks():
    for weapon in ("Axe", "Sword", "Mace"):
        hidden = weapon != "Mace"
        yield "1H" + weapon, ItemRule("one hand", icon="Item", exclude=hidden)
        yield "2H" + weapon, ItemRule("two hand", icon="Item", exclude=hidden)
        yield weapon + weapon, ItemRule("dual wield", icon="Item", exclude=hidden)
    for weapon in ("Dagger", "Claw"):
        yield weapon, ItemRule("", icon="Item", exclude=True)
        yield weapon + weapon, ItemRule("dual wield", icon="Item", exclude=True)
    yield "Spear", ItemRule("", icon="Item")
    yield "Flail", ItemRule(icon="Item", exclude=True)
    for weapon in ("Quarterstaff", "Unarmed", "Bow", "Crossbow"):
        yield weapon, ItemRule(icon="Item")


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

# Preserve Gem/ vs Gems/, the lowercase staff path and the client spelling Ascendany.
_ASCENDANCY_SKILLS = (
    *family(
        "Gem/SkillGemAscendancy",
        """
        AncestralSpirits BleedingConcoction BloodBoil DemonForm ElementalExpression
        ElementalStorm EncasedInJade ExplosiveConcoction FireSpellOnHit FulminatingConcoction
        InevitableAgony InfuseWeapon IntoTheBreach LifeRemnants ManifestWeapon Meditate
        PoisonousConcoction RitualSacrifice ShatteringConcoction SorceryWard SummonInfernalHound
        SupportingFire TemperWeapon TemporalRift TimeFreeze TimeSnap UnboundAvatar
    """,
    ),
    "Gem/SkillGemTriggeredAbyssalApparition",
    "Gem/SkillGemAscendanyMetaDeadeyeMarks",
)
_ITEM_SKILLS = (
    *family(
        "Gem/SkillGem",
        """
        BoneBlast ChaoticInfusion Malice ManaDrain Parry ShieldBlock PlayerDefaultSpearThrow
        SolarOrb CrossbowRequiem Spellslinger GeminiSurge PhantasmalArrow FeastOfFlesh
        Fulmination PinnacleOfPower
    """,
    ),
    *family(
        "Gems/SkillGem",
        """
        CastOnBlock CastOnCharmUse Chaosbolt CorpseCloud Discipline Firebolt FreezingShards
        LightningSpellOnHit PowerSiphon PurityOfFire PurityOfIce PurityOfLightning SigilOfPower
        SkeletalWarriorWeaponSkill VolatileDead HisFoulEmergence VileDisruption ScatteringCalamity
        HisWinnowingFlame ValakosCharge CracklingPalm EnervatingNova FuturePast GalvanicField Impurity
    """,
    ),
    "Metadata/items/Gems/SkillGemStaffConsecrate",
)
_SUPPORTS = (
    *family("Gems/SupportGem", "ArcaneSurge Electrocute Fork Glaciation Bludgeon Maim Conduction"),
    *family("Gem/SupportGem", "Hinder Impale Volatility Incision"),
)
_ELEMENTS = {"a": "Fire", "b": "Cold", "c": "Lightning"}

_TITLES = {
    **dict(_atlas_books()),
    **{f"QuestItems/Gallows/{path}": rule for path, rule in _QUESTS.items()},
    **{f"Gem/SkillGemPlayerDefault{key}": rule for key, rule in _default_attacks()},
    **dict.fromkeys(_ASCENDANCY_SKILLS, ItemRule(icon="Ascendancy")),
    **dict.fromkeys(_ITEM_SKILLS, ItemRule(icon="Item")),
    **dict.fromkeys(_SUPPORTS, ItemRule("support gem")),
    "Gem/SkillGemAscendancyUnleash": ItemRule(
        "Chronomancer skill", icon="Ascendancy", exclude=True
    ),
    "Metadata/items/Gems/SkillGemStaffUnleash": ItemRule("skill", icon="Item"),
    "Gems/SkillGemFlammability": ItemRule("skill gem"),
    "Gem/SkillGemUniqueBreachLightningBolt": ItemRule("Choir of the Storm", icon="Item"),
    "Gems/SkillGemLightningBolt": ItemRule("", icon="Item"),
    "Gem/SkillGemBlinkSandPlayer": ItemRule("Sands of Silk", icon="Item"),
    "Gem/SkillGemBlink": ItemRule(""),
    "Gem/SkillGemUniqueEarthboundTriggeredSpark": ItemRule("Earthbound", icon="Item"),
    "Gems/SkillGemSpark": ItemRule(""),
    "Gems/SkillGemBriarpatch": ItemRule("skill gem"),
    "Gems/SupportGemUnleash": ItemRule(""),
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
}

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
    # Gem exports opt in to these classes.
    "Active Skill Gem",
    "Meta Skill Gem",
    "Support Skill Gem",
    # Atziri's temple components
    "IncursionArm",
    "IncursionLeg",
}

_PATTERNS = {
    "Active Skill Gem": ("SkillGemUnknown",),
    "Support Skill Gem": ("SupportGemUnknown",),
    "UncutSkillGemStackable": (r"SkillGemUncut(?!1$)\d+",),
    "UncutSupportGemStackable": (r"SupportGemUncut(?!1$)\d+",),
    "UncutReservationGemStackable": (r"ReservationGemUncut(?!4$)\d+",),
    "StackableCurrency": """
        CurrencyEldritch ScoutingReports CurrencySealMap CurrencyItemisedSextant
        CurrencyHellscape HarvestSeed CurrencyLegion CurrencyIncursionVial
        CurrencyDelveCrafting CurrencyBreach[^S] CurrencyHarbinger SentinelCurrency
        BestiaryNet RandomFossilOutcome CurrencyAddAtlasMod
    """.split(),
    "IncubatorStackable": ("CurrencyIncubation",),
    "MapFragment": """
        Scarabs CurrencyOfferingToTheGoddess CurrencyLegion Maven/MavenMap
        CurrencyVaalFragment CurrencyElderFragment CurrencyShaperFragment
        CurrencyProphecyFragment CurrencyUberElderFragment CurrencySirusFragment
    """.split(),
    "MiscMapItem": ("Maven/MavenMap",),
    "Breachstone": ("CurrencyBreachFragment.+",),
    "QuestItem": """
        SkillBooks/Book-a Heist/QuestItems Heist/QuestContracts ShaperMemoryFragments
        MapUpgrades Maven/MavenMap MapFragments/Primordial/Quest
    """.split(),
}


_EXCLUDED = (
    # Unreleased and internal skills
    *family(
        "Gem/SkillGem",
        """
            DetonateMinion ElementalSiphon Hydra IceFragments
            PlayerDefaultSpearOffHand PlaytestAttack PlaytestSlam PlaytestSpell
            PrimalAvatar UniqueDuskVigilTriggeredBlazingCluster Unusable
        """,
    ),
    *family(
        "Gems/SkillGem",
        """
            CastCurseOnBlock CastOnDeath CastOnMeleeKill CastOnMeleeStun
            CastWhenDamageTaken CastWhenStunned CastWhileChannelling CorpsewadeCorpseCloud
            DarkPact DarkTempest DemonMagus Exsanguinate GraveCommand RunicTempering
            Shroud SkeletalWarrior SoulCrystal Soulrend SpinningInferno SummonBeast
            SummonMercenaryCompanion SummonSpectre Wither
        """,
    ),
    *family("Gems/UniqueSkillGem", "HeraldOfAsh HeraldOfIce HeraldOfThunder WitheringPresence"),
    *family(
        "Gems/SupportGem",
        """
            AftershockThree ChanceToFreeze Discombobulate FontofRage FrozenVortex
            Fusillade Infusion Invocation OverabundanceThree PersistenceThree ShockSiphon
            SpreadingFrost
        """,
    ),
    *family(
        "Gem/SupportGem",
        """
            AdhereThree AncestralCallThree AtzirisCommunion BloodintheEyes FlamePillar
            GreatwoodTwo Grudge HideOfHelbrym Hoarfrost Nadir RicochetThree Soulbreaker
            Undermine UnsteadyTempo
        """,
    ),
    "Gems/SupportEnervation",
    # Amulets
    "Amulets/FourAmuletDelirium1",
    # Rings
    "Rings/RingDemigods1",
    # Belts
    "Belts/BeltDemigods1",
    # Charms
    "Flasks/FourCharm13",
    # Body armours
    "Armours/BodyArmours/BodyDemigods1",
    "Armours/BodyArmours/FourBodyDemigod",
    *family("Armours/BodyArmours/FourBodyDexInt", range(8, 14)),
    "Armours/BodyArmours/FourBodyStrDex10",
    *family("Armours/BodyArmours/FourBodyStrInt", (10, 11, 13)),
    *family("Armours/BodyArmours/FourBodyStr", (11, 13, 15)),
    "Armours/BodyArmours/FourBodyInt11",
    *family("Armours/BodyArmours/FourBodyDex", range(12, 15)),
    "Armours/BodyArmours/FourBodyStrDex13",
    # Helmets
    *family("Armours/Helmets/", "HelmetWreath1 HelmetDemigods1"),
    *family("Armours/Helmets/FourHelmet", "DexInt7 StrInt7 StrDex8 StrInt8"),
    *family("Armours/Helmets/FourHelmetStr", range(9, 12)),
    *family("Armours/Helmets/FourHelmet", "Int9 Int10"),
    # Gloves
    "Armours/Gloves/GlovesDemigods1",
    *family("Armours/Gloves/FourGloves", "Demigod StrInt5 StrInt6 Dex7 Dex8 Str8 Int8"),
    # Boots
    "Armours/Boots/BootsDemigods1",
    *family(
        "Armours/Boots/FourBoots",
        """
            Demigod StrDex5 StrInt5 StrDex6 DexInt6 StrInt6 Dex7 Str7 Int7 Dex8 Str8 Int8
        """,
    ),
    # Shields
    "Armours/Shields/ShieldDemigods",
    "Armours/Shields/FourShieldDemigod",
    *family("Armours/Shields/FourShieldStrDex", range(9, 12)),
    *family("Armours/Shields/FourShieldStrInt", range(9, 12)),
    *family("Armours/Shields/FourShield", "Str11 Str12"),
    # Bucklers
    "Armours/Shields/FourShieldDex13",
    # Foci
    *family("Armours/Focii/FourFocus", range(11, 14)),
    # Bows
    *family("Weapons/TwoHandWeapons/Bows/Four", "Bow9Endgame Bow11 Bow12"),
    # Crossbows
    *family("Weapons/TwoHandWeapons/Crossbows/FourCrossbow", range(11, 14)),
    # Quarterstaves
    *family("Weapons/TwoHandWeapons/Staves/Four", "Quarterstaff11 Quarterstaff12"),
    # Staves
    *family("Weapons/TwoHandWeapons/Staves/FourStaff", (4, 7, 9, 13, 14)),
    # Wands
    *family("Weapons/OneHandWeapons/Wands/FourWand", range(9, 13)),
    # Sceptres
    *family("Weapons/OneHandWeapons/Sceptres/FourSceptre", (3, 5, 7, 8, 9, 11, 12, 13)),
    # Maces
    "Weapons/OneHandWeapons/OneHandMaces/FourOneHandMace11",
    *family("Weapons/TwoHandWeapons/TwoHandMaces/Four", "TwoHandMace11 TwoHandMace12"),
    # Fishing rods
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
        """,
    ),
    "MapFragments/CurrencyHarvestBossKey",
    "Heist/HeistCoin",
    *family("Currency/CurrencyHeist", "ArmourEnchant WeaponEnchant"),
    *family("AtlasExiles/AddModToRare", "Crusader Hunter Redeemer Warlord"),
    "AtlasExiles/ApplyInfluence",
    *family(
        "Currency/Currency",
        """
            MapQuality ItemisedProphecy PerandusCoin ItemiseSextantModifier RespecShapersOrb
            ToucanFeather KiwiFeather VultureFeather PeacockFeather SkillGemToken IncursionCorrupt1
        """,
    ),
    # New 0.4.0
    "Currency/CurrencyIncursionExtractAllSocketablesBench",
    # SoulCores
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
            Interlude/QimarWaterVial_02 Interlude/QimarWaterVial_03
        """,
    ),
    # Old from PoE1
    *family(
        "QuestItems/SkillBooks/",
        """
            DelevelBook AtlasSkillBookElder AtlasSkillBookMaven AtlasSkillBookTangle
            AtlasSkillBookCleansingFire AtlasSkillBookInfiniteHunger AtlasSkillBookBlackStar
        """,
    ),
    *family("QuestItems/SkillBooks/Descent2_", range(1, 5)),
    "QuestItems/Act11/MavenMapDeviceAlteration",
    "QuestItems/Act11/TangleMapDeviceAlteration",
    "QuestItems/Act11/CleansingFireMapDeviceAlteration",
    "QuestItems/Sentinel/Controller",
    # Instance items
    *family("QuestItems/Gallows/Act4/", "PrisonKey Shovel"),
    # Misc
    # New in PoE2
    "Ultimatum/UltimatumKeySpecial",
    *family("Sanctum/", "SanctumBronzeKeyDrop SanctumSilverKeyDrop SanctumGoldKeyDrop"),
    *family("QuestItems/Gallows/Act3/", "VaalKeyGemMedium2 VaalKeyGemMedium3"),
    *family("QuestItems/Gallows/Act3/VaalKeyGem", range(2, 6)),
    # Old from PoE1
    "Weapons/OneHandWeapons/OneHandSwords/StormBladeOneHand",
    "Weapons/TwoHandWeapons/TwoHandSwords/StormBladeTwoHand",
    "Weapons/OneHandWeapons/Daggers/EtherealBlade1",
    "Metadata/items/Weapons/OneHandWeapons/OneHandSwords/OneHandSwordDemigods1",
    "Classic/MysteryLeaguestone",
    *family("MapFragments/Currency", "FragmentPantheonFlask MavenKey MavenKeyFragment"),
    "MapFragments/RitualFragment",
    *LEGACY_ITEMS,
)

RULES, EXCLUSIONS = item_rules(_TITLES, excluded=_EXCLUDED, classes=_CLASSES, patterns=_PATTERNS)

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
        family("Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre", "6a 6b 6c Unique1"), 24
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
