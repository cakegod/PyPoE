"""PoE 2 client layouts since 1.0.0.1.

Only the differences from the 0.5.5.10 schema are declared here. The physical
columns follow poe-tool-dev/dat-schema v7 (createdAt 1797032252), checked
against build 1.0.0.2.8. Keep PyPoE names for unchanged fields and aliases.
"""

from .fields import ColumnLayout, Specification, TableSpec, table
from .poe2 import specification as base

specification = Specification(2, base)
specification.poe2_patch = (1, 0, 0, 1)


def _edit(
    name: str,
    *columns: ColumnLayout,
    at: str | None = None,
    remove: int = 0,
    omit: tuple[str, ...] = (),
    schema: Specification = specification,
) -> None:
    """Append by default. For changes within a row, anchor on an existing field name."""
    previous = schema[name]
    fields = list(previous.fields.values())
    start = list(previous.fields).index(at) if at is not None else len(fields)
    if start + remove > len(fields):
        raise ValueError(f"{name}: cannot remove {remove} columns at {at}")
    fields[start : start + remove] = table(*columns).fields.values()
    virtual = [v for k, v in previous.virtual_fields.items() if k not in omit]
    schema[name] = TableSpec(fields, virtual)


# Revised columns, in physical order.

_edit("AlternateSkillTargetingBehaviours.dat", at="MaxMineTargetingDistance", remove=3)
_edit("BetrayalUpgrades.dat", ("ref|list|ref|out", "Keys0"), at="Data0", remove=1)
_edit(
    "BrequelItemResourceValues.dat",
    ("ref|out", "Reward", {"key": "BrequelFruitRewardTypes.dat"}),
    at="GraftbloodStorage",
)
_edit("CharacterMeleeSkills.dat", at="Flag0", remove=1)
_edit(
    "Characters.dat",
    ("ref|out", "DeadRinger", "Reflection", {"key": "MonsterVarieties.dat"}),
    at="Attr",
)
_edit(
    "DivinationCardArt.dat",
    ("ref|out", "Key0", {"key": "MiscAnimated.dat"}),
    ("ref|string", "Unknown0", "Unknown1", "Unknown2", "Unknown3", "Unknown4"),
    at="Key0",
    remove=1,
)
_edit("DivinationCardArt.dat", at="VirtualFile", remove=1)
_edit(
    "EndgameMapAtlas.dat",
    ("int", "Unknown6"),
    ("ref|generic", "Unknown7", {"key": "EndgameMapAtlas.dat"}),
    ("ref|out", "BiomeGroundType", {"key": "EndgameMapBiomeGroundTypes.dat"}),
    ("ref|out", "MapDecoration1", "MapDecoration2", {"key": "EndgameMapDecorations.dat"}),
    ("ref|out", "Quest", {"key": "Quest.dat"}),
    ("int", "Unknown8", "Unknown9"),
    ("bool", "Flag3", "Flag4"),
    ("ref|out", "ClientString", {"key": "ClientStrings2.dat"}),
    ("int", "Unknown10"),
    at="Unknown6",
    remove=11,
)
_edit("GemEffects.dat", ("ref|list|int", "GrantedEffectDisplayOrder"), at="Data0", remove=1)
_edit(
    "GrantedEffectStatSets.dat",
    ("bool", "UseSetAttackMulti"),
    ("ref|string", "Unknown0", "Unknown1", "Unknown2"),
    at="Flag0",
    remove=1,
)
_edit("GrantedEffectStatSetsPerLevel.dat", at="Flag0", remove=2)
_edit("GrantedEffects.dat", ("bool", "Unknown7"), at="AddedActiveSkillTypes")
_edit(
    "GrantedEffectsPerLevel.dat",
    ("int", "ReservationMultiplier", "Unknown6"),
    at="EffectOnPlayer",
    remove=1,
)
_edit(
    "HideoutDoodads.dat",
    ("ref|list|ref|out", "Hideout", {"key": "Hideouts.dat"}),
    at="Hideout",
    remove=1,
)
_edit(
    "HudVisualsFromStat.dat",
    ("ref|out", "HudManaVisual", {"key": "HudManaVisuals.dat"}),
    at="HudESVisual",
)
_edit("Incubators.dat", ("int", "Unknown1"), at="Flag0", remove=1)
_edit(
    "IndicatorConditions.dat",
    ("ref|list|ref|out", "Keys0"),
    ("ref|out", "Key0", "Key1"),
    at="Data0",
    remove=3,
)
_edit("MapConnections.dat", at="RestrictedAreaText", remove=1)
_edit("MicrotransactionPortalVariations.dat", ("int", "Unknown5"), at="MiscObjectDummy", remove=1)
_edit("Mods.dat", ("int", "Domain", {"enum": "MOD_DOMAIN"}), at="Domain", remove=1)
_edit("MysteryBoxes.dat", ("ref|string", "Unknown0", "Unknown1"), at="Flag0")
_edit(
    "NPCTalk.dat",
    ("ref|list|ref|out", "WorldArea1", {"key": "WorldAreas.dat"}),
    at="WorldArea1",
    remove=1,
)
_edit(
    "NPCTalkDialogueTextAudio.dat",
    ("ref|list|int", "Data0"),
    ("ref|list|byte", "Data1"),
    at="Data0",
    remove=1,
)
_edit(
    "PassiveSkillFilterOptions.dat",
    ("ref|out", "FilterCatagory", {"key": "PassiveSkillFilterCatagories.dat"}),
    ("ref|string", "Name", "Unknown0"),
    at="Filters",
    remove=9,
)
_edit("PassiveSkills.dat", at="ReminderStrings", remove=1, omit=("ReminderTextKeys",))
_edit("SkillMorphDisplay.dat", at="ActiveSkill", remove=2)
_edit(
    "SkillWeaponEffectsArtVariations.dat", ("int", "Unknown0", "Unknown1"), at="Unknown0", remove=1
)
_edit(
    "TencentAutoLootPetCurrencies.dat",
    ("ref|string", "Id", {"unique": True}),
    ("ref|list|ref|out", "CurrencyItems", {"key": "CurrencyItems.dat"}),
    ("int", "Unknown0"),
    at="BaseItemTypesKey",
    remove=2,
)
_edit(
    "TencentAutoLootPetCurrenciesExcludable.dat",
    ("ref|string", "Id", {"unique": True}),
    (
        "ref|list|ref|out",
        "TencentAutoLootPetCurrencies",
        {"key": "TencentAutoLootPetCurrencies.dat"},
    ),
    ("bool", "Flag0"),
    ("ref|string", "Icon", {"file_path": True, "file_ext": ".dds"}),
    ("ref|string", "Name"),
    ("int", "Unknown0"),
    at="BaseItemTypesKey",
    remove=1,
)
_edit("WorldAreaLeagueChances.dat", ("int", "Unknown18"), at="ExpeditionChance")

