"""PoE 2 client layouts since 1.0.0.1.

Only the differences from the 0.5.5.10 schema are declared here. The physical
columns follow poe-tool-dev/dat-schema v7 (createdAt 1797032252), checked
against build 1.0.0.2.8. Keep PyPoE names for unchanged fields and aliases.
"""

from .fields import Field, Specification, TableSpec
from .poe2 import specification as base

specification = Specification(2, base)
specification.poe2_patch = (1, 0, 0, 1)


def _fields(name: str) -> list[Field]:
    return list(base[name].fields.values())


def _replace(name: str, *fields: Field, omit: tuple[str, ...] = ()) -> None:
    virtual = [v for k, v in base[name].virtual_fields.items() if k not in omit]
    specification[name] = TableSpec(fields, virtual)


def _extend(name: str, *tail: Field) -> None:
    _replace(name, *_fields(name), *tail)


def _new(name: str, *fields: Field) -> None:
    specification[name] = TableSpec(fields)


# Revised columns, in physical order.
columns = _fields("AlternateSkillTargetingBehaviours.dat")
_replace("AlternateSkillTargetingBehaviours.dat", *columns[:3], columns[6])

columns = _fields("BetrayalUpgrades.dat")
_replace(
    "BetrayalUpgrades.dat", *columns[:6], Field("ref|list|ref|out", name="Keys0"), *columns[7:]
)

columns = _fields("BrequelItemResourceValues.dat")
_replace(
    "BrequelItemResourceValues.dat",
    columns[0],
    Field("ref|out", name="Reward", key="BrequelFruitRewardTypes.dat"),
    columns[1],
)

columns = _fields("CharacterMeleeSkills.dat")
_replace("CharacterMeleeSkills.dat", *columns[:3])

columns = _fields("Characters.dat")
_replace(
    "Characters.dat",
    *columns[:50],
    Field("ref|out", name="DeadRinger", key="MonsterVarieties.dat"),
    Field("ref|out", name="Reflection", key="MonsterVarieties.dat"),
    *columns[50:],
)

columns = _fields("DivinationCardArt.dat")
_replace(
    "DivinationCardArt.dat",
    columns[0],
    columns[2],
    Field("ref|out", name="Key0", key="MiscAnimated.dat"),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("ref|string", name="Unknown2"),
    Field("ref|string", name="Unknown3"),
    Field("ref|string", name="Unknown4"),
)

columns = _fields("EndgameMapAtlas.dat")
_replace(
    "EndgameMapAtlas.dat",
    *columns[:19],
    Field("int", name="Unknown6"),
    Field("ref|generic", name="Unknown7", key="EndgameMapAtlas.dat"),
    *columns[20:24],
    columns[25],
    Field("int", name="Unknown9"),
    *columns[26:29],
    Field("int", name="Unknown10"),
)

columns = _fields("GemEffects.dat")
_replace(
    "GemEffects.dat",
    *columns[:12],
    Field("ref|list|int", name="GrantedEffectDisplayOrder"),
    *columns[13:],
    Field("int", name="Unknown2"),
)

columns = _fields("GrantedEffectStatSets.dat")
_replace(
    "GrantedEffectStatSets.dat",
    *columns[:9],
    Field("bool", name="UseSetAttackMulti"),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("ref|string", name="Unknown2"),
)

columns = _fields("GrantedEffectStatSetsPerLevel.dat")
_replace("GrantedEffectStatSetsPerLevel.dat", *columns[:7], *columns[9:])

columns = _fields("GrantedEffects.dat")
_replace("GrantedEffects.dat", *columns[:4], Field("bool", name="Unknown7"), *columns[4:])

columns = _fields("GrantedEffectsPerLevel.dat")
_replace(
    "GrantedEffectsPerLevel.dat",
    *columns[:22],
    Field("int", name="ReservationMultiplier"),
    Field("int", name="Unknown6"),
)

columns = _fields("HideoutDoodads.dat")
_replace(
    "HideoutDoodads.dat",
    *columns[:9],
    Field("ref|list|ref|out", name="Hideout", key="Hideouts.dat"),
    *columns[10:],
    Field("bool", name="Flag7"),
)

columns = _fields("HudVisualsFromStat.dat")
_replace(
    "HudVisualsFromStat.dat",
    *columns[:2],
    Field("ref|out", name="HudManaVisual", key="HudManaVisuals.dat"),
    columns[2],
    Field("bool", name="Flag0"),
)

columns = _fields("Incubators.dat")
_replace(
    "Incubators.dat",
    *columns[:5],
    Field("int", name="Unknown1"),
    *columns[6:],
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
)

columns = _fields("IndicatorConditions.dat")
_replace(
    "IndicatorConditions.dat",
    *columns[:9],
    Field("ref|list|ref|out", name="Keys0"),
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Key1"),
    columns[12],
)

columns = _fields("MapConnections.dat")
_replace(
    "MapConnections.dat",
    *columns[:3],
    *columns[4:],
    Field("ref|out", name="Key2", key="QuestFlags.dat"),
    Field("ref|out", name="Key3", key="QuestFlags.dat"),
)

columns = _fields("MicrotransactionPortalVariations.dat")
_replace("MicrotransactionPortalVariations.dat", *columns[:13], Field("int", name="Unknown5"))

columns = _fields("Mods.dat")
_replace("Mods.dat", *columns[:8], Field("int", name="Domain", enum="MOD_DOMAIN"), *columns[9:])

columns = _fields("MysteryBoxes.dat")
_replace(
    "MysteryBoxes.dat",
    *columns[:4],
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    *columns[4:],
)

columns = _fields("NPCTalk.dat")
_replace(
    "NPCTalk.dat",
    *columns[:26],
    Field("ref|list|ref|out", name="WorldArea1", key="WorldAreas.dat"),
    *columns[27:],
    Field("ref|out", name="Key0"),
    Field("int", name="Unknown7"),
    Field("ref|out", name="Key1"),
    Field("int", name="Unknown8"),
    Field("int", name="Unknown9"),
    Field("ref|list|ref|out", name="Keys3"),
)