# Additional trailing columns.
_edit("Achievements.dat", ("ref|string", "Unknown4", "Unknown5", "Unknown6"))
_edit("ActiveSkills.dat", ("int", "Unknown2"), ("bool", "Flag7", "Flag8"), ("int", "Unknown3"))
_edit(
    "Acts.dat",
    ("ref|string", "Unknown4", "Unknown5"),
    ("int", "Unknown6"),
    ("bool", "Flag1"),
    ("uint", "Unknown7"),
    ("bool", "Flag2"),
)
_edit("AddBuffToTargetVarieties.dat", ("bool", "Flag1"))
_edit("Animation.dat", ("ref|generic", "Unknown2", {"key": "Animation.dat"}))
_edit("ArchnemesisMods.dat", ("int", "Unknown0"))
_edit("AreaInfluenceDoodads.dat", ("bool", "Flag1"))
_edit("AtlasPassiveSkillSubTrees.dat", ("ref|string", "Unknown3"))
_edit("AudioCharacterClass.dat", ("bool", "Flag0"))
_edit("AwardDisplay.dat", ("float", "Unknown6"))
_edit("BaseItemTypes.dat", ("int", "Unknown1"), ("bool", "Flag2"))
_edit("BeyondFactions.dat", ("ref|out", "Key0", "Key1", "Key2"), ("bool", "Flag0"))
_edit("BuffDefinitions.dat", ("ref|out", "Key1"))
_edit("BuffTemplates.dat", ("ref|out", "Key1", {"key": "Stats.dat"}))
_edit("BuffVisuals.dat", ("bool", "Flag6"))
_edit(
    "CharacterAudioEvents.dat",
    ("ref|list|ref|out", "Keys0", {"key": "QuestFlags.dat"}),
    ("bool", "Flag3"),
    ("ref|generic", "Unknown7", {"key": "CharacterAudioEvents.dat"}),
    ("ref|list|ref|string", "Data0"),
)
_edit("CompletionNotifications.dat", ("int", "Unknown3"))
_edit("CoreLeagues.dat", ("ref|out", "Key7", {"key": "Stats.dat"}))
_edit("CurrencyItems.dat", ("ref|out", "Key0", {"key": "QuestFlags.dat"}))
_edit(
    "DamageCalculationTypes.dat",
    ("ref|out", "Key0", {"key": "Stats.dat"}),
    ("ref|list|ref|out", "Keys0", "Keys1", "Keys2", "Keys3", "Keys4", {"key": "Stats.dat"}),
)
_edit(
    "DestructiveDamageEffects.dat",
    ("ref|list|ref|out", "Keys0", {"key": "BuffDefinitions.dat"}),
    ("ref|out", "Key0", "Key1", {"key": "Stats.dat"}),
    ("ref|out", "Key2", {"key": "MiscEffectPacks.dat"}),
)
_edit("EndgameMapBiomes.dat", ("int", "Unknown8"))
_edit("EndgameMapContent.dat", ("int", "Unknown1"))
_edit(
    "EndgameMapContentAddition.dat",
    ("ref|list|int", "Data1", "Data2"),
    ("bool", "Flag6"),
    ("int", "Unknown2"),
    ("bool", "Flag7"),
)
# Three unknown bytes follow ContentFamily.
_edit("EndgameMapContentVisualIdentity.dat", ("ubyte", "Unknown0", "Unknown1", "Unknown2"))
_edit("EndgameMapPins.dat", ("ref|out", "Key1", "Key2", {"key": "SoundEffects.dat"}))
_edit("EndgameMaps.dat", ("int", "Unknown10", "Unknown11"))
_edit("EndgameQuickTravelHubs.dat", ("bool", "Flag0"))
_edit("EssenceMods.dat", ("bool", "Flag0"))
_edit("Expedition2OlrothsLegacyRuneClient.dat", ("ref|list|ref|out", "Keys0"))
_edit("Expedition2Runes.dat", ("ref|out", "Key1"), ("int", "Unknown0"))
_edit("FixedHideoutDoodadTypes.dat", ("bool", "Flag1"))
_edit("GameObjectTasksFromStats.dat", ("bool", "Flag5"))
_edit("GemEffects.dat", ("int", "Unknown2"))
_edit("GenericSkillIndicator.dat", ("ref|out", "Key0", {"key": "MiscEffectPacks.dat"}))
_edit("GeometryAttack.dat", ("int", "Unknown28"))
_edit(
    "GeometryProjectiles.dat",
    ("int", "Unknown10"),
    ("ref|string", "Unknown11", "Unknown12", "Unknown13"),
)
_edit("GraphicalItemReceptacle.dat", ("bool", "Flag3"))
_edit("GroundEffects.dat", ("bool", "Flag7", "Flag8"))
_edit("HideoutDoodads.dat", ("bool", "Flag7"))
_edit("HideoutSalvageBenchInterfaceVisuals.dat", ("bool", "Flag0", "Flag1"))
_edit("HudManaVisuals.dat", ("ref|string", "Unknown1", "Unknown2"))
_edit("HudVisualsFromStat.dat", ("bool", "Flag0"))
_edit("Incubators.dat", ("int", "Unknown2", "Unknown3"))
_edit("ItemToggleable.dat", ("bool", "Flag0"))
_edit("ItemVisualEffect.dat", ("ref|string", "Unknown8", "Unknown9"))
_edit(
    "ItemVisualIdentity.dat",
    ("bool", "Flag3"),
    ("ref|out", "Key0", {"key": "CharacterAudioEvents.dat"}),
    ("ref|string", "Unknown29", "Unknown30", "Unknown31", "Unknown32", "Unknown33", "Unknown34"),
)
_edit("ItemVisualsReplacedWithStat.dat", ("ref|out", "Key0", {"key": "ItemVisualIdentity.dat"}))
_edit(
    "KillstreakThresholds.dat",
    ("ref|list|ref|out", "Stats", {"key": "Stats.dat"}),
    ("ref|list|int", "StatValues"),
    ("ref|list|ref|out", "Keys0", {"key": "BuffTemplates.dat"}),
)
_edit("MapConnections.dat", ("ref|out", "Key2", "Key3", {"key": "QuestFlags.dat"}))
_edit("MapDevices.dat", ("ref|out", "Key0", {"key": "MicrotransactionPortalVariations.dat"}))
_edit("MapPins.dat", ("ref|string", "Unknown5"), ("ref|out", "Key0"))
_edit(
    "MicrotransactionCategory.dat",
    ("ref|string", "Unknown3"),
    ("ref|list|ref|out", "Keys0", "Keys1", {"key": "WieldableClasses.dat"}),
    ("ref|list|ref|out", "Keys2"),
)
_edit("MinionType.dat", ("ref|out", "Key1", "Key2", {"key": "Stats.dat"}))
_edit("MiscBeams.dat", ("uint", "Unknown2"))
_edit("MiscEffectPacks.dat", ("uint", "Unknown3"))
_edit("MonsterVarieties.dat", ("ref|list|ref|out", "Keys3"))
_edit(
    "NPCAudio.dat",
    ("ref|list|ref|out", "Keys0", "Keys1", "Keys2", "Keys3"),
    ("ref|list|int", "Data3"),
    ("ref|list|byte", "Data4", "Data5", "Data6"),
)
_edit(
    "NPCTalk.dat",
    ("ref|out", "Key0"),
    ("int", "Unknown7"),
    ("ref|out", "Key1"),
    ("int", "Unknown8", "Unknown9"),
    ("ref|list|ref|out", "Keys3"),
)
_edit(
    "NPCTalkDialogueTextAudio.dat",
    ("ref|list|ref|out", "Keys0"),
    ("ref|list|ref|out", "Keys1", {"key": "Ascendancy.dat"}),
)
_edit(
    "NPCs.dat", ("ref|list|ref|out", "Keys0", {"key": "QuestFlags.dat"}), ("ref|string", "Unknown2")
)
_edit("OngoingBuffVariations.dat", ("ref|list|ref|out", "Keys0", {"key": "Stats.dat"}))
_edit("PassiveJewelRadii.dat", ("ref|out", "Key0", {"key": "ClientStrings.dat"}))
_edit(
    "PassiveSkills.dat",
    ("bool", "Flag8", "Flag9", "Flag10"),
    ("ref|out", "Key0"),
    ("bool", "Flag11", "Flag12"),
    ("ref|string", "Unknown12"),
)
_edit(
    "PreloadFromStats.dat",
    ("ref|list|ref|out", "Keys0", {"key": "SkillWeaponEffects.dat"}),
    ("ref|list|ref|out", "Keys1"),
)
_edit("QuestItems.dat", ("int", "Unknown2"))
_edit("QuestRewardOffers.dat", ("int", "Unknown2"))
_edit("QuestRewards.dat", ("bool", "Flag3"), ("ref|out", "Key1"))
_edit("QuestStates.dat", ("bool", "Flag4"), ("ref|out", "Key0", {"key": "EndgameMapAtlas.dat"}))
_edit("Shrines.dat", ("ref|string", "Unknown3"))
_edit("SkillArtVariations.dat", ("ref|list|ref|out", "Keys0", "Keys1"))
_edit("SkillSurgeEffects.dat", ("bool", "Flag11"))
_edit("SkillWeaponEffects.dat", ("bool", "Flag1"))
_edit("StatDescriptionFunctions.dat", ("bool", "Flag0"))
_edit("Topologies.dat", ("bool", "Flag0"))
_edit("TormentSpirits.dat", ("int", "Unknown4"))
_edit("Tutorial.dat", ("bool", "Flag3"))
_edit("UniqueChests.dat", ("ref|list|ref|out", "Keys0"))
_edit(
    "VirtualStatContextFlags.dat",
    ("ref|list|ref|generic", "Data0", {"key": "VirtualStatContextFlags.dat"}),
)
_edit("VisualPinProperties.dat", ("bool", "Flag3", "Flag4", "Flag5", "Flag6"))
_edit("WieldableClasses.dat", ("int", "Unknown1"))
_edit("WorldDescriptionButton.dat", ("bool", "Flag1"))
_edit("WorldScreenMapPinDialogue.dat", ("bool", "Flag0"))