columns = _fields("NPCTalkDialogueTextAudio.dat")
_replace(
    "NPCTalkDialogueTextAudio.dat",
    *columns[:9],
    Field("ref|list|int", name="Data0"),
    Field("ref|list|byte", name="Data1"),
    *columns[10:],
    Field("ref|list|ref|out", name="Keys0"),
    Field("ref|list|ref|out", name="Keys1", key="Ascendancy.dat"),
)

columns = _fields("PassiveSkillFilterOptions.dat")
_replace(
    "PassiveSkillFilterOptions.dat",
    columns[0],
    Field("ref|out", name="FilterCatagory", key="PassiveSkillFilterCatagories.dat"),
    columns[4],
    Field("ref|string", name="Unknown0"),
)

columns = _fields("PassiveSkills.dat")
_replace(
    "PassiveSkills.dat",
    *columns[:18],
    *columns[19:],
    Field("bool", name="Flag8"),
    Field("bool", name="Flag9"),
    Field("bool", name="Flag10"),
    Field("ref|out", name="Key0"),
    Field("bool", name="Flag11"),
    Field("bool", name="Flag12"),
    Field("ref|string", name="Unknown12"),
    omit=("ReminderTextKeys",),
)

columns = _fields("SkillMorphDisplay.dat")
_replace("SkillMorphDisplay.dat", *columns[:9])

columns = _fields("SkillWeaponEffectsArtVariations.dat")
_replace(
    "SkillWeaponEffectsArtVariations.dat",
    *columns[:2],
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
)

columns = _fields("TencentAutoLootPetCurrencies.dat")
_replace(
    "TencentAutoLootPetCurrencies.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|list|ref|out", name="CurrencyItems", key="CurrencyItems.dat"),
    Field("int", name="Unknown0"),
    columns[2],
)

_replace(
    "TencentAutoLootPetCurrenciesExcludable.dat",
    Field("ref|string", name="Id", unique=True),
    Field(
        "ref|list|ref|out",
        name="TencentAutoLootPetCurrencies",
        key="TencentAutoLootPetCurrencies.dat",
    ),
    Field("bool", name="Flag0"),
    Field("ref|string", name="Icon", file_path=True, file_ext=".dds"),
    Field("ref|string", name="Name"),
    Field("int", name="Unknown0"),
)

columns = _fields("WorldAreaLeagueChances.dat")
_replace("WorldAreaLeagueChances.dat", *columns[:23], Field("int", name="Unknown18"), *columns[23:])


# Tables with additional trailing columns.
_extend(
    "Achievements.dat",
    Field("ref|string", name="Unknown4"),
    Field("ref|string", name="Unknown5"),
    Field("ref|string", name="Unknown6"),
)
_extend(
    "ActiveSkills.dat",
    Field("int", name="Unknown2"),
    Field("bool", name="Flag7"),
    Field("bool", name="Flag8"),
    Field("int", name="Unknown3"),
)
_extend(
    "Acts.dat",
    Field("ref|string", name="Unknown4"),
    Field("ref|string", name="Unknown5"),
    Field("int", name="Unknown6"),
    Field("bool", name="Flag1"),
    Field("uint", name="Unknown7"),
    Field("bool", name="Flag2"),
)
_extend("AddBuffToTargetVarieties.dat", Field("bool", name="Flag1"))
_extend("Animation.dat", Field("ref|generic", name="Unknown2", key="Animation.dat"))
_extend("ArchnemesisMods.dat", Field("int", name="Unknown0"))
_extend("AreaInfluenceDoodads.dat", Field("bool", name="Flag1"))
_extend("AtlasPassiveSkillSubTrees.dat", Field("ref|string", name="Unknown3"))
_extend("AudioCharacterClass.dat", Field("bool", name="Flag0"))
_extend("AwardDisplay.dat", Field("float", name="Unknown6"))
_extend("BaseItemTypes.dat", Field("int", name="Unknown1"), Field("bool", name="Flag2"))
_extend(
    "BeyondFactions.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Key1"),
    Field("ref|out", name="Key2"),
    Field("bool", name="Flag0"),
)
_extend("BuffDefinitions.dat", Field("ref|out", name="Key1"))
_extend("BuffTemplates.dat", Field("ref|out", name="Key1", key="Stats.dat"))
_extend("BuffVisuals.dat", Field("bool", name="Flag6"))
_extend(
    "CharacterAudioEvents.dat",
    Field("ref|list|ref|out", name="Keys0", key="QuestFlags.dat"),
    Field("bool", name="Flag3"),
    Field("ref|generic", name="Unknown7", key="CharacterAudioEvents.dat"),
    Field("ref|list|ref|string", name="Data0"),
)
_extend("CompletionNotifications.dat", Field("int", name="Unknown3"))
_extend("CoreLeagues.dat", Field("ref|out", name="Key7", key="Stats.dat"))
_extend("CurrencyItems.dat", Field("ref|out", name="Key0", key="QuestFlags.dat"))
_extend(
    "DamageCalculationTypes.dat",
    Field("ref|out", name="Key0", key="Stats.dat"),
    Field("ref|list|ref|out", name="Keys0", key="Stats.dat"),
    Field("ref|list|ref|out", name="Keys1", key="Stats.dat"),
    Field("ref|list|ref|out", name="Keys2", key="Stats.dat"),
    Field("ref|list|ref|out", name="Keys3", key="Stats.dat"),
    Field("ref|list|ref|out", name="Keys4", key="Stats.dat"),
)
_extend(
    "DestructiveDamageEffects.dat",
    Field("ref|list|ref|out", name="Keys0", key="BuffDefinitions.dat"),
    Field("ref|out", name="Key0", key="Stats.dat"),
    Field("ref|out", name="Key1", key="Stats.dat"),
    Field("ref|out", name="Key2", key="MiscEffectPacks.dat"),
)
_extend("EndgameMapBiomes.dat", Field("int", name="Unknown8"))
_extend("EndgameMapContent.dat", Field("int", name="Unknown1"))
_extend(
    "EndgameMapContentAddition.dat",
    Field("ref|list|int", name="Data1"),
    Field("ref|list|int", name="Data2"),
    Field("bool", name="Flag6"),
    Field("int", name="Unknown2"),
    Field("bool", name="Flag7"),
)
# Each row has three additional bytes after ContentFamily. Their meaning is unknown.
_extend(
    "EndgameMapContentVisualIdentity.dat",
    Field("ubyte", name="Unknown0"),
    Field("ubyte", name="Unknown1"),
    Field("ubyte", name="Unknown2"),
)
_extend(
    "EndgameMapPins.dat",
    Field("ref|out", name="Key1", key="SoundEffects.dat"),
    Field("ref|out", name="Key2", key="SoundEffects.dat"),
)
_extend("EndgameMaps.dat", Field("int", name="Unknown10"), Field("int", name="Unknown11"))
_extend("EndgameQuickTravelHubs.dat", Field("bool", name="Flag0"))
_extend("EssenceMods.dat", Field("bool", name="Flag0"))
_extend("Expedition2OlrothsLegacyRuneClient.dat", Field("ref|list|ref|out", name="Keys0"))
_extend("Expedition2Runes.dat", Field("ref|out", name="Key1"), Field("int", name="Unknown0"))
_extend("FixedHideoutDoodadTypes.dat", Field("bool", name="Flag1"))
_extend("GameObjectTasksFromStats.dat", Field("bool", name="Flag5"))
_extend("GenericSkillIndicator.dat", Field("ref|out", name="Key0", key="MiscEffectPacks.dat"))
_extend("GeometryAttack.dat", Field("int", name="Unknown28"))
_extend(
    "GeometryProjectiles.dat",
    Field("int", name="Unknown10"),
    Field("ref|string", name="Unknown11"),
    Field("ref|string", name="Unknown12"),
    Field("ref|string", name="Unknown13"),
)
_extend("GraphicalItemReceptacle.dat", Field("bool", name="Flag3"))
_extend("GroundEffects.dat", Field("bool", name="Flag7"), Field("bool", name="Flag8"))
_extend(
    "HideoutSalvageBenchInterfaceVisuals.dat",
    Field("bool", name="Flag0"),
    Field("bool", name="Flag1"),
)
_extend(
    "HudManaVisuals.dat", Field("ref|string", name="Unknown1"), Field("ref|string", name="Unknown2")
)
_extend("ItemToggleable.dat", Field("bool", name="Flag0"))
_extend(
    "ItemVisualEffect.dat",
    Field("ref|string", name="Unknown8"),
    Field("ref|string", name="Unknown9"),
)
_extend(
    "ItemVisualIdentity.dat",
    Field("bool", name="Flag3"),
    Field("ref|out", name="Key0", key="CharacterAudioEvents.dat"),
    Field("ref|string", name="Unknown29"),
    Field("ref|string", name="Unknown30"),
    Field("ref|string", name="Unknown31"),
    Field("ref|string", name="Unknown32"),
    Field("ref|string", name="Unknown33"),
    Field("ref|string", name="Unknown34"),
)
_extend(
    "ItemVisualsReplacedWithStat.dat", Field("ref|out", name="Key0", key="ItemVisualIdentity.dat")
)
_extend(
    "KillstreakThresholds.dat",
    Field("ref|list|ref|out", name="Stats", key="Stats.dat"),
    Field("ref|list|int", name="StatValues"),
    Field("ref|list|ref|out", name="Keys0", key="BuffTemplates.dat"),
)
_extend("MapDevices.dat", Field("ref|out", name="Key0", key="MicrotransactionPortalVariations.dat"))
_extend("MapPins.dat", Field("ref|string", name="Unknown5"), Field("ref|out", name="Key0"))
_extend(
    "MicrotransactionCategory.dat",
    Field("ref|string", name="Unknown3"),
    Field("ref|list|ref|out", name="Keys0", key="WieldableClasses.dat"),
    Field("ref|list|ref|out", name="Keys1", key="WieldableClasses.dat"),
    Field("ref|list|ref|out", name="Keys2"),
)
_extend(
    "MinionType.dat",
    Field("ref|out", name="Key1", key="Stats.dat"),
    Field("ref|out", name="Key2", key="Stats.dat"),
)
_extend("MiscBeams.dat", Field("uint", name="Unknown2"))
_extend("MiscEffectPacks.dat", Field("uint", name="Unknown3"))
_extend("MonsterVarieties.dat", Field("ref|list|ref|out", name="Keys3"))
_extend(
    "NPCAudio.dat",
    Field("ref|list|ref|out", name="Keys0"),
    Field("ref|list|ref|out", name="Keys1"),
    Field("ref|list|ref|out", name="Keys2"),
    Field("ref|list|ref|out", name="Keys3"),
    Field("ref|list|int", name="Data3"),
    Field("ref|list|byte", name="Data4"),
    Field("ref|list|byte", name="Data5"),
    Field("ref|list|byte", name="Data6"),
)
_extend(
    "NPCs.dat",
    Field("ref|list|ref|out", name="Keys0", key="QuestFlags.dat"),
    Field("ref|string", name="Unknown2"),
)
_extend("OngoingBuffVariations.dat", Field("ref|list|ref|out", name="Keys0", key="Stats.dat"))
_extend("PassiveJewelRadii.dat", Field("ref|out", name="Key0", key="ClientStrings.dat"))
_extend(
    "PreloadFromStats.dat",
    Field("ref|list|ref|out", name="Keys0", key="SkillWeaponEffects.dat"),
    Field("ref|list|ref|out", name="Keys1"),
)
_extend("QuestItems.dat", Field("int", name="Unknown2"))
_extend("QuestRewardOffers.dat", Field("int", name="Unknown2"))
_extend("QuestRewards.dat", Field("bool", name="Flag3"), Field("ref|out", name="Key1"))
_extend(
    "QuestStates.dat",
    Field("bool", name="Flag4"),
    Field("ref|out", name="Key0", key="EndgameMapAtlas.dat"),
)
_extend("Shrines.dat", Field("ref|string", name="Unknown3"))
_extend(
    "SkillArtVariations.dat",
    Field("ref|list|ref|out", name="Keys0"),
    Field("ref|list|ref|out", name="Keys1"),
)
_extend("SkillSurgeEffects.dat", Field("bool", name="Flag11"))
_extend("SkillWeaponEffects.dat", Field("bool", name="Flag1"))
_extend("StatDescriptionFunctions.dat", Field("bool", name="Flag0"))
_extend("Topologies.dat", Field("bool", name="Flag0"))
_extend("TormentSpirits.dat", Field("int", name="Unknown4"))
_extend("Tutorial.dat", Field("bool", name="Flag3"))
_extend("UniqueChests.dat", Field("ref|list|ref|out", name="Keys0"))
_extend(
    "VirtualStatContextFlags.dat",
    Field("ref|list|ref|generic", name="Data0", key="VirtualStatContextFlags.dat"),
)
_extend(
    "VisualPinProperties.dat",
    Field("bool", name="Flag3"),
    Field("bool", name="Flag4"),
    Field("bool", name="Flag5"),
    Field("bool", name="Flag6"),
)
_extend("WieldableClasses.dat", Field("int", name="Unknown1"))
_extend("WorldDescriptionButton.dat", Field("bool", name="Flag1"))
_extend("WorldScreenMapPinDialogue.dat", Field("bool", name="Flag0"))