# New tables.
specification.update(
    {
        "Affinities.dat": table(
            ("ref|out", "AffinityTier", {"key": "AffinityTiers.dat"}),
            ("int", "Unknown0"),
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "Key0"),
            (
                "ref|out",
                "Stat1",
                "Stat2",
                "Stat3",
                "Stat4",
                "Stat5",
                "Stat6",
                "Stat7",
                {"key": "Stats.dat"},
            ),
            (
                "int",
                "Unknown1",
                "Unknown2",
                "Unknown3",
                "Unknown4",
                "Unknown5",
                "Unknown6",
                "Unknown7",
            ),
        ),
        "AffinityStats.dat": table(("ref|out", "Key0", "Key1")),
        "AffinityTiers.dat": table(
            ("ref|string", "Id", {"unique": True}), ("int", "Unknown0", "Unknown1")
        ),
        "AffinityTypes.dat": table(
            ("ref|out", "Key0"), ("ref|out", "Stat1", "Stat2", {"key": "Stats.dat"})
        ),
        "AssassinCoinQuests.dat": table(
            ("ref|out", "MonsterVariety", {"key": "MonsterVarieties.dat"}),
            ("ref|out", "Key0", "Key1", "Key2"),
            ("int", "Unknown0"),
            ("ref|out", "QuestFlag", {"key": "QuestFlags.dat"}),
            ("int", "Unknown1"),
        ),
        "BuffCustomConsumptions.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|list|int", "Data0"),
            ("ref|out", "Stat1", "Stat2", "Stat3", "Stat4", {"key": "Stats.dat"}),
        ),
        "CharacterSkillDisplayMods.dat": table(
            ("ref|out", "Mod", {"key": "Mods.dat"}),
            ("ref|out", "SkillGem", {"key": "SkillGems.dat"}),
            ("bool", "Flag0"),
        ),
        "CharmEmpowerments.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "Key0"),
            ("ref|out", "Word", {"key": "Words.dat"}),
            ("ref|out", "BuffTemplate", {"key": "BuffTemplates.dat"}),
        ),
        "ConquerorsAtlasRecruits.dat": table(
            ("ref|string", "Unknown0", "Name", "Description"),
            ("ref|out", "ConquerorsTroopType", {"key": "ConquerorsTroopTypes.dat"}),
            ("int", "Unknown1"),
            ("ref|list|int", "Data0"),
            ("int", "Unknown2"),
            ("bool", "Flag0"),
        ),
        "ConquerorsBalancePerLevel.dat": table(
            (
                "int",
                "Unknown0",
                "Unknown1",
                "Unknown2",
                "Unknown3",
                "Unknown4",
                "Unknown5",
                "Unknown6",
                "Unknown7",
            )
        ),
        "ConquerorsBalancePerMapTier.dat": table(
            ("int", "Unknown0", "Unknown1", "Unknown2", "Unknown3", "Unknown4", "Unknown5")
        ),
        "ConquerorsBastionDialogueOnOpen.dat": table(
            ("ref|out", "NPCTalk", {"key": "NPCTalk.dat"})
        ),
        "ConquerorsCastleEvents.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Unknown0", "Unknown1", "Unknown2"),
        ),
        "ConquerorsCastleRecruits.dat": table(
            ("ref|out", "ConquerorsFaction", {"key": "ConquerorsFactions.dat"}),
            ("int", "Unknown0"),
            ("ref|out", "ConquerorsTroopType", {"key": "ConquerorsTroopTypes.dat"}),
            ("ref|list|ref|out", "Stats1", "Stats2", {"key": "Stats.dat"}),
        ),
        "ConquerorsCastleUpgrades.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("int", "Unknown0"),
            ("ref|string", "Name"),
            ("int", "Unknown1", "Unknown2"),
            ("ref|out", "ConquerorsFaction", {"key": "ConquerorsFactions.dat"}),
            ("ref|out", "ConquerorsTroopType", {"key": "ConquerorsTroopTypes.dat"}),
            ("ref|string", "Unknown3", "Description"),
            ("int", "Unknown4", "Unknown5"),
            ("ref|list|ref|generic", "Data0", {"key": "ConquerorsCastleUpgrades.dat"}),
            ("ref|out", "ConquerorsTownResource", {"key": "ConquerorsTownResources.dat"}),
            ("ref|list|ref|out", "Stats", {"key": "Stats.dat"}),
            ("ref|list|int", "Data1"),
        ),
        "ConquerorsCommanders.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Unknown0", "Unknown1", "Unknown2"),
            ("int", "Unknown3"),
            ("ref|string", "Unknown4", "Unknown5", "Name", "Unknown6", "Unknown7"),
        ),
        "ConquerorsCurrencyTypes.dat": table(
            ("ref|out", "Key0"),
            ("ref|list|ref|out", "ItemClasses", {"key": "ItemClasses.dat"}),
            ("int", "Unknown0", "Unknown1"),
            ("short", "Unknown2"),
            ("ref|out", "Key1"),
            ("short", "Unknown3"),
            ("ref|string", "Name"),
            ("bool", "Flag0"),
            ("ref|string", "Unknown4"),
        ),
        "ConquerorsEndgameCastleBalance.dat": table(
            ("int", "Unknown0", "Unknown1", "Unknown2", "Unknown3", "Unknown4", "Unknown5")
        ),
        "ConquerorsEndgameContentDifficulty.dat": table(("ref|out", "Key0"), ("int", "Unknown0")),
        "ConquerorsEndgameModDifficulty.dat": table(("ref|out", "Key0"), ("int", "Unknown0")),
        "ConquerorsFactions.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("float", "Unknown0", "Unknown1", "Unknown2"),
            ("ref|string", "Unknown3", "Unknown4", "Unknown5"),
            ("ref|out", "Colour", {"key": "Colours.dat"}),
            ("int", "Unknown6"),
            ("ref|out", "SoundEffect1", "SoundEffect2", {"key": "SoundEffects.dat"}),
            ("ref|out", "Key0"),
            ("ref|string", "Description"),
            ("ref|list|ref|out", "Keys0"),
            ("ref|string", "Unknown7", "Unknown8"),
            ("ref|out", "Stat", {"key": "Stats.dat"}),
            ("ref|out", "Key1"),
            ("int", "Unknown9"),
        ),
        "ConquerorsHumanPacksPerArea.dat": table(("ref|out", "Key0", "Key1", "Key2")),
        "ConquerorsMissionEnemyTroops.dat": table(
            ("ref|out", "ConquerorsMission", {"key": "ConquerorsMissions.dat"}),
            ("bool", "Flag0", "Flag1"),
            ("ref|out", "ConquerorsTroopType", {"key": "ConquerorsTroopTypes.dat"}),
            ("int", "Unknown0"),
        ),
        "ConquerorsMissions.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "Key0"),
            ("ref|string", "Name", "Description"),
            ("bool", "Flag0"),
            ("int", "Unknown0", "Unknown1"),
            ("ref|out", "WorldArea", {"key": "WorldAreas.dat"}),
            ("int", "Unknown2", "Unknown3", "Unknown4", "Unknown5", "Unknown6", "Unknown7"),
            ("ref|out", "QuestFlag1", "QuestFlag2", {"key": "QuestFlags.dat"}),
            ("ref|out", "Key1"),
            ("ref|out", "Quest", {"key": "Quest.dat"}),
            ("ref|out", "ConquerorsTroopType", {"key": "ConquerorsTroopTypes.dat"}),
            (
                "ref|list|ref|out",
                "ConquerorsTroopTypes1",
                "ConquerorsTroopTypes2",
                {"key": "ConquerorsTroopTypes.dat"},
            ),
            ("ref|list|int", "Data0"),
            ("bool", "Flag1"),
            ("ref|out", "NPCTextAudio", {"key": "NPCTextAudio.dat"}),
            ("int", "Unknown8"),
        ),
        "ConquerorsNotifications.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Unknown0", "Unknown1", "Unknown2", "Unknown3"),
            ("ref|out", "SoundEffect", {"key": "SoundEffects.dat"}),
        ),
        "ConquerorsPvPMissions.dat": table(
            ("ref|out", "ConquerorsFaction", {"key": "ConquerorsFactions.dat"}),
            ("ref|out", "ConquerorsMission", {"key": "ConquerorsMissions.dat"}),
        ),
        "ConquerorsRangedEffects.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "Key0"),
            ("float", "Unknown0", "Unknown1"),
            ("int", "Unknown2"),
            ("float", "Unknown3"),
        ),
        "ConquerorsRecruits.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Name", "Unknown0"),
            ("ref|out", "Key0"),
            ("ref|list|ref|out", "ConquerorsTroopTypes", {"key": "ConquerorsTroopTypes.dat"}),
            ("ref|list|int", "Data0"),
            ("int", "Unknown1"),
            ("bool", "Flag0"),
            ("ref|list|ref|out", "Keys0"),
        ),
        "ConquerorsTerrainFeatures.dat": table(
            ("ref|out", "ExtraTerrainFeature", {"key": "ExtraTerrainFeatures.dat"}),
            ("ref|list|ref|out", "ContentCultures", {"key": "ContentCultures.dat"}),
        ),
        "ConquerorsTownResources.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Unknown0"),
            ("bool", "Flag0"),
            ("ref|string", "Name"),
            ("bool", "Flag1"),
            ("ref|out", "ConquerorsFaction", {"key": "ConquerorsFactions.dat"}),
            ("ref|string", "Unknown1"),
        ),
        "ConquerorsTownUpgradesLayout.dat": table(
            ("ref|out", "ConquerorsCastleUpgrade", {"key": "ConquerorsCastleUpgrades.dat"}),
            ("ref|string", "Unknown0"),
            ("int", "Unknown1", "Unknown2"),
            ("bool", "Flag0"),
            ("ref|string", "Unknown3", "Unknown4"),
            ("int", "Unknown5"),
            ("bool", "Flag1"),
        ),
        "ConquerorsTroopAdvantages.dat": table(("ref|out", "Key0", "Key1"), ("bool", "Flag0")),
        "ConquerorsTroopProperties.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Name", "Description", "Unknown0"),
            ("int", "Unknown1", "Unknown2"),
            ("ref|out", "ConquerorsTroopTag1", {"key": "ConquerorsTroopTags.dat"}),
            ("int", "Unknown3", "Unknown4", "Unknown5", "Unknown6", "Unknown7"),
            ("ref|out", "ConquerorsTroopTag2", {"key": "ConquerorsTroopTags.dat"}),
            (
                "ref|out",
                "ConquerorsTroopResistance1",
                "ConquerorsTroopResistance2",
                {"key": "ConquerorsTroopResistances.dat"},
            ),
        ),
        "ConquerorsTroopResistances.dat": table(
            ("ref|string", "Id", {"unique": True}), ("ref|string", "Unknown0", "Unknown1")
        ),
        "ConquerorsTroopTags.dat": table(
            ("ref|string", "Id", {"unique": True}), ("ref|string", "Name", "Unknown0")
        ),
        "ConquerorsTroopTypes.dat": table(
            ("ref|string", "Unknown0"),
            ("ref|out", "Key0"),
            ("int", "Unknown1"),
            ("bool", "Flag0"),
            ("ref|string", "Name"),
            ("ref|generic", "Unknown2", {"key": "ConquerorsTroopTypes.dat"}),
            ("ref|list|ref|out", "Keys0"),
            ("ref|out", "ConquerorsUnitType1", {"key": "ConquerorsUnitTypes.dat"}),
            ("int", "Unknown3"),
            ("ref|list|ref|out", "ConquerorsUnitTypes", {"key": "ConquerorsUnitTypes.dat"}),
            ("ref|list|byte", "Data0"),
            (
                "ref|out",
                "ConquerorsUnitType2",
                "ConquerorsUnitType3",
                {"key": "ConquerorsUnitTypes.dat"},
            ),
            ("int", "Unknown4", "Unknown5"),
            ("float", "Unknown6"),
            ("ref|string", "Unknown7", "Unknown8", "Unknown9", "Description"),
            ("ref|out", "NPCTextAudio1", "NPCTextAudio2", {"key": "NPCTextAudio.dat"}),
            ("ref|list|ref|out", "ConquerorsTroopTags", {"key": "ConquerorsTroopTags.dat"}),
            ("ref|out", "Key1"),
            ("int", "Unknown10"),
            (
                "ref|list|ref|out",
                "ConquerorsTroopResistances",
                {"key": "ConquerorsTroopResistances.dat"},
            ),
            ("int", "Unknown11"),
            ("ref|list|ref|out", "Stats1", "Stats2", {"key": "Stats.dat"}),
            ("bool", "Flag1"),
        ),
        "ConquerorsTroopVeterancy.dat": table(
            ("ref|string", "Id", {"unique": True}), ("ref|string", "Unknown0")
        ),
        "ConquerorsUnitLocation.dat": table(
            ("ref|string", "Id", {"unique": True}), ("bool", "Flag0", "Flag1")
        ),
        "ConquerorsUnitTypes.dat": table(
            ("ref|string", "Unknown0"),
            ("ref|out", "MonsterVariety", {"key": "MonsterVarieties.dat"}),
            ("int", "Unknown1", "Unknown2", "Unknown3"),
            ("bool", "Flag0"),
            ("ref|out", "Key0"),
            ("bool", "Flag1"),
            ("ref|string", "Unknown4", {"file_path": True, "file_ext": ".ao"}),
            ("int", "Unknown5"),
            ("bool", "Flag2"),
        ),
        "ConquerorsVampireShrineEquivalencies.dat": table(("ref|out", "Key0", "Key1")),
        "CreditsContent.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("int", "Unknown0"),
            ("ref|string", "Unknown1", "Unknown2"),
            ("ref|out", "Key0"),
            ("float", "Unknown3"),
        ),
        "CreditsEntryFormats.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Unknown0", "Unknown1"),
            ("int", "Unknown2"),
        ),
        "CreditsMusic.dat": table(("ref|out", "Key0")),
        "CreditsProperties.dat": table(
            ("ref|string", "Id", {"unique": True}), ("short", "Unknown0")
        ),
        "DeferredItemStats.dat": table(
            ("ref|out", "Stat", {"key": "Stats.dat"}),
            ("ref|string", "Unknown0"),
            ("ref|out", "ClientString", {"key": "ClientStrings.dat"}),
            ("ref|out", "ClientStrings2", {"key": "ClientStrings2.dat"}),
        ),
        "DuplicantSkillTypeRules.dat": table(
            ("ref|string", "Id", {"unique": True}),
            (
                "ref|list|ref|out",
                "ActiveSkillType1",
                "ActiveSkillType2",
                {"key": "ActiveSkillType.dat"},
            ),
            ("ref|list|ref|out", "ActiveSkills", {"key": "ActiveSkills.dat"}),
        ),
        "DuplicantStats.dat": table(
            ("ref|out", "Key0"),
            ("bool", "Flag0"),
            ("ref|out", "Key1"),
            ("ref|list|ref|out", "Keys0", "Keys1"),
        ),
        "DuplicantType.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("bool", "Flag0", "Flag1", "Flag2", "Flag3"),
            ("ref|out", "Stat1", {"key": "Stats.dat"}),
            ("bool", "Flag4"),
            ("short", "Unknown0"),
            ("ref|out", "Key0"),
            ("ref|out", "Stat2", {"key": "Stats.dat"}),
            ("ref|list|ref|out", "Stats", {"key": "Stats.dat"}),
            ("ref|list|byte", "Data0"),
            ("ref|out", "Stat3", {"key": "Stats.dat"}),
        ),
        "DuplicantVarieties.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "DuplicantType", {"key": "DuplicantType.dat"}),
            ("ref|out", "MiscEffectPack1", "MiscEffectPack2", {"key": "MiscEffectPacks.dat"}),
            ("int", "Unknown0", "Unknown1", "Unknown2"),
            ("ref|out", "MiscAnimated", {"key": "MiscAnimated.dat"}),
        ),
        "DuplicantVarietiesArtVariations.dat": table(
            ("ref|out", "DuplicantType", {"key": "DuplicantType.dat"}),
            ("int", "Unknown0"),
            ("ref|list|ref|out", "DuplicantVarieties", {"key": "DuplicantVarieties.dat"}),
            ("int", "Unknown1"),
            ("ref|out", "Stat", {"key": "Stats.dat"}),
        ),
        "EndgameQuickActionButtons.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "QuickUseIcon"),
            ("ref|out", "Description", {"key": "ClientStrings2.dat"}),
            ("ref|string", "ButtonArt"),
            ("ref|out", "SoundEffectImpact", "SoundEffectStart", {"key": "SoundEffects.dat"}),
            ("bool", "Flag0"),
            ("float", "Unknown0"),
            ("int", "Unknown1"),
        ),
        "EndgameQuickActionButtonsRequiredQuestFlags.dat": table(
            ("ref|out", "Button", {"key": "EndgameQuickActionButtons.dat"}),
            ("int", "Unknown0"),
            ("ref|out", "QuestFlag", {"key": "QuestFlags.dat"}),
            ("int", "Unknown1"),
            ("ref|out", "QuestItem", {"key": "BaseItemTypes.dat"}),
            ("ref|out", "ErrorDescription", {"key": "ClientStrings2.dat"}),
            ("bool", "Flag0"),
            ("ref|out", "KeywordPopup", {"key": "KeywordPopups.dat"}),
        ),
        "EndgameQuickActionCurrencyItems.dat": table(
            ("ref|out", "Region", {"key": "EndgameQuickActionButtons.dat"}),
            ("int", "Unknown0"),
            ("ref|out", "BaseItemTypes", {"key": "BaseItemTypes.dat"}),
            ("ref|out", "KeywordPopup", {"key": "KeywordPopups.dat"}),
            ("ref|out", "ErrorDescription", {"key": "ClientStrings2.dat"}),
            ("bool", "Flag0"),
            ("int", "Unknown1", "Unknown2"),
            ("ref|out", "Key0", {"key": "ClientStrings2.dat"}),
        ),
        "ExtraTerrainFeatureAreaOverrides.dat": table(
            ("ref|out", "WorldArea", {"key": "WorldAreas.dat"}),
            (
                "ref|out",
                "ExtraTerrainFeature1",
                "ExtraTerrainFeature2",
                {"key": "ExtraTerrainFeatures.dat"},
            ),
        ),
        "FilterSearchCategory.dat": table(
            ("ref|string", "Id", {"unique": True}), ("ref|string", "Name")
        ),
        "FilterSearchMenuType.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("int", "Unknown0"),
            ("ref|string", "Unknown1"),
            ("bool", "Flag0"),
        ),
        "FilterSearchOptions.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|list|int", "Data0"),
            ("ref|string", "Unknown0"),
            ("ref|out", "FilterGroup", {"key": "FilterSearchCategory.dat"}),
            ("bool", "Flag0", "Flag1", "Flag2", "Flag3"),
            ("ref|out", "KeywordPopup", {"key": "KeywordPopups.dat"}),
            ("ref|string", "Name"),
        ),
        "GenericItemContainer.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "QuestFlag1", {"key": "QuestFlags.dat"}),
            ("ref|string", "Unknown0"),
            ("bool", "Flag0"),
            ("ref|out", "QuestFlag2", {"key": "QuestFlags.dat"}),
            ("ref|string", "Name"),
            ("int", "Unknown1"),
            ("ref|out", "GenericItemContainerLayout", {"key": "GenericItemContainerLayout.dat"}),
        ),
        "GenericItemContainerLayout.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("int", "Unknown0", "Unknown1"),
            ("bool", "Flag0", "Flag1"),
        ),
        "GenericItemContainerSlot.dat": table(
            ("ref|out", "GenericItemContainerLayout", {"key": "GenericItemContainerLayout.dat"}),
            ("int", "Unknown0", "Unknown1", "Unknown2"),
            ("bool", "Flag0"),
            ("int", "Unknown3", "Unknown4", "Unknown5", "Unknown6"),
            ("ref|out", "GenericItemContainerSlotId", {"key": "GenericItemContainerSlotId.dat"}),
        ),
        "GenericItemContainerSlotId.dat": table(("ref|string", "Id", {"unique": True})),
        "GrantedEffectStatSetsBooleanTemplates.dat": table(
            ("ref|string", "Id", {"unique": True}), ("ref|list|ref|out", "Keys0")
        ),
        "Incursion2LimbVisuals.dat": table(
            ("ref|out", "Key0"),
            (
                "ref|out",
                "ItemVisualIdentity1",
                "ItemVisualIdentity2",
                {"key": "ItemVisualIdentity.dat"},
            ),
        ),
        # Keep the five-word layout. The second word is a zero-based Mods row.
        "IndexableMonsterMods.dat": table(
            ("int", "Index", "ModsRow", "Unknown0", "Unknown1", "Unknown2")
        ),
        "InsultingCryAudioEvents.dat": table(
            ("ref|out", "Key0"),
            ("ref|list|ref|out", "CharacterAudioEvents", {"key": "CharacterAudioEvents.dat"}),
        ),
        "InsultingCryAudioEventsOverride.dat": table(
            ("ref|out", "MonsterVariety", {"key": "MonsterVarieties.dat"}),
            ("ref|list|ref|out", "CharacterAudioEvents", {"key": "CharacterAudioEvents.dat"}),
            ("ref|list|ref|out", "NPCTextAudio", {"key": "NPCTextAudio.dat"}),
        ),
        "ItemBoxPaperDollInventoryLayout.dat": table(
            ("ref|out", "Inventory", {"key": "Inventories.dat"}),
            (
                "int",
                "Unknown0",
                "Unknown1",
                "Unknown2",
                "Unknown3",
                "Unknown4",
                "Unknown5",
                "Unknown6",
            ),
            ("bool", "Flag0"),
        ),
        "MapPinLogicTypes.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("bool", "Flag0", "Flag1"),
            (
                "ref|out",
                "SoundEffect1",
                "SoundEffect2",
                "SoundEffect3",
                {"key": "SoundEffects.dat"},
            ),
        ),
        "MeleeTrailsAdditive.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "Stat", {"key": "Stats.dat"}),
            ("ref|out", "MiscAnimated", {"key": "MiscAnimated.dat"}),
            ("int", "Unknown0"),
        ),
        "MercenaryCompanionVarieties.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "MonsterVariety", {"key": "MonsterVarieties.dat"}),
            ("int", "Unknown0"),
        ),
        "MicrotransactionMerchantStashVariations.dat": table(
            ("ref|out", "Key0"),
            ("bool", "Flag0"),
            ("int", "Unknown0", "Unknown1"),
            ("bool", "Flag1"),
        ),
        "MiscTimelines.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Unknown0", {"file_path": True, "file_ext": ".atl"}),
        ),
        "MiscTimelinesArtVariations.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("int", "Unknown0"),
            ("ref|list|ref|out", "Keys0"),
        ),
        "NPCPromptObjects.dat": table(
            ("ref|string", "Id", {"unique": True}),
            (
                "ref|out",
                "MiscAnimated1",
                "MiscAnimated2",
                "MiscAnimated3",
                {"key": "MiscAnimated.dat"},
            ),
            ("int", "Unknown0"),
            ("ref|out", "MinimapIcon", {"key": "MinimapIcons.dat"}),
        ),
        "PassiveSkillQuestStaticRewards.dat": table(
            ("ref|out", "PassiveSkill1", {"key": "PassiveSkills.dat"}),
            ("ref|out", "QuestFlag1", {"key": "QuestFlags.dat"}),
            ("ref|string", "Unknown0"),
            ("ref|out", "QuestFlag2", {"key": "QuestFlags.dat"}),
            ("ref|string", "Unknown1"),
            ("bool", "Flag0"),
            ("ref|string", "Unknown2"),
        ),
        "PlacementLocationDialogue.dat": table(
            ("ref|out", "ConquerorsTroopType", {"key": "ConquerorsTroopTypes.dat"}),
            ("int", "Unknown0"),
            ("ref|out", "Key0"),
            ("ref|list|ref|out", "NPCTextAudio", {"key": "NPCTextAudio.dat"}),
            ("ref|out", "SoundEffect", {"key": "SoundEffects.dat"}),
            ("int", "Unknown1"),
        ),
        "PoiseTypes.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|out", "BuffCustomConsumption", {"key": "BuffCustomConsumptions.dat"}),
        ),
        "SearchWordVariants.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|string", "Unknown0"),
            ("ref|list|ref|string", "Data0"),
        ),
        "SkillGemCombinationSupports.dat": table(
            ("ref|out", "SkillGem1", "SkillGem2", {"key": "SkillGems.dat"}),
            ("ref|list|ref|out", "SkillGems", {"key": "SkillGems.dat"}),
        ),
        "SkillMiscAnimatedAudioParameters.dat": table(
            ("ref|out", "ActiveSkill", {"key": "ActiveSkills.dat"}),
            ("int", "Unknown0"),
            ("ref|list|ref|string", "Data0"),
            ("ref|list|int", "Data1"),
        ),
        "SkillMorphRebind.dat": table(
            ("ref|out", "ActiveSkill1", "ActiveSkill2", {"key": "ActiveSkills.dat"}),
            ("ref|list|ref|out", "BuffDefinitions", {"key": "BuffDefinitions.dat"}),
        ),
        "SpecialRarePacksPerArea.dat": table(("ref|out", "Key0", "Key1")),
        "UniqueSoulEntrapment.dat": table(
            ("int", "Unknown0"),
            ("ref|list|ref|out", "MonsterVarieties", {"key": "MonsterVarieties.dat"}),
            ("ref|list|ref|out", "Keys0"),
            ("int", "Unknown1"),
            ("ref|string", "Id", {"unique": True}),
            ("ref|list|ref|out", "Keys1"),
        ),
        "VeiledModArt.dat": table(
            ("ref|string", "Id", {"unique": True}),
            ("ref|list|ref|string", "Data0", "Data1", "Data2"),
            ("ref|string", "Unknown0", "Unknown1", "Unknown2"),
            ("ref|list|ref|string", "Data3"),
            ("ref|string", "Unknown3"),
        ),
        "VisualQuestFlags.dat": table(("ref|out", "QuestFlag", {"key": "QuestFlags.dat"})),
        "WorldMapOnTravelDialogue.dat": table(
            ("ref|out", "Key0"),
            ("ref|out", "NPCType", {"key": "NPCType.dat"}),
            ("ref|out", "NPCTextAudio", {"key": "NPCTextAudio.dat"}),
        ),
    }
)

# Builds 1.0.0.2.6 and 1.0.0.2.8 have one extra foreign key on each reward row.
rewards_update = Specification(2, specification)
rewards_update.poe2_patch = (1, 0, 0, 2, 6)

_edit(
    "QuestRewards.dat", ("ref|out", "QuestFlag", {"key": "QuestFlags.dat"}), schema=rewards_update
)
_edit(
    "PassiveSkillQuestStaticRewards.dat",
    ("ref|out", "PassiveSkill2", {"key": "PassiveSkills.dat"}),
    schema=rewards_update,
)