# New tables.
_new(
    "Affinities.dat",
    Field("ref|out", name="AffinityTier", key="AffinityTiers.dat"),
    Field("int", name="Unknown0"),
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Stat1", key="Stats.dat"),
    Field("ref|out", name="Stat2", key="Stats.dat"),
    Field("ref|out", name="Stat3", key="Stats.dat"),
    Field("ref|out", name="Stat4", key="Stats.dat"),
    Field("ref|out", name="Stat5", key="Stats.dat"),
    Field("ref|out", name="Stat6", key="Stats.dat"),
    Field("ref|out", name="Stat7", key="Stats.dat"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("int", name="Unknown6"),
    Field("int", name="Unknown7"),
)
_new("AffinityStats.dat", Field("ref|out", name="Key0"), Field("ref|out", name="Key1"))
_new(
    "AffinityTiers.dat",
    Field("ref|string", name="Id", unique=True),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
)
_new(
    "AffinityTypes.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Stat1", key="Stats.dat"),
    Field("ref|out", name="Stat2", key="Stats.dat"),
)
_new(
    "AssassinCoinQuests.dat",
    Field("ref|out", name="MonsterVariety", key="MonsterVarieties.dat"),
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Key1"),
    Field("ref|out", name="Key2"),
    Field("int", name="Unknown0"),
    Field("ref|out", name="QuestFlag", key="QuestFlags.dat"),
    Field("int", name="Unknown1"),
)
_new(
    "BuffCustomConsumptions.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|list|int", name="Data0"),
    Field("ref|out", name="Stat1", key="Stats.dat"),
    Field("ref|out", name="Stat2", key="Stats.dat"),
    Field("ref|out", name="Stat3", key="Stats.dat"),
    Field("ref|out", name="Stat4", key="Stats.dat"),
)
_new(
    "CharacterSkillDisplayMods.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="SkillGem", key="SkillGems.dat"),
    Field("bool", name="Flag0"),
)
_new(
    "CharmEmpowerments.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Word", key="Words.dat"),
    Field("ref|out", name="BuffTemplate", key="BuffTemplates.dat"),
)
_new(
    "ConquerorsAtlasRecruits.dat",
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Name"),
    Field("ref|string", name="Description"),
    Field("ref|out", name="ConquerorsTroopType", key="ConquerorsTroopTypes.dat"),
    Field("int", name="Unknown1"),
    Field("ref|list|int", name="Data0"),
    Field("int", name="Unknown2"),
    Field("bool", name="Flag0"),
)
_new(
    "ConquerorsBalancePerLevel.dat",
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("int", name="Unknown6"),
    Field("int", name="Unknown7"),
)
_new(
    "ConquerorsBalancePerMapTier.dat",
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
)
_new("ConquerorsBastionDialogueOnOpen.dat", Field("ref|out", name="NPCTalk", key="NPCTalk.dat"))
_new(
    "ConquerorsCastleEvents.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("ref|string", name="Unknown2"),
)
_new(
    "ConquerorsCastleRecruits.dat",
    Field("ref|out", name="ConquerorsFaction", key="ConquerorsFactions.dat"),
    Field("int", name="Unknown0"),
    Field("ref|out", name="ConquerorsTroopType", key="ConquerorsTroopTypes.dat"),
    Field("ref|list|ref|out", name="Stats1", key="Stats.dat"),
    Field("ref|list|ref|out", name="Stats2", key="Stats.dat"),
)
_new(
    "ConquerorsCastleUpgrades.dat",
    Field("ref|string", name="Id", unique=True),
    Field("int", name="Unknown0"),
    Field("ref|string", name="Name"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("ref|out", name="ConquerorsFaction", key="ConquerorsFactions.dat"),
    Field("ref|out", name="ConquerorsTroopType", key="ConquerorsTroopTypes.dat"),
    Field("ref|string", name="Unknown3"),
    Field("ref|string", name="Description"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("ref|list|ref|generic", name="Data0", key="ConquerorsCastleUpgrades.dat"),
    Field("ref|out", name="ConquerorsTownResource", key="ConquerorsTownResources.dat"),
    Field("ref|list|ref|out", name="Stats", key="Stats.dat"),
    Field("ref|list|int", name="Data1"),
)
_new(
    "ConquerorsCommanders.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("ref|string", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("ref|string", name="Unknown4"),
    Field("ref|string", name="Unknown5"),
    Field("ref|string", name="Name"),
    Field("ref|string", name="Unknown6"),
    Field("ref|string", name="Unknown7"),
)
_new(
    "ConquerorsCurrencyTypes.dat",
    Field("ref|out", name="Key0"),
    Field("ref|list|ref|out", name="ItemClasses", key="ItemClasses.dat"),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("short", name="Unknown2"),
    Field("ref|out", name="Key1"),
    Field("short", name="Unknown3"),
    Field("ref|string", name="Name"),
    Field("bool", name="Flag0"),
    Field("ref|string", name="Unknown4"),
)
_new(
    "ConquerorsEndgameCastleBalance.dat",
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
)
_new(
    "ConquerorsEndgameContentDifficulty.dat",
    Field("ref|out", name="Key0"),
    Field("int", name="Unknown0"),
)
_new(
    "ConquerorsEndgameModDifficulty.dat",
    Field("ref|out", name="Key0"),
    Field("int", name="Unknown0"),
)
_new(
    "ConquerorsFactions.dat",
    Field("ref|string", name="Id", unique=True),
    Field("float", name="Unknown0"),
    Field("float", name="Unknown1"),
    Field("float", name="Unknown2"),
    Field("ref|string", name="Unknown3"),
    Field("ref|string", name="Unknown4"),
    Field("ref|string", name="Unknown5"),
    Field("ref|out", name="Colour", key="Colours.dat"),
    Field("int", name="Unknown6"),
    Field("ref|out", name="SoundEffect1", key="SoundEffects.dat"),
    Field("ref|out", name="SoundEffect2", key="SoundEffects.dat"),
    Field("ref|out", name="Key0"),
    Field("ref|string", name="Description"),
    Field("ref|list|ref|out", name="Keys0"),
    Field("ref|string", name="Unknown7"),
    Field("ref|string", name="Unknown8"),
    Field("ref|out", name="Stat", key="Stats.dat"),
    Field("ref|out", name="Key1"),
    Field("int", name="Unknown9"),
)
_new(
    "ConquerorsHumanPacksPerArea.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Key1"),
    Field("ref|out", name="Key2"),
)
_new(
    "ConquerorsMissionEnemyTroops.dat",
    Field("ref|out", name="ConquerorsMission", key="ConquerorsMissions.dat"),
    Field("bool", name="Flag0"),
    Field("bool", name="Flag1"),
    Field("ref|out", name="ConquerorsTroopType", key="ConquerorsTroopTypes.dat"),
    Field("int", name="Unknown0"),
)
_new(
    "ConquerorsMissions.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="Key0"),
    Field("ref|string", name="Name"),
    Field("ref|string", name="Description"),
    Field("bool", name="Flag0"),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("ref|out", name="WorldArea", key="WorldAreas.dat"),
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("int", name="Unknown6"),
    Field("int", name="Unknown7"),
    Field("ref|out", name="QuestFlag1", key="QuestFlags.dat"),
    Field("ref|out", name="QuestFlag2", key="QuestFlags.dat"),
    Field("ref|out", name="Key1"),
    Field("ref|out", name="Quest", key="Quest.dat"),
    Field("ref|out", name="ConquerorsTroopType", key="ConquerorsTroopTypes.dat"),
    Field("ref|list|ref|out", name="ConquerorsTroopTypes1", key="ConquerorsTroopTypes.dat"),
    Field("ref|list|ref|out", name="ConquerorsTroopTypes2", key="ConquerorsTroopTypes.dat"),
    Field("ref|list|int", name="Data0"),
    Field("bool", name="Flag1"),
    Field("ref|out", name="NPCTextAudio", key="NPCTextAudio.dat"),
    Field("int", name="Unknown8"),
)
_new(
    "ConquerorsNotifications.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("ref|string", name="Unknown2"),
    Field("ref|string", name="Unknown3"),
    Field("ref|out", name="SoundEffect", key="SoundEffects.dat"),
)
_new(
    "ConquerorsPvPMissions.dat",
    Field("ref|out", name="ConquerorsFaction", key="ConquerorsFactions.dat"),
    Field("ref|out", name="ConquerorsMission", key="ConquerorsMissions.dat"),
)
_new(
    "ConquerorsRangedEffects.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="Key0"),
    Field("float", name="Unknown0"),
    Field("float", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("float", name="Unknown3"),
)
_new(
    "ConquerorsRecruits.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Name"),
    Field("ref|string", name="Unknown0"),
    Field("ref|out", name="Key0"),
    Field("ref|list|ref|out", name="ConquerorsTroopTypes", key="ConquerorsTroopTypes.dat"),
    Field("ref|list|int", name="Data0"),
    Field("int", name="Unknown1"),
    Field("bool", name="Flag0"),
    Field("ref|list|ref|out", name="Keys0"),
)
_new(
    "ConquerorsTerrainFeatures.dat",
    Field("ref|out", name="ExtraTerrainFeature", key="ExtraTerrainFeatures.dat"),
    Field("ref|list|ref|out", name="ContentCultures", key="ContentCultures.dat"),
)
_new(
    "ConquerorsTownResources.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
    Field("bool", name="Flag0"),
    Field("ref|string", name="Name"),
    Field("bool", name="Flag1"),
    Field("ref|out", name="ConquerorsFaction", key="ConquerorsFactions.dat"),
    Field("ref|string", name="Unknown1"),
)
_new(
    "ConquerorsTownUpgradesLayout.dat",
    Field("ref|out", name="ConquerorsCastleUpgrade", key="ConquerorsCastleUpgrades.dat"),
    Field("ref|string", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("bool", name="Flag0"),
    Field("ref|string", name="Unknown3"),
    Field("ref|string", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("bool", name="Flag1"),
)
_new(
    "ConquerorsTroopAdvantages.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Key1"),
    Field("bool", name="Flag0"),
)
_new(
    "ConquerorsTroopProperties.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Name"),
    Field("ref|string", name="Description"),
    Field("ref|string", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("ref|out", name="ConquerorsTroopTag1", key="ConquerorsTroopTags.dat"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("int", name="Unknown6"),
    Field("int", name="Unknown7"),
    Field("ref|out", name="ConquerorsTroopTag2", key="ConquerorsTroopTags.dat"),
    Field("ref|out", name="ConquerorsTroopResistance1", key="ConquerorsTroopResistances.dat"),
    Field("ref|out", name="ConquerorsTroopResistance2", key="ConquerorsTroopResistances.dat"),
)
_new(
    "ConquerorsTroopResistances.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
)
_new(
    "ConquerorsTroopTags.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Name"),
    Field("ref|string", name="Unknown0"),
)
_new(
    "ConquerorsTroopTypes.dat",
    Field("ref|string", name="Unknown0"),
    Field("ref|out", name="Key0"),
    Field("int", name="Unknown1"),
    Field("bool", name="Flag0"),
    Field("ref|string", name="Name"),
    Field("ref|generic", name="Unknown2", key="ConquerorsTroopTypes.dat"),
    Field("ref|list|ref|out", name="Keys0"),
    Field("ref|out", name="ConquerorsUnitType1", key="ConquerorsUnitTypes.dat"),
    Field("int", name="Unknown3"),
    Field("ref|list|ref|out", name="ConquerorsUnitTypes", key="ConquerorsUnitTypes.dat"),
    Field("ref|list|byte", name="Data0"),
    Field("ref|out", name="ConquerorsUnitType2", key="ConquerorsUnitTypes.dat"),
    Field("ref|out", name="ConquerorsUnitType3", key="ConquerorsUnitTypes.dat"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("float", name="Unknown6"),
    Field("ref|string", name="Unknown7"),
    Field("ref|string", name="Unknown8"),
    Field("ref|string", name="Unknown9"),
    Field("ref|string", name="Description"),
    Field("ref|out", name="NPCTextAudio1", key="NPCTextAudio.dat"),
    Field("ref|out", name="NPCTextAudio2", key="NPCTextAudio.dat"),
    Field("ref|list|ref|out", name="ConquerorsTroopTags", key="ConquerorsTroopTags.dat"),
    Field("ref|out", name="Key1"),
    Field("int", name="Unknown10"),
    Field(
        "ref|list|ref|out", name="ConquerorsTroopResistances", key="ConquerorsTroopResistances.dat"
    ),
    Field("int", name="Unknown11"),
    Field("ref|list|ref|out", name="Stats1", key="Stats.dat"),
    Field("ref|list|ref|out", name="Stats2", key="Stats.dat"),
    Field("bool", name="Flag1"),
)
_new(
    "ConquerorsTroopVeterancy.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
)
_new(
    "ConquerorsUnitLocation.dat",
    Field("ref|string", name="Id", unique=True),
    Field("bool", name="Flag0"),
    Field("bool", name="Flag1"),
)
_new(
    "ConquerorsUnitTypes.dat",
    Field("ref|string", name="Unknown0"),
    Field("ref|out", name="MonsterVariety", key="MonsterVarieties.dat"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("bool", name="Flag0"),
    Field("ref|out", name="Key0"),
    Field("bool", name="Flag1"),
    Field("ref|string", name="Unknown4", file_path=True, file_ext=".ao"),
    Field("int", name="Unknown5"),
    Field("bool", name="Flag2"),
)
_new(
    "ConquerorsVampireShrineEquivalencies.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Key1"),
)
_new(
    "CreditsContent.dat",
    Field("ref|string", name="Id", unique=True),
    Field("int", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("ref|string", name="Unknown2"),
    Field("ref|out", name="Key0"),
    Field("float", name="Unknown3"),
)
_new(
    "CreditsEntryFormats.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("int", name="Unknown2"),
)
_new("CreditsMusic.dat", Field("ref|out", name="Key0"))
_new(
    "CreditsProperties.dat",
    Field("ref|string", name="Id", unique=True),
    Field("short", name="Unknown0"),
)
_new(
    "DeferredItemStats.dat",
    Field("ref|out", name="Stat", key="Stats.dat"),
    Field("ref|string", name="Unknown0"),
    Field("ref|out", name="ClientString", key="ClientStrings.dat"),
    Field("ref|out", name="ClientStrings2", key="ClientStrings2.dat"),
)
_new(
    "DuplicantSkillTypeRules.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|list|ref|out", name="ActiveSkillType1", key="ActiveSkillType.dat"),
    Field("ref|list|ref|out", name="ActiveSkillType2", key="ActiveSkillType.dat"),
    Field("ref|list|ref|out", name="ActiveSkills", key="ActiveSkills.dat"),
)
_new(
    "DuplicantStats.dat",
    Field("ref|out", name="Key0"),
    Field("bool", name="Flag0"),
    Field("ref|out", name="Key1"),
    Field("ref|list|ref|out", name="Keys0"),
    Field("ref|list|ref|out", name="Keys1"),
)
_new(
    "DuplicantType.dat",
    Field("ref|string", name="Id", unique=True),
    Field("bool", name="Flag0"),
    Field("bool", name="Flag1"),
    Field("bool", name="Flag2"),
    Field("bool", name="Flag3"),
    Field("ref|out", name="Stat1", key="Stats.dat"),
    Field("bool", name="Flag4"),
    Field("short", name="Unknown0"),
    Field("ref|out", name="Key0"),
    Field("ref|out", name="Stat2", key="Stats.dat"),
    Field("ref|list|ref|out", name="Stats", key="Stats.dat"),
    Field("ref|list|byte", name="Data0"),
    Field("ref|out", name="Stat3", key="Stats.dat"),
)
_new(
    "DuplicantVarieties.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="DuplicantType", key="DuplicantType.dat"),
    Field("ref|out", name="MiscEffectPack1", key="MiscEffectPacks.dat"),
    Field("ref|out", name="MiscEffectPack2", key="MiscEffectPacks.dat"),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("ref|out", name="MiscAnimated", key="MiscAnimated.dat"),
)
_new(
    "DuplicantVarietiesArtVariations.dat",
    Field("ref|out", name="DuplicantType", key="DuplicantType.dat"),
    Field("int", name="Unknown0"),
    Field("ref|list|ref|out", name="DuplicantVarieties", key="DuplicantVarieties.dat"),
    Field("int", name="Unknown1"),
    Field("ref|out", name="Stat", key="Stats.dat"),
)
_new(
    "EndgameQuickActionButtons.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="QuickUseIcon"),
    Field("ref|out", name="Description", key="ClientStrings2.dat"),
    Field("ref|string", name="ButtonArt"),
    Field("ref|out", name="SoundEffectImpact", key="SoundEffects.dat"),
    Field("ref|out", name="SoundEffectStart", key="SoundEffects.dat"),
    Field("bool", name="Flag0"),
    Field("float", name="Unknown0"),
    Field("int", name="Unknown1"),
)
_new(
    "EndgameQuickActionButtonsRequiredQuestFlags.dat",
    Field("ref|out", name="Button", key="EndgameQuickActionButtons.dat"),
    Field("int", name="Unknown0"),
    Field("ref|out", name="QuestFlag", key="QuestFlags.dat"),
    Field("int", name="Unknown1"),
    Field("ref|out", name="QuestItem", key="BaseItemTypes.dat"),
    Field("ref|out", name="ErrorDescription", key="ClientStrings2.dat"),
    Field("bool", name="Flag0"),
    Field("ref|out", name="KeywordPopup", key="KeywordPopups.dat"),
)
_new(
    "EndgameQuickActionCurrencyItems.dat",
    Field("ref|out", name="Region", key="EndgameQuickActionButtons.dat"),
    Field("int", name="Unknown0"),
    Field("ref|out", name="BaseItemTypes", key="BaseItemTypes.dat"),
    Field("ref|out", name="KeywordPopup", key="KeywordPopups.dat"),
    Field("ref|out", name="ErrorDescription", key="ClientStrings2.dat"),
    Field("bool", name="Flag0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("ref|out", name="Key0", key="ClientStrings2.dat"),
)
_new(
    "ExtraTerrainFeatureAreaOverrides.dat",
    Field("ref|out", name="WorldArea", key="WorldAreas.dat"),
    Field("ref|out", name="ExtraTerrainFeature1", key="ExtraTerrainFeatures.dat"),
    Field("ref|out", name="ExtraTerrainFeature2", key="ExtraTerrainFeatures.dat"),
)
_new(
    "FilterSearchCategory.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Name"),
)
_new(
    "FilterSearchMenuType.dat",
    Field("ref|string", name="Id", unique=True),
    Field("int", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("bool", name="Flag0"),
)
_new(
    "FilterSearchOptions.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|list|int", name="Data0"),
    Field("ref|string", name="Unknown0"),
    Field("ref|out", name="FilterGroup", key="FilterSearchCategory.dat"),
    Field("bool", name="Flag0"),
    Field("bool", name="Flag1"),
    Field("bool", name="Flag2"),
    Field("bool", name="Flag3"),
    Field("ref|out", name="KeywordPopup", key="KeywordPopups.dat"),
    Field("ref|string", name="Name"),
)
_new(
    "GenericItemContainer.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="QuestFlag1", key="QuestFlags.dat"),
    Field("ref|string", name="Unknown0"),
    Field("bool", name="Flag0"),
    Field("ref|out", name="QuestFlag2", key="QuestFlags.dat"),
    Field("ref|string", name="Name"),
    Field("int", name="Unknown1"),
    Field("ref|out", name="GenericItemContainerLayout", key="GenericItemContainerLayout.dat"),
)
_new(
    "GenericItemContainerLayout.dat",
    Field("ref|string", name="Id", unique=True),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("bool", name="Flag0"),
    Field("bool", name="Flag1"),
)
_new(
    "GenericItemContainerSlot.dat",
    Field("ref|out", name="GenericItemContainerLayout", key="GenericItemContainerLayout.dat"),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("bool", name="Flag0"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("int", name="Unknown6"),
    Field("ref|out", name="GenericItemContainerSlotId", key="GenericItemContainerSlotId.dat"),
)
_new("GenericItemContainerSlotId.dat", Field("ref|string", name="Id", unique=True))
_new(
    "GrantedEffectStatSetsBooleanTemplates.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|list|ref|out", name="Keys0"),
)
_new(
    "Incursion2LimbVisuals.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="ItemVisualIdentity1", key="ItemVisualIdentity.dat"),
    Field("ref|out", name="ItemVisualIdentity2", key="ItemVisualIdentity.dat"),
)
# Keep the five-word layout. The second word is a zero-based Mods row.
_new(
    "IndexableMonsterMods.dat",
    Field("int", name="Index"),
    Field("int", name="ModsRow"),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
)
_new(
    "InsultingCryAudioEvents.dat",
    Field("ref|out", name="Key0"),
    Field("ref|list|ref|out", name="CharacterAudioEvents", key="CharacterAudioEvents.dat"),
)
_new(
    "InsultingCryAudioEventsOverride.dat",
    Field("ref|out", name="MonsterVariety", key="MonsterVarieties.dat"),
    Field("ref|list|ref|out", name="CharacterAudioEvents", key="CharacterAudioEvents.dat"),
    Field("ref|list|ref|out", name="NPCTextAudio", key="NPCTextAudio.dat"),
)
_new(
    "ItemBoxPaperDollInventoryLayout.dat",
    Field("ref|out", name="Inventory", key="Inventories.dat"),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("int", name="Unknown2"),
    Field("int", name="Unknown3"),
    Field("int", name="Unknown4"),
    Field("int", name="Unknown5"),
    Field("int", name="Unknown6"),
    Field("bool", name="Flag0"),
)
_new(
    "MapPinLogicTypes.dat",
    Field("ref|string", name="Id", unique=True),
    Field("bool", name="Flag0"),
    Field("bool", name="Flag1"),
    Field("ref|out", name="SoundEffect1", key="SoundEffects.dat"),
    Field("ref|out", name="SoundEffect2", key="SoundEffects.dat"),
    Field("ref|out", name="SoundEffect3", key="SoundEffects.dat"),
)
_new(
    "MeleeTrailsAdditive.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="Stat", key="Stats.dat"),
    Field("ref|out", name="MiscAnimated", key="MiscAnimated.dat"),
    Field("int", name="Unknown0"),
)
_new(
    "MercenaryCompanionVarieties.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="MonsterVariety", key="MonsterVarieties.dat"),
    Field("int", name="Unknown0"),
)
_new(
    "MicrotransactionMerchantStashVariations.dat",
    Field("ref|out", name="Key0"),
    Field("bool", name="Flag0"),
    Field("int", name="Unknown0"),
    Field("int", name="Unknown1"),
    Field("bool", name="Flag1"),
)
_new(
    "MiscTimelines.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0", file_path=True, file_ext=".atl"),
)
_new(
    "MiscTimelinesArtVariations.dat",
    Field("ref|string", name="Id", unique=True),
    Field("int", name="Unknown0"),
    Field("ref|list|ref|out", name="Keys0"),
)
_new(
    "NPCPromptObjects.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="MiscAnimated1", key="MiscAnimated.dat"),
    Field("ref|out", name="MiscAnimated2", key="MiscAnimated.dat"),
    Field("ref|out", name="MiscAnimated3", key="MiscAnimated.dat"),
    Field("int", name="Unknown0"),
    Field("ref|out", name="MinimapIcon", key="MinimapIcons.dat"),
)
_new(
    "PassiveSkillQuestStaticRewards.dat",
    Field("ref|out", name="PassiveSkill1", key="PassiveSkills.dat"),
    Field("ref|out", name="QuestFlag1", key="QuestFlags.dat"),
    Field("ref|string", name="Unknown0"),
    Field("ref|out", name="QuestFlag2", key="QuestFlags.dat"),
    Field("ref|string", name="Unknown1"),
    Field("bool", name="Flag0"),
    Field("ref|string", name="Unknown2"),
)
_new(
    "PlacementLocationDialogue.dat",
    Field("ref|out", name="ConquerorsTroopType", key="ConquerorsTroopTypes.dat"),
    Field("int", name="Unknown0"),
    Field("ref|out", name="Key0"),
    Field("ref|list|ref|out", name="NPCTextAudio", key="NPCTextAudio.dat"),
    Field("ref|out", name="SoundEffect", key="SoundEffects.dat"),
    Field("int", name="Unknown1"),
)
_new(
    "PoiseTypes.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|out", name="BuffCustomConsumption", key="BuffCustomConsumptions.dat"),
)
_new(
    "SearchWordVariants.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|string", name="Unknown0"),
    Field("ref|list|ref|string", name="Data0"),
)
_new(
    "SkillGemCombinationSupports.dat",
    Field("ref|out", name="SkillGem1", key="SkillGems.dat"),
    Field("ref|out", name="SkillGem2", key="SkillGems.dat"),
    Field("ref|list|ref|out", name="SkillGems", key="SkillGems.dat"),
)
_new(
    "SkillMiscAnimatedAudioParameters.dat",
    Field("ref|out", name="ActiveSkill", key="ActiveSkills.dat"),
    Field("int", name="Unknown0"),
    Field("ref|list|ref|string", name="Data0"),
    Field("ref|list|int", name="Data1"),
)
_new(
    "SkillMorphRebind.dat",
    Field("ref|out", name="ActiveSkill1", key="ActiveSkills.dat"),
    Field("ref|out", name="ActiveSkill2", key="ActiveSkills.dat"),
    Field("ref|list|ref|out", name="BuffDefinitions", key="BuffDefinitions.dat"),
)
_new("SpecialRarePacksPerArea.dat", Field("ref|out", name="Key0"), Field("ref|out", name="Key1"))
_new(
    "UniqueSoulEntrapment.dat",
    Field("int", name="Unknown0"),
    Field("ref|list|ref|out", name="MonsterVarieties", key="MonsterVarieties.dat"),
    Field("ref|list|ref|out", name="Keys0"),
    Field("int", name="Unknown1"),
    Field("ref|string", name="Id", unique=True),
    Field("ref|list|ref|out", name="Keys1"),
)
_new(
    "VeiledModArt.dat",
    Field("ref|string", name="Id", unique=True),
    Field("ref|list|ref|string", name="Data0"),
    Field("ref|list|ref|string", name="Data1"),
    Field("ref|list|ref|string", name="Data2"),
    Field("ref|string", name="Unknown0"),
    Field("ref|string", name="Unknown1"),
    Field("ref|string", name="Unknown2"),
    Field("ref|list|ref|string", name="Data3"),
    Field("ref|string", name="Unknown3"),
)
_new("VisualQuestFlags.dat", Field("ref|out", name="QuestFlag", key="QuestFlags.dat"))
_new(
    "WorldMapOnTravelDialogue.dat",
    Field("ref|out", name="Key0"),
    Field("ref|out", name="NPCType", key="NPCType.dat"),
    Field("ref|out", name="NPCTextAudio", key="NPCTextAudio.dat"),
)

# Builds 1.0.0.2.6 and 1.0.0.2.8 have one extra foreign key on each reward row.
rewards_update = Specification(2, specification)
rewards_update.poe2_patch = (1, 0, 0, 2, 6)
for name, extra in (
    ("QuestRewards.dat", Field("ref|out", name="QuestFlag", key="QuestFlags.dat")),
    (
        "PassiveSkillQuestStaticRewards.dat",
        Field("ref|out", name="PassiveSkill2", key="PassiveSkills.dat"),
    ),
):
    previous = specification[name]
    rewards_update[name] = TableSpec(
        [*previous.fields.values(), extra], list(previous.virtual_fields.values())
    )
