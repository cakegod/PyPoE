"""Generated from poe-tool-dev/dat-schema with pypoe schema generate."""

from PyPoE.game.schemas.fields import Specification, TableSpec, VirtualField

__all__ = ["specification"]

specification = Specification(
    1,
    {
        "AbyssBossLifeScalingPerLevel.dat": TableSpec(layout=(("Level", "int"), ("Life", "int"))),
        "AbyssObjects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("SpawnWeight", "int"),
                ("Unknown0", "int"),
                ("MetadataFile", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("Unknown1", "int"),
                ("DaemonSpawners", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("AbyssalDepths", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Flag0", "bool"),
            )
        ),
        "AchievementItemRewards.dat": TableSpec(
            layout=(
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("Rewards", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("Message", "ref|string"),
                ("Id", "ref|string"),
            )
        ),
        "AchievementItems.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Name", "ref|string"),
                ("CompletionsRequired", "int"),
                ("AchievementsKey", "ref|out", {"key": "Achievements.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "AchievementSetRewards.dat": TableSpec(
            layout=(
                ("SetId", "int", {"key": "AchievementSetsDisplay.dat", "key_id": "Id"}),
                ("AchievementsRequired", "int"),
                ("Rewards", "ref|list|ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("TotemPieceEveryNAchievements", "int"),
                ("Message", "ref|string"),
                ("NotificationIcon", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("HideoutName", "ref|string"),
                ("Id", "ref|string"),
            )
        ),
        "AchievementSetsDisplay.dat": TableSpec(
            layout=(("Id", "int", {"unique": True}), ("Title", "ref|string"), ("Art", "ref|string"))
        ),
        "Achievements.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("SetId", "int", {"key": "AchievementSetsDisplay.dat", "key_id": "Id"}),
                ("Objective", "ref|string"),
                ("HASH16", "ushort"),
                ("Flag0", "bool"),
                ("HideAchievementItems", "bool"),
                ("Flag1", "bool"),
                ("MinCompletedItems", "int"),
                ("TwoColumnLayout", "bool"),
                ("ShowItemCompletionsAsOne", "bool"),
                ("Unknown0", "ref|string"),
                ("SoftcoreOnly", "bool"),
                ("HardcoreOnly", "bool"),
                ("Flag2", "bool"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
            )
        ),
        "ActionTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HASH16", "ushort"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "ActiveSettings.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("LeagueInfoPanel", "ref|out", {"key": "LeagueInfoPanelVersions.dat"}),
                ("NewLeaguePopup", "ref|out", {"key": "TryTheNewLeagueVersions.dat"}),
                ("Logo", "ref|out", {"key": "GameLogos.dat"}),
                ("BackendError", "ref|out", {"key": "BackendErrors.dat"}),
            )
        ),
        "ActiveSkillRequirementIcons.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
            )
        ),
        "ActiveSkillRequirements.dat": TableSpec(
            layout=(
                ("GrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
                ("BuffDefinition", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Icon", "ref|out", {"key": "ActiveSkillRequirementIcons.dat"}),
            )
        ),
        "ActiveSkillType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("FlagStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "ActiveSkills.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("DisplayedName", "ref|string"),
                ("Description", "ref|string"),
                ("ActionType", "ref|out", {"key": "ActionTypes.dat"}),
                ("Icon_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("ActiveSkillTargetTypes", "ref|list|int"),
                ("ActiveSkillTypes", "ref|list|ref|out", {"key": "ActiveSkillType.dat"}),
                (
                    "WeaponRestriction_ItemClassesKeys",
                    "ref|list|ref|out",
                    {"key": "ItemClasses.dat"},
                ),
                ("WebsiteDescription", "ref|string"),
                ("WebsiteImage", "ref|string"),
                ("HideOnWebsite", "bool"),
                ("GrantedEffect", "ref|string"),
                ("Flag0", "bool"),
                ("SkillTotemId", "int"),
                ("IsManuallyCasted", "bool"),
                ("Input_StatKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Output_StatKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("MinionActiveSkillTypes", "ref|list|ref|out", {"key": "ActiveSkillType.dat"}),
                ("Flag1", "bool"),
                ("IsGem", "bool"),
                ("SecondarySkillSpecificStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("SkillMine", "int"),
                (
                    "AlternateSkillTargetingBehavioursKey",
                    "ref|out",
                    {"key": "AlternateSkillTargetingBehaviours.dat"},
                ),
                ("Flag2", "bool"),
                ("AIFile", "ref|string", {"file_path": True, "file_ext": ".ai"}),
                ("StatContextFlags", "ref|list|ref|out", {"key": "VirtualStatContextFlags.dat"}),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("TransfigureBase", "ref|generic", {"key": "ActiveSkills.dat"}),
                ("Unknown0", "ref|string"),
            )
        ),
        "Acts.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Part", "int"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "int"),
                ("ActNumber", "int"),
                ("WorldPanelImage", "ref|string"),
                ("WorldPanelImageEpilogue", "ref|string"),
                ("Unknown2", "int"),
                ("IsPostGame", "bool"),
                ("Unknown3", "int"),
                ("Keys0", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
            )
        ),
        "AddBuffToTargetVarieties.dat": TableSpec(
            layout=(
                ("BuffDefinitions", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Data0", "ref|list|int"),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "int"),
                ("Data1", "ref|list|int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Data2", "ref|list|int"),
            )
        ),
        "AdditionalLifeScaling.dat": TableSpec(
            layout=(
                ("IntId", "int"),
                ("ID", "ref|string"),
                ("DatFile", "ref|string", {"file_path": True, "file_ext": ".dat"}),
                ("Flag0", "bool"),
            )
        ),
        "AdditionalMonsterPacksFromStats.dat": TableSpec(
            layout=(
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "int"),
                ("MonsterPacksKeys", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
                ("AdditionalMonsterPacksStatMode", "int"),
                ("PackCountStatsKey", "ref|out", {"key": "Stats.dat"}),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsValues", "ref|list|int"),
                ("Unknown1", "int"),
                ("PackSizeStatsKey", "ref|out", {"key": "Stats.dat"}),
                ("T17SpawnChanceStatsKey", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "AdditionalMonstersFromMapStats.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Monsters", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
            )
        ),
        "AdvancedSkillsTutorial.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SkillGemInfoKey1", "ref|list|ref|out", {"key": "SkillGemInfo.dat"}),
                ("SkillGemInfoKey2", "ref|list|ref|out", {"key": "SkillGemInfo.dat"}),
                ("Description", "ref|string"),
                ("International_BK2File", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("SkillGemsKey", "ref|out", {"key": "SkillGems.dat"}),
                ("China_BK2File", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("CharactersKey", "ref|list|ref|out", {"key": "Characters.dat"}),
            )
        ),
        "AegisVariations.dat": TableSpec(
            layout=(
                ("Name", "ref|string"),
                ("DefendsAgainstPhysical", "bool"),
                ("DefendsAgainstFire", "bool"),
                ("DefendsAgainstCold", "bool"),
                ("DefendsAgainstLightning", "bool"),
                ("DefendsAgainstChaos", "bool"),
                ("ActiveBuff", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("DepletedBuff", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Key0", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("AnimatedEffect", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Keys0", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
            )
        ),
        "AfflictionBalancePerLevel.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Unknown3", "float"),
                ("Unknown4", "float"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "float"),
                ("Unknown14", "float"),
            )
        ),
        "AfflictionDustedMonsterCurrencyDropWeightingByItemRarity.dat": TableSpec(
            layout=(
                ("Rarity", "ref|out", {"key": "Rarity.dat"}),
                ("CurrencyDropWeighting", "float"),
            )
        ),
        "AfflictionEndgameWaveMods.dat": TableSpec(
            layout=(
                ("ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "AfflictionFixedMods.dat": TableSpec(
            layout=(("Rarity", "int"), ("Key0", "ref|out"), ("Mod", "ref|out", {"key": "Mods.dat"}))
        ),
        "AfflictionRandomModCategories.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Flag0", "bool"))
        ),
        "AfflictionRewardMapMods.dat": TableSpec(
            layout=(("ModsKey", "ref|out", {"key": "Mods.dat"}), ("Flag0", "bool"))
        ),
        "AfflictionRewardTypeVisuals.dat": TableSpec(
            layout=(("AfflictionRewardTypes", "int"), ("Id", "ref|string"), ("Name", "ref|string"))
        ),
        "AfflictionSplitDemons.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat", "unique": True}),
                (
                    "AfflictionRandomModCategoriesKey",
                    "ref|out",
                    {"key": "AfflictionRandomModCategories.dat"},
                ),
            )
        ),
        "AfflictionStartDialogue.dat": TableSpec(
            layout=(
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("NPCTextAudioKey", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("MonsterVarieties", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "AlternatePassiveAdditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AlternateTreeVersionsKey", "ref|out", {"key": "AlternateTreeVersions.dat"}),
                ("SpawnWeight", "int"),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Stat1Min", "int"),
                ("Stat1Max", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("PassiveType", "ref|list|int"),
                ("Unknown4", "int"),
            )
        ),
        "AlternatePassiveSkills.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AlternateTreeVersionsKey", "ref|out", {"key": "AlternateTreeVersions.dat"}),
                ("Name", "ref|string"),
                ("PassiveType", "ref|list|int", {"enum": "PASSIVE_SKILL_SIZES"}),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Stat1Min", "int"),
                ("Stat1Max", "int"),
                ("Stat2Min", "int"),
                ("Stat2Max", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("SpawnWeight", "int"),
                ("Unknown8", "int"),
                ("RandomMin", "int"),
                ("RandomMax", "int"),
                ("FlavourText", "ref|string"),
                ("DDSIcon", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("NodeSounds", "ref|out", {"key": "PassiveSkillTreeNodeSounds.dat"}),
            ),
            virtual_fields=(VirtualField(name="Icon_DDSFile", fields=("DDSIcon",), alias=True),),
        ),
        "AlternateQualityTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Description", "ref|string"),
                ("Item", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("ModEffectStat", "ref|out", {"key": "ModEffectStats.dat"}),
                ("MapStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "int"),
                ("IsCatalyst", "bool"),
                ("HASH16", "ushort"),
                ("CatalystMod", "ref|out", {"key": "Mods.dat"}),
            )
        ),
        "AlternateSkillTargetingBehaviours.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                (
                    "MaxDistance",
                    "int",
                    {
                        "description": "Maximum targeting distance used when no actor-specific override applies"
                    },
                ),
                ("ClientStrings", "ref|out", {"key": "ClientStrings.dat"}),
                ("MaxMineTargetingDistance", "int"),
                ("MaxTrapTargetingDistance", "int"),
                ("MaxTotemTargetingDistance", "int"),
                ("TargetingFlags", "ref|list|int"),
            )
        ),
        "AlternateTreeArt.dat": TableSpec(
            layout=(
                ("TreeVersion", "ref|out", {"key": "AlternateTreeVersions.dat", "unique": True}),
                ("RadiiArt", "ref|out", {"key": "PassiveJewelRadiiArt.dat"}),
                ("UIArt", "ref|out", {"key": "PassiveSkillTreeUIArt.dat"}),
                ("Key0", "ref|out"),
            )
        ),
        "AlternateTreeVersionKeystones.dat": TableSpec(
            layout=(
                ("Version", "ref|out", {"key": "AlternateTreeVersions.dat"}),
                ("StatValue", "int"),
                ("Conqueror", "ref|string"),
                ("InternalVersion", "int"),
            )
        ),
        "AlternateTreeVersions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Name", "ref|string"),
            )
        ),
        "AncestralEmbraceVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Minion", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("BuffTemplate", "ref|out", {"key": "BuffTemplates.dat"}),
            )
        ),
        "AncestralLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "AncestralTrialChieftains.dat": TableSpec(
            layout=(
                ("Tribe", "ref|out", {"key": "AncestralTrialTribes.dat", "unique": True}),
                ("Monster", "ref|out", {"key": "AncestralTrialMonsters.dat"}),
            )
        ),
        "AncestralTrialDialogue.dat": TableSpec(
            layout=(
                ("Tribe", "ref|out", {"key": "AncestralTrialTribes.dat"}),
                ("TrialEvent", "ref|out", {"key": "AncestralTrialDialogueEvents.dat"}),
                ("Unknown0", "int"),
                ("TextAudio", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("Character", "ref|out", {"key": "Characters.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
            )
        ),
        "AncestralTrialDialogueEvents.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Unknown0", "int"))
        ),
        "AncestralTrialFieldItems.dat": TableSpec(
            layout=(
                ("Unit", "ref|out", {"key": "AncestralTrialUnits.dat"}),
                ("Object", "ref|out", {"key": "MiscObjects.dat"}),
                ("HASH32", "uint"),
                ("Description", "ref|string"),
                ("Achievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("SoundEffectPurchase", "ref|out", {"key": "SoundEffects.dat"}),
                ("SoundEffectPlace", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "AncestralTrialItems.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("HASH16", "int"),
                ("Name", "ref|string"),
                ("Image", "ref|string"),
                ("Tribe", "ref|out", {"key": "AncestralTrialTribes.dat"}),
                ("Unknown0", "int"),
                ("Mods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("FlavorText", "ref|string"),
                ("Unknown1", "int"),
                ("Data0", "ref|list|byte"),
                ("SoundEffectPurchase", "ref|out", {"key": "SoundEffects.dat"}),
                ("SoundEffectEquip", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "AncestralTrialMonsters.dat": TableSpec(
            layout=(
                ("Unit", "ref|out", {"key": "AncestralTrialUnits.dat"}),
                ("Monster", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Animation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Achievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "AncestralTrialPositionType.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("PlayerTotemIcon", "ref|string"),
                ("Name", "ref|string"),
                ("EnemyTotemIcon", "ref|string"),
                ("PlayerTotemSmallIcon", "ref|string"),
                ("EnemyTotemSmallIcon", "ref|string"),
            )
        ),
        "AncestralTrialShopSlotEntries.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown3", "int"),
                ("Flag2", "bool"),
            )
        ),
        "AncestralTrialTribeOpinions.dat": TableSpec(
            layout=(
                ("SourceTribe", "ref|out", {"key": "AncestralTrialTribes.dat"}),
                ("TargetTribe", "ref|out", {"key": "AncestralTrialTribes.dat"}),
                ("Opinion", "int"),
            )
        ),
        "AncestralTrialTribes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("NPCHub", "ref|out", {"key": "NPCs.dat"}),
                ("Portrait", "ref|string"),
                ("TribeIcon", "ref|string"),
                ("TribeName", "ref|string"),
                ("FavourTracker", "ref|string"),
                ("UnlockQuestFlag", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Name", "ref|string"),
                ("QuestFlagLike", "ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlagDislike", "ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlagFightLost", "ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlagFightWin", "ref|out", {"key": "QuestFlags.dat"}),
                ("Achievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("NPCSitting", "ref|out", {"key": "NPCs.dat"}),
                ("AchievementRuthless", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("NPCArena", "ref|out", {"key": "NPCs.dat"}),
            ),
            virtual_fields=(VirtualField(name="NPC", fields=("NPCHub",), alias=True),),
        ),
        "AncestralTrialUnitPositions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "AncestralTrialUnits.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("Tribe", "ref|out", {"key": "AncestralTrialTribes.dat"}),
                ("Image", "ref|string"),
                ("TotemImage", "ref|string"),
                ("HASH16", "int"),
                ("Unknown0", "int"),
                ("Description", "ref|string"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Position", "ref|out", {"key": "AncestralTrialUnitPositions.dat"}),
            )
        ),
        "AnimateWeaponUniques.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "AnimatedGuardianInventories.dat": TableSpec(
            layout=(
                ("Inventory", "ref|out", {"key": "Inventories.dat"}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Unknown1", "int"),
            )
        ),
        "AnimatedObjectFlags.dat": TableSpec(
            layout=(
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "Animation.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Mainhand_AnimationKey", "ref|generic", {"key": "Animation.dat"}),
                ("Offhand_AnimationKey", "ref|generic", {"key": "Animation.dat"}),
                ("Flag3", "bool"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "ref|generic", {"key": "Animation.dat"}),
                ("Flag4", "bool"),
                ("Unknown1", "ref|generic", {"key": "Animation.dat"}),
                ("Data0", "ref|list|ref|string"),
            )
        ),
        "ApplyDamageFunctions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "ArchetypeRewards.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Key0", "ref|out"),
                ("Archetype", "ref|list|ref|out", {"key": "Archetypes.dat"}),
                ("Gem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("BK2File", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
            )
        ),
        "Archetypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("CharactersKey", "ref|out", {"key": "Characters.dat"}),
                ("PassiveSkillTreeURL", "ref|string"),
                ("AscendancyClassName", "ref|string"),
                ("Description", "ref|string"),
                ("UIImageFile", "ref|string"),
                ("TutorialVideo_BKFile", "ref|string", {"file_path": True, "file_ext": ".bk"}),
                ("Unknown0", "int"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("BackgroundImageFile", "ref|string"),
                ("IsTemporary", "bool"),
                ("Flag0", "bool"),
                ("ArchetypeImage", "ref|string"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
            )
        ),
        "ArchitectLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "ArchnemesisMetaRewards.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("RewardText", "ref|string"),
                ("RewardGroup", "int"),
                ("ScriptArgument", "ref|string"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
            )
        ),
        "ArchnemesisModComboAchievements.dat": TableSpec(
            layout=(
                ("Achievement", "ref|out", {"key": "AchievementItems.dat"}),
                ("Mods", "ref|list|ref|out", {"key": "ArchnemesisMods.dat"}),
            )
        ),
        "ArchnemesisModVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("BuffVisualOrbType", "ref|out", {"key": "BuffVisualOrbTypes.dat"}),
                ("MiscEffectPack", "ref|out", {"key": "MiscEffectPacks.dat"}),
                ("BuffVisual", "ref|list|ref|out", {"key": "BuffVisuals.dat"}),
                ("Monster", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("MonsterMiscAnimated", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("MonsterEffectPack", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
            )
        ),
        "ArchnemesisMods.dat": TableSpec(
            layout=(
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Name", "ref|string"),
                ("Visual", "ref|out", {"key": "ArchnemesisModVisuals.dat"}),
                ("TextStyles", "ref|list|ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
            )
        ),
        "ArchnemesisRecipes.dat": TableSpec(
            layout=(
                ("Result", "ref|out", {"key": "ArchnemesisMods.dat"}),
                ("Recipe", "ref|list|ref|out", {"key": "ArchnemesisMods.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "AreaInfluenceDoodads.dat": TableSpec(
            layout=(
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("StatValue", "int"),
                ("Unknown0", "float"),
                ("AOFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("Unknown2", "ref|string"),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "AreaTransitionAnimationTypes.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}),)
        ),
        "AreaTransitionAnimations.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("AnimationId", "ref|string"))
        ),
        "AreaTransitionInfo.dat": TableSpec(
            layout=(
                ("StartingArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("EndingArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("AnimationType", "ref|out", {"key": "AreaTransitionAnimationTypes.dat"}),
                ("AnimationMarauder", "ref|out", {"key": "AreaTransitionAnimations.dat"}),
                ("AnimationRanger", "ref|out", {"key": "AreaTransitionAnimations.dat"}),
                ("AnimationWitch", "ref|out", {"key": "AreaTransitionAnimations.dat"}),
                ("AnimationDualist", "ref|out", {"key": "AreaTransitionAnimations.dat"}),
                ("AnimationTemplar", "ref|out", {"key": "AreaTransitionAnimations.dat"}),
                ("AnimationShadow", "ref|out", {"key": "AreaTransitionAnimations.dat"}),
                ("AnimationScion", "ref|out", {"key": "AreaTransitionAnimations.dat"}),
                ("Animation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscObjectGround", "ref|list|ref|out", {"key": "MiscObjects.dat"}),
                ("Unknown0", "int"),
                ("BossObject", "ref|list|ref|out", {"key": "MiscObjects.dat"}),
            )
        ),
        "ArmourTypes.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("ArmourMin", "int"),
                ("ArmourMax", "int"),
                ("EvasionMin", "int"),
                ("EvasionMax", "int"),
                ("EnergyShieldMin", "int"),
                ("EnergyShieldMax", "int"),
                ("IncreasedMovementSpeed", "int"),
                ("WardMin", "int"),
                ("WardMax", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "Ascendancy.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ClassNo", "int"),
                ("Character", "ref|out", {"key": "Characters.dat"}),
                (
                    "CoordinateRect",
                    "ref|string",
                    {"description": "Coordinates in 'x1, y1, x2, y2' format"},
                ),
                ("RGBFlavourTextColour", "ref|string"),
                ("Name", "ref|string"),
                ("FlavourText", "ref|string"),
                ("OGGFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("PassiveTreeImage", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("BackgroundImage", "ref|string"),
                ("LeagueName", "ref|string"),
                ("LeagueFlavourText", "ref|string"),
                ("LeagueBackgroundImage", "ref|string"),
                ("LeaguePassiveTreeImage", "ref|string"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("LeagueIcon", "ref|string"),
                ("Flag0", "bool"),
                ("Key0", "ref|out", {"key": "PassiveSkillTreeUIArt.dat"}),
            ),
            virtual_fields=(VirtualField(name="CharactersKey", fields=("Character",), alias=True),),
        ),
        "AtlasExileBossArenas.dat": TableSpec(
            layout=(
                ("Conqueror", "ref|out", {"key": "AtlasExiles.dat"}),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
            ),
            virtual_fields=(VirtualField(name="WorldAreasKey", fields=("WorldArea",), alias=True),),
        ),
        "AtlasExileInfluence.dat": TableSpec(
            layout=(
                ("Conqueror", "ref|out", {"key": "AtlasExiles.dat"}),
                ("Sets", "ref|list|ref|out", {"key": "AtlasInfluenceSets.dat"}),
            )
        ),
        "AtlasExiles.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("InfluencedItemIncrStat", "ref|out", {"key": "Stats.dat"}),
                ("MapIcon", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("MapIcon2", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Title", "ref|string"),
                ("CitadelName", "ref|string"),
            )
        ),
        "AtlasFavouredMapSlots.dat": TableSpec(
            layout=(("SlotId", "int"), ("Unknown0", "int"), ("Unlock", "ref|string"))
        ),
        "AtlasFog.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "AtlasInfluenceData.dat": TableSpec(
            layout=(
                ("InfluencePack", "ref|out", {"key": "AtlasInfluenceOutcomes.dat"}),
                ("MonsterPacks", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
                ("BuffDefinition", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Keys0", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("BuffStatValues", "ref|list|int"),
                ("Keys1", "ref|list|ref|out", {"key": "MonsterPackCounts.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("InfluencePackSizeStat", "ref|out", {"key": "Stats.dat"}),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("ZanaInfluenceChanceStat", "ref|out", {"key": "Stats.dat"}),
                ("ZanaInfluenceMagicChanceStat", "ref|out", {"key": "Stats.dat"}),
                ("ZanaInfluenceRareChanceStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "AtlasInfluenceOutcomes.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Unknown0", "int"), ("Type", "int"))
        ),
        "AtlasInfluenceSets.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("InfluencePacks", "ref|list|ref|out", {"key": "AtlasInfluenceOutcomes.dat"}),
            )
        ),
        "AtlasMemoryLine.dat": TableSpec(
            layout=(
                ("League", "ref|string"),
                ("League2", "ref|string"),
                ("StartPointArt", "ref|string"),
                ("MidPointArt", "ref|string"),
                ("EndPointArt", "ref|string"),
                ("PathArt", "ref|string"),
            )
        ),
        "AtlasMissionTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Astrolabe", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Key0", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("ThreadType", "ref|out", {"key": "AtlasThreadTypes.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
            )
        ),
        "AtlasMods.dat": TableSpec(
            layout=(("ModsKey", "ref|out", {"key": "Mods.dat"}), ("AtlasModTiers", "int"))
        ),
        "AtlasNode.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Area1", "ref|out", {"key": "WorldAreas.dat"}),
                ("Flag0", "bool"),
                ("FlavourText", "ref|out", {"key": "FlavourText.dat"}),
                ("Connections", "ref|list|ref|generic", {"key": "AtlasNode.dat"}),
                ("Unknown0", "float"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Unknown3", "float"),
                ("Unknown4", "float"),
                ("UniqueArt", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("StartingNode", "bool"),
                ("NotOnAtlas", "bool"),
                ("DivCards", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("DivCardsHardmode", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Tier", "int"),
                ("HASH16", "ushort"),
                ("IsUniqueMap", "bool"),
                ("Region", "ref|out", {"key": "AtlasRegions.dat"}),
                ("Node_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("IsNormalMap", "bool"),
                ("RequiresSpecificItem", "bool"),
                ("VoidstoneSlot", "ref|out", {"key": "AtlasVoidstoneSlots.dat"}),
                ("MapDeviceLayout", "ref|out", {"key": "MapDeviceLayouts.dat"}),
                ("QuestStates", "ref|list|int"),
                ("Flag1", "bool"),
                ("NodeDisplayName", "ref|out", {"key": "ClientStrings2.dat"}),
                ("Area2", "ref|out", {"key": "WorldAreas.dat"}),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Unknown5", "float"),
                ("Flag4", "bool"),
                ("MapNodeHeader", "ref|out", {"key": "MapNodeHeader.dat"}),
                ("Flag5", "bool"),
                ("Unknown6", "int"),
                ("Flag6", "bool"),
            ),
            virtual_fields=(
                VirtualField(name="WorldAreasKey", fields=("Area1",), alias=True),
                VirtualField(name="FlavourTextKey", fields=("FlavourText",), alias=True),
            ),
        ),
        "AtlasNodeDefinition.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Area1", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("NotOnAtlas", "bool"),
                ("IsUniqueMap", "bool"),
                ("Node_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("IsNormalMap", "bool"),
                ("RequiresSpecificItem", "bool"),
                ("VoidstoneSlot", "ref|out", {"key": "AtlasVoidstoneSlots.dat"}),
                ("MapDeviceLayout", "ref|out", {"key": "MapDeviceLayouts.dat"}),
                ("QuestStates", "ref|list|int"),
                ("Flag0", "bool"),
                ("NodeDisplayName", "ref|out", {"key": "ClientStrings2.dat"}),
                ("Area2", "ref|out", {"key": "WorldAreas.dat"}),
                ("Flag1", "bool"),
                ("Header", "ref|out", {"key": "MapNodeHeader.dat"}),
                ("Unknown2", "int"),
                ("Flag2", "bool"),
            )
        ),
        "AtlasPassiveSkillSubTrees.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("UI_Image", "ref|string"),
                ("UI_Background", "ref|string"),
                ("IllustrationX", "int"),
                ("IllustrationY", "int"),
                ("CounterX", "int"),
                ("CounterY", "int"),
                ("Key0", "ref|out", {"key": "ClientStrings.dat"}),
                ("Key1", "ref|out", {"key": "ClientStrings.dat"}),
                ("Key2", "ref|out", {"key": "ClientStrings.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "float"),
                ("Description", "ref|string"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Icon", "ref|string", {"file_path": True, "file_ext": ".dds"}),
            )
        ),
        "AtlasPassiveSkillTreeGroupType.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}),)
        ),
        "AtlasPositions.dat": TableSpec(
            layout=(("Unknown0", "int"), ("Unknown1", "int"), ("X", "float"), ("Y", "float"))
        ),
        "AtlasPrimordialAltarChoiceTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("TopIconEater", "ref|string"),
                ("BottomIconEater", "ref|string"),
                ("TopIconExarch", "ref|string"),
                ("BottomIconExarch", "ref|string"),
                ("Text", "ref|string"),
            )
        ),
        "AtlasPrimordialAltarChoices.dat": TableSpec(
            layout=(
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Type", "ref|out", {"key": "AtlasPrimordialAltarChoiceTypes.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "AtlasPrimordialBossInfluence.dat": TableSpec(
            layout=(
                ("Boss", "ref|out", {"key": "AtlasPrimordialBosses.dat"}),
                ("Progress", "int"),
                ("MinMapTier", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("QuestItem", "ref|out", {"key": "QuestItems.dat"}),
                ("Unknown2", "float"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
            )
        ),
        "AtlasPrimordialBossOptions.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("DefaultIcon", "ref|string"),
                ("HoverIcon", "ref|string"),
                ("HighlightIcon", "ref|string"),
                ("EmptyIcon", "ref|string"),
                ("Description", "ref|out", {"key": "ClientStrings.dat"}),
                ("DescriptionActive", "ref|out", {"key": "ClientStrings.dat"}),
                ("ProgressTracker", "ref|string"),
                ("ProgressTrackerFill", "ref|string"),
                ("Name", "ref|string"),
                ("MapDeviceTrackerFill", "ref|string"),
                ("ProgressTrackerDefault", "ref|string"),
                ("ProgressTrackerHover", "ref|string"),
                ("ProgressTrackerSelected", "ref|string"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "AtlasPrimordialBosses.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("InfluenceComplete", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiniBossInvitation", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("BossInvitation", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("PickUpKey", "ref|out", {"key": "QuestFlags.dat"}),
                ("MinorBossKey", "ref|out", {"key": "QuestItems.dat"}),
                ("BossQuestKey", "ref|out", {"key": "QuestItems.dat"}),
                ("Tag", "ref|out", {"key": "Tags.dat"}),
                ("Altar", "ref|out", {"key": "MiscObjects.dat"}),
                ("AltarActivated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("OppositeTag", "ref|out", {"key": "Tags.dat"}),
            )
        ),
        "AtlasRegions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MemoryVault", "ref|out", {"key": "WorldAreas.dat"}),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
            )
        ),
        "AtlasThreadDynamicInventorySlots.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ThreadType", "ref|out", {"key": "AtlasThreadTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("BaseItemTypes", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "AtlasThreadTiers.dat": TableSpec(
            layout=(
                ("ThreadType", "ref|out", {"key": "AtlasThreadTypes.dat"}),
                ("Tier", "int"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
                ("Data2", "ref|list|byte"),
                ("Data3", "ref|list|byte"),
                ("Flag0", "bool"),
            )
        ),
        "AtlasThreadTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
                ("Key1", "ref|out", {"key": "Stats.dat"}),
                ("Key2", "ref|out", {"key": "Stats.dat"}),
                ("Key3", "ref|out", {"key": "Tags.dat"}),
                ("Unknown1", "ref|string"),
            )
        ),
        "AtlasThreadsLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "ref|string"),
            )
        ),
        "AtlasTrees.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("UnlockObjective", "ref|string"),
            )
        ),
        "AtlasUberMonsterLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "AtlasUpgradesInventoryLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Voidstone", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown1", "int"),
                ("Objective", "ref|string"),
                ("GrantAtlasUpgrade", "ref|out", {"key": "QuestFlags.dat"}),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "AtlasVoidstoneSlots.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SlotNumber", "int"),
                ("Voidstone", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "ref|string"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
                ("Key0", "ref|out", {"key": "Colours.dat"}),
                ("Key1", "ref|out", {"key": "Colours.dat"}),
            )
        ),
        "AuguryCardDialogue.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Key0", "ref|out"),
                ("Keys0", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("Keys1", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("Keys2", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
            )
        ),
        "AuguryCardTierInfo.dat": TableSpec(
            layout=(("Tier", "int"), ("Icon", "ref|string"), ("Frame", "ref|string"))
        ),
        "AuguryCardTiers.dat": TableSpec(
            layout=(
                ("Card", "ref|out", {"key": "AuguryCards.dat"}),
                ("Tier", "int"),
                ("Description", "ref|string"),
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Key0", "ref|out"),
                ("Body", "ref|string"),
            )
        ),
        "AuguryCards.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Key0", "ref|out"),
                ("Name", "ref|string"),
                ("Art", "ref|string"),
                ("Key1", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key2", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Unknown3", "int"),
            )
        ),
        "AuguryFactions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Icon", "ref|string"),
                ("Name", "ref|string"),
                ("Key0", "ref|out", {"key": "MiscAnimated.dat"}),
            )
        ),
        "AuguryLifeScalingPerLevel.dat": TableSpec(layout=(("Level", "int"), ("Scaling", "int"))),
        "AuguryPinnacleCards.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Body1", "ref|string"),
                ("Art", "ref|string"),
                ("Key0", "ref|out"),
                ("Keys0", "ref|list|ref|out"),
                ("Key1", "ref|out"),
                ("Name", "ref|string"),
                ("Key2", "ref|out"),
                ("Body2", "ref|string"),
            )
        ),
        "AuguryRewardOutcomes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Tier", "int"),
                ("Unknown0", "int"),
                ("Description", "ref|string"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Data0", "ref|list|byte"),
                ("Keys0", "ref|list|ref|out"),
                ("Icon", "ref|string"),
                ("Data1", "ref|list|byte"),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "AwardDisplay.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("BackgroundImage", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
                ("ForegroundImage", "ref|string"),
                ("OGGFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown5", "int"),
                ("Unknown6", "ref|string"),
                ("Flag0", "bool"),
            )
        ),
        "AzmeriCounterQuests.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Ascendancy", "ref|out", {"key": "Descendancy.dat"}),
                ("QuestFlagStart", "ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlagEnd", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "AzmeriFeatureRooms.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "AzmeriLifeScalingPerLevel.dat": TableSpec(layout=(("Level", "int"), ("MoreLife", "int"))),
        "AzmeriWoodsDustType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("ChargeAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("ReleaseAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Stats", "ref|out", {"key": "Stats.dat"}),
                ("BeamArt", "ref|out", {"key": "MiscBeams.dat"}),
                ("WeatherArt", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Text", "ref|string"),
            )
        ),
        "BYOCrafting.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("Action", "ref|string"),
                ("DescriptionRuthless", "ref|string"),
                ("ActionRuthless", "ref|string"),
                ("AchievementItems", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "BackendErrors.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Text", "ref|string"))
        ),
        "BaseItemTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ItemClassesKey", "ref|out", {"key": "ItemClasses.dat"}),
                ("Width", "int"),
                ("Height", "int"),
                ("Name", "ref|string"),
                ("InheritsFrom", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("DropLevel", "int"),
                ("FlavourTextKey", "ref|out", {"key": "FlavourText.dat"}),
                ("Implicit_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("SizeOnGround", "int"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("ModDomain", "int"),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("HASH32", "uint"),
                (
                    "VendorRecipe_AchievementItems",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                (
                    "Inflection",
                    "ref|string",
                    {"description": "the inflection identifier used for i18n in related fields"},
                ),
                ("EquipAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("IsCorrupted", "bool"),
                ("Identify_AchievementItems", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                (
                    "IdentifyMagic_AchievementItems",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                (
                    "FragmentBaseItemTypesKey",
                    "ref|generic",
                    {
                        "key": "BaseItemTypes.dat",
                        "description": "the item which represents this item in the fragment stash tab",
                    },
                ),
                ("Flag0", "bool"),
                ("SoundEffect2", "ref|out", {"key": "SoundEffects.dat"}),
                ("ItemStance", "ref|out", {"key": "ItemStances.dat"}),
                ("Flag1", "bool"),
                ("Unmodifiable", "bool"),
                ("Achievement1", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Achievement2", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag2", "bool"),
                ("ShopTag", "ref|out", {"key": "ShopTag.dat"}),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
                ("Data2", "ref|list|byte"),
                ("TalismanEnchants", "ref|list|ref|out", {"key": "Mods.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="SoundEffectsKeys", fields=("SoundEffect",), alias=True),
                VirtualField(name="ModDomainsKey", fields=("ModDomain",), alias=True),
                VirtualField(
                    name="ItemVisualIdentityKey", fields=("ItemVisualIdentity",), alias=True
                ),
                VirtualField(
                    name="VendorRecipe_AchievementItemsKeys",
                    fields=("VendorRecipe_AchievementItems",),
                    alias=True,
                ),
                VirtualField(
                    name="Identify_AchievementItemsKeys",
                    fields=("Identify_AchievementItems",),
                    alias=True,
                ),
                VirtualField(
                    name="IdentifyMagic_AchievementItemsKeys",
                    fields=("IdentifyMagic_AchievementItems",),
                    alias=True,
                ),
            ),
        ),
        "BattlePassRewards.dat": TableSpec(
            layout=(
                ("BattlePass", "ref|out", {"key": "BattlePasses.dat"}),
                ("RewardTier", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("Id", "ref|string"),
                ("RewardedMTX", "ref|list|ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("Unknown2", "int"),
                ("RewardDescription", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Flag1", "bool"),
                ("RewardTitle", "ref|string"),
                ("ItemFrameType", "ref|out", {"key": "ItemFrameType.dat"}),
                ("Track", "ref|out", {"key": "BattlePassTracks.dat"}),
                ("BaseItemTypeReward", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown6", "int"),
            )
        ),
        "BattlePassTracks.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("Unknown0", "ref|string"),
            )
        ),
        "BattlePasses.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("LeagueCategory", "int"),
                ("International_BK2File", "ref|string"),
                ("China_BK2File", "ref|string"),
                ("MapCompletionCount", "int"),
                ("Flag0", "bool"),
                ("Mtx", "ref|out", {"key": "MtxTypes.dat"}),
            )
        ),
        "BestiaryCapturableMonsters.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("BestiaryGroupsKey", "ref|out", {"key": "BestiaryGroups.dat"}),
                ("BestiaryEncountersKey", "ref|out", {"key": "BestiaryEncounters.dat"}),
                ("Flag0", "bool"),
                ("IconSmall", "ref|string"),
                ("Icon", "ref|string"),
                ("Boss_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("BestiaryGenusKey", "ref|out", {"key": "BestiaryGenus.dat"}),
                ("Flag1", "bool"),
                (
                    "BestiaryCapturableMonstersKey",
                    "ref|generic",
                    {"key": "BestiaryCapturableMonsters.dat"},
                ),
                ("IsDisabled", "bool"),
                ("Unknown0", "int"),
                ("Flag2", "bool"),
            )
        ),
        "BestiaryEncounters.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterPacksKey", "ref|out", {"key": "MonsterPacks.dat"}),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("MonsterSpawnerId", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
            )
        ),
        "BestiaryFamilies.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Icon", "ref|string"),
                ("IconSmall", "ref|string"),
                ("Illustration", "ref|string"),
                ("PageArt", "ref|string"),
                ("FlavourText", "ref|string"),
                ("Flag0", "bool"),
                ("TagsKey", "ref|out", {"key": "Tags.dat"}),
                ("Unknown0", "int"),
                ("ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("CurrencyItemsKey", "ref|out", {"key": "CurrencyItems.dat"}),
            )
        ),
        "BestiaryGenus.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("BestiaryGroupsKey", "ref|out", {"key": "BestiaryGroups.dat"}),
                ("Name2", "ref|string"),
                ("Icon", "ref|string"),
            )
        ),
        "BestiaryGroups.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("Illustration", "ref|string"),
                ("Name", "ref|string"),
                ("Icon", "ref|string"),
                ("IconSmall", "ref|string"),
                ("BestiaryFamiliesKey", "ref|out", {"key": "BestiaryFamilies.dat"}),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "BestiaryNets.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown0", "int"),
                ("CaptureMinLevel", "int"),
                ("CaptureMaxLevel", "int"),
                ("DropMinLevel", "int"),
                ("DropMaxLevel", "int"),
                ("Unknown1", "int"),
                ("IsEnabled", "bool"),
            )
        ),
        "BestiaryRecipeCategories.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Text", "ref|string"))
        ),
        "BestiaryRecipeComponent.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MinLevel", "int"),
                ("BestiaryFamiliesKey", "ref|out", {"key": "BestiaryFamilies.dat"}),
                ("BestiaryGroupsKey", "ref|out", {"key": "BestiaryGroups.dat"}),
                ("ModsKey", "ref|out", {"key": "Mods.dat"}),
                (
                    "BestiaryCapturableMonstersKey",
                    "ref|out",
                    {"key": "BestiaryCapturableMonsters.dat"},
                ),
                ("BeastRarity", "ref|out", {"key": "Rarity.dat"}),
                ("BestiaryGenusKey", "ref|out", {"key": "BestiaryGenus.dat"}),
            )
        ),
        "BestiaryRecipes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                (
                    "BestiaryRecipeComponentKeys",
                    "ref|list|ref|out",
                    {"key": "BestiaryRecipeComponent.dat"},
                ),
                ("Notes", "ref|string"),
                ("Category", "ref|out", {"key": "BestiaryRecipeCategories.dat"}),
                ("Flag0", "bool"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag1", "bool"),
                ("Unknown0", "int"),
                ("GameMode", "int", {"enum": "GAME_MODES"}),
                ("FlaskMod", "ref|out", {"key": "Mods.dat"}),
            )
        ),
        "BetrayalChoiceActions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BetrayalChoicesKey", "ref|out", {"key": "BetrayalChoices.dat"}),
                ("ClientStringsKey", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "BetrayalChoices.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Text", "ref|string"),
                ("Unknown0", "int"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "BetrayalDialogue.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "BetrayalTargets.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Data0", "ref|list|int"),
                ("BetrayalTargetsKey", "ref|out", {"key": "BetrayalTargets.dat"}),
                ("Unknown2", "int"),
                ("Job", "ref|out", {"key": "BetrayalJobs.dat"}),
                ("Relationship", "ref|list|ref|out", {"key": "BetrayalRelationshipState.dat"}),
                ("BetrayalUpgradesKey", "ref|out", {"key": "BetrayalUpgrades.dat"}),
                ("Flag0", "bool"),
                ("Data1", "ref|list|int"),
                ("PossibleChoices", "ref|list|ref|out", {"key": "BetrayalChoiceActions.dat"}),
                ("Flag1", "bool"),
                ("Data2", "ref|list|int"),
                ("NPCTextAudioKey", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Data3", "ref|list|int"),
            )
        ),
        "BetrayalForts.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("ExtraTerrainFeaturesKey", "ref|out", {"key": "ExtraTerrainFeatures.dat"}),
            )
        ),
        "BetrayalJobs.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Text", "ref|string"),
                ("ExtraTerrainFeaturesKey", "ref|out", {"key": "ExtraTerrainFeatures.dat"}),
                ("IconArt", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                (
                    "Completion_AchievementItemsKey",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                (
                    "OpenChests_AchievementItemsKey",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                (
                    "MissionCompletion_AchievementItemsKey",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("Art", "ref|string"),
            )
        ),
        "BetrayalRanks.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Text", "ref|string"),
                ("Level", "int"),
                ("RankImage", "ref|string"),
            )
        ),
        "BetrayalRelationshipState.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Text", "ref|string"))
        ),
        "BetrayalTargetJobAchievements.dat": TableSpec(
            layout=(
                ("BetrayalTargetsKey", "ref|out", {"key": "BetrayalTargets.dat"}),
                ("BetrayalJobsKey", "ref|out", {"key": "BetrayalJobs.dat"}),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "BetrayalTargetLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "BetrayalTargets.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BetrayalRanksKey", "ref|out", {"key": "BetrayalRanks.dat"}),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("BetrayalJobsKey", "ref|out", {"key": "BetrayalJobs.dat"}),
                ("Art", "ref|string"),
                ("Flag0", "bool"),
                ("ItemClasses", "ref|out", {"key": "ItemClasses.dat"}),
                ("FullName", "ref|string"),
                ("Safehouse_ARMFile", "ref|string", {"file_path": True, "file_ext": ".arm"}),
                ("ShortName", "ref|string"),
                ("Unknown0", "int"),
                ("SafehouseLeader_AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("Level3_AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("UltimatumAchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("ScriptArgument", "ref|string"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|int"),
                ("Key0", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "BetrayalTraitorRewards.dat": TableSpec(
            layout=(
                ("BetrayalJobsKey", "ref|out", {"key": "BetrayalJobs.dat"}),
                ("BetrayalTargetsKey", "ref|out", {"key": "BetrayalTargets.dat"}),
                ("BetrayalRanksKey", "ref|out", {"key": "BetrayalRanks.dat"}),
                ("Description", "ref|string"),
                ("Description2", "ref|string"),
            )
        ),
        "BetrayalUpgrades.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Description", "ref|string"),
                ("ModsKey", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("ArtFile", "ref|string"),
                ("BetrayalUpgradeSlotsKey", "int", {"enum": "BETRAYAL_UPGRADE_SLOTS"}),
                ("Data0", "ref|list|int"),
                ("ItemVisualIdentityKey0", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("ItemVisualIdentityKey1", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("ItemVisualIdentityKey2", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Unknown0", "int"),
                ("ItemClassesKey", "ref|out", {"key": "ItemClasses.dat"}),
            )
        ),
        "BetrayalWallLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "BeyondFactions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Boss", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("FactionChanceStat", "ref|out", {"key": "Stats.dat"}),
                ("BuffTemplate", "ref|out", {"key": "BuffTemplates.dat"}),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
            )
        ),
        "BindableVirtualKeys.dat": TableSpec(
            layout=(("KeyCode", "int"), ("Name", "ref|string"), ("Id", "ref|string"))
        ),
        "BlightBalancePerLevel.dat": TableSpec(
            layout=(
                ("Level", "int"),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
            )
        ),
        "BlightBossLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "BlightChestTypes.dat": TableSpec(
            layout=(("ChestsKey", "ref|out", {"key": "Chests.dat"}),)
        ),
        "BlightCoreNotablePassives.dat": TableSpec(
            layout=(
                ("Passive", "ref|out", {"key": "PassiveSkills.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("JewelStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "BlightCraftingItems.dat": TableSpec(
            layout=(
                ("Oil", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Tier", "int"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("UseType", "int"),
                ("NameShort", "ref|string"),
            ),
            virtual_fields=(VirtualField(name="BaseItemTypesKey", fields=("Oil",), alias=True),),
        ),
        "BlightCraftingRecipes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BlightCraftingItemsKeys", "ref|list|ref|out", {"key": "BlightCraftingItems.dat"}),
                ("BlightCraftingResultsKey", "ref|out", {"key": "BlightCraftingResults.dat"}),
                ("BlightCraftingTypesKey", "ref|out", {"key": "BlightCraftingTypes.dat"}),
            )
        ),
        "BlightCraftingResults.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("PassiveSkill", "ref|out", {"key": "PassiveSkills.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="ModsKey", fields=("Mod",), alias=True),
                VirtualField(name="PassiveSkillsKey", fields=("PassiveSkill",), alias=True),
            ),
        ),
        "BlightCraftingTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "BlightCraftingUniques.dat": TableSpec(
            layout=(("WordsKey", "ref|out", {"key": "Words.dat"}),)
        ),
        "BlightEncounterTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Icon", "ref|string"),
                ("IsGeneric", "bool"),
                ("Weight", "int"),
                ("Unknown0", "ref|generic", {"key": "BlightEncounterTypes.dat"}),
            )
        ),
        "BlightEncounterWaves.dat": TableSpec(
            layout=(
                ("MonsterSpawnerId", "ref|string"),
                ("EncounterType", "ref|out", {"key": "BlightEncounterTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Wave", "int"),
            )
        ),
        "BlightRewardTypes.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Icon", "ref|string"))
        ),
        "BlightStashTabLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("FirstSlotIndex", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("SlotSize", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
            )
        ),
        "BlightTopologies.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BlightTopologyNodesKey", "ref|out", {"key": "BlightTopologyNodes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
            )
        ),
        "BlightTopologyNodes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Data0", "ref|list|int"),
                ("Size", "int"),
                ("Angle", "int"),
                ("Data1", "ref|list|int"),
                ("Data2", "ref|list|int"),
                ("Data3", "ref|list|int"),
                ("Data4", "ref|list|int"),
                ("Data5", "ref|list|int"),
                ("Data6", "ref|list|int"),
                ("Unknown0", "int"),
            )
        ),
        "BlightTowerAuras.dat": TableSpec(
            layout=(
                ("Id", "int", {"unique": True}),
                ("BuffDefinitionsKey", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Unknown0", "int"),
                ("MiscAnimatedKey", "ref|out", {"key": "MiscAnimated.dat"}),
            )
        ),
        "BlightTowers.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Description", "ref|string"),
                ("Icon", "ref|string"),
                ("NextUpgradeOptions", "ref|list|ref|generic", {"key": "BlightTowers.dat"}),
                ("Unknown0", "int"),
                ("Tier", "ref|string"),
                ("Radius", "int"),
                ("Unknown1", "int"),
                ("SpendResourceAchievement", "ref|out", {"key": "AchievementItems.dat"}),
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsKeys2", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "BlightTowersPerLevel.dat": TableSpec(
            layout=(
                ("BlightTowersKey", "ref|out", {"key": "BlightTowers.dat"}),
                ("Unknown0", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Cost", "int"),
                ("Unknown1", "int"),
            )
        ),
        "BlightedSporeAuras.dat": TableSpec(
            layout=(
                ("BuffDefinitionsKey", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("BuffStatValues", "ref|list|int"),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("Unknown1", "int"),
            )
        ),
        "BloodTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ImpactSoundCrit", "ref|out", {"key": "ImpactSoundData.dat"}),
                ("ImpactSoundGoreCrit", "ref|out", {"key": "ImpactSoundData.dat"}),
                ("Animation", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("ImpactSoundGoreHit", "ref|out", {"key": "ImpactSoundData.dat"}),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("EffectSmall", "ref|out", {"key": "DamageEffectVariations.dat"}),
                ("EffectLarge", "ref|out", {"key": "DamageEffectVariations.dat"}),
                ("EffectCrit", "ref|out", {"key": "DamageEffectVariations.dat"}),
                ("EffectGoreSmall", "ref|out", {"key": "DamageEffectVariations.dat"}),
                ("EffectGoreLarge", "ref|out", {"key": "DamageEffectVariations.dat"}),
                ("EffectGoreCrit", "ref|out", {"key": "DamageEffectVariations.dat"}),
                ("EffectFirstBloodSmall", "ref|out", {"key": "DamageEffectVariations.dat"}),
                ("EffectFirstBloodLarge", "ref|out", {"key": "DamageEffectVariations.dat"}),
                (
                    "EffectFirstBloodCrit",
                    "ref|out",
                    {"key": "MicrotransactionPortalVariations.dat"},
                ),
            )
        ),
        "BossKillEvent.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("AreaLevel", "int"),
                ("Monster", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Key0", "ref|out"),
                ("Unknown0", "int"),
                ("QuestFlag2", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "BreachArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Portal", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Chest", "ref|out", {"key": "MiscAnimated.dat"}),
                ("LargeChest", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Effect", "ref|out", {"key": "MiscAnimated.dat"}),
                ("BuffVisualSmall", "ref|out", {"key": "BuffVisuals.dat"}),
                ("BuffVisualBig", "ref|out", {"key": "BuffVisuals.dat"}),
                ("LargeChestMarker", "ref|out", {"key": "MiscAnimated.dat"}),
                ("SoulerCoaster", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("CloseEffect", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Encounter", "ref|out", {"key": "Environments.dat"}),
            )
        ),
        "BreachBossLifeScalingPerLevel.dat": TableSpec(
            layout=(("MonsterLevel", "int"), ("LifeMultiplier", "int"))
        ),
        "BreachElement.dat": TableSpec(
            layout=(
                ("Element", "ref|string", {"unique": True}),
                ("ShardBaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseBreachstone", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("BossMapMod", "ref|out", {"key": "Stats.dat"}),
                ("DuplicateBoss", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "BreachLifeScalingPerLevel.dat": TableSpec(layout=(("Level", "int"), ("Scale", "int"))),
        "BreachStashTabSubStashGroup.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("Group", "ref|generic", {"key": "BreachStashTabSubStashGroup.dat"}),
                ("Icon", "ref|string"),
                ("Unknown0", "ref|string"),
                ("Flag0", "bool"),
                ("Unknown1", "float"),
            )
        ),
        "Breachstones.dat": TableSpec(
            layout=(
                ("BaseType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("MapTierEquivalent", "int"),
                ("HASH32", "uint"),
                ("UpgradesTo", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("UpgradeCurrency", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "BrequelEncounterSkills.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Key0", "ref|out"),
                ("Description", "ref|string"),
                ("Art", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Flag0", "bool"),
            )
        ),
        "BrequelFruitQuests.dat": TableSpec(
            layout=(
                ("Id", "int", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("TreeGraftbloodRequired", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "BrequelFruitRewardTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Description", "ref|string"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
                ("AchievementItem", "ref|out", {"key": "AchievementItems.dat"}),
                ("AchievementItemHardmode", "ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "BrequelFruitTypes.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Reward", "ref|out", {"key": "BrequelFruitRewardTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Unknown2", "int"),
            )
        ),
        "BrequelGraftGrantedSkillLevels.dat": TableSpec(
            layout=(("AreaLevel", "int"), ("SkillLevel", "int"), ("RequiredLevel", "int"))
        ),
        "BrequelGraftInventoryLayout.dat": TableSpec(
            layout=(
                ("Inventory", "ref|out", {"key": "Inventories.dat"}),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "BrequelGraftSkillStats.dat": TableSpec(
            layout=(
                ("GraftStat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("PlayerStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "BrequelGraftTypes.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("AOFileLeftArm", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("AOFileRightArm", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("NPC", "ref|out", {"key": "NPCs.dat"}),
                ("Unknown0", "int"),
                ("AISFile", "ref|string", {"file_path": True, "file_ext": ".ais"}),
                ("Achievement", "ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "BrequelGrafts.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Arm", "ref|string"),
                ("SkillGem", "ref|out", {"key": "SkillGems.dat"}),
                ("Unknown0", "int"),
                ("SkillAnimation", "ref|string"),
            )
        ),
        "BrequelItemResourceValues.dat": TableSpec(
            layout=(("FleshgraftLevel", "int"), ("GraftbloodStorage", "int"))
        ),
        "BrequelLockerLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("Name", "ref|string"),
            )
        ),
        "BrequelPassiveSubTrees.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("RewardStringSingle", "ref|out", {"key": "ClientStrings.dat"}),
                ("RewardStringMultiple", "ref|out", {"key": "ClientStrings.dat"}),
                ("Wombgift", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "BrequelTreeSlots.dat": TableSpec(
            layout=(
                ("PassiveSkill", "ref|out", {"key": "PassiveSkills.dat", "unique": True}),
                ("BrequelSubTree", "ref|out", {"key": "BrequelPassiveSubTrees.dat"}),
            )
        ),
        "BuffDefinitions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("Invisible", "bool"),
                ("Removable", "bool"),
                ("Name", "ref|string"),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("CancelOnDeath", "bool"),
                ("Unknown0", "int"),
                ("ShowCount", "bool"),
                ("Maximum_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Current_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
                ("BuffVisualsKey", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("BuffCategory", "int"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("BuffLimit", "int"),
                ("Flag7", "bool"),
                ("Id2", "ref|string"),
                ("IsRecovery", "bool"),
                ("Flag8", "bool"),
                ("MinStat", "ref|out", {"key": "Stats.dat"}),
                ("Flag9", "bool"),
                ("UIStackMode", "int"),
                ("Flag10", "bool"),
                ("IsSkillBuff", "bool"),
                ("Unknown2", "int"),
                ("Keys0", "ref|list|ref|out"),
                ("Flag11", "bool"),
                ("Flag12", "bool"),
                ("MultiPartAchievement", "ref|list|ref|out", {"key": "MultiPartAchievements.dat"}),
                ("Flag13", "bool"),
                ("Stats2", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("GrantedFlags", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("GrantedStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("ConditionStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag14", "bool"),
                ("Flag15", "bool"),
                ("Flag16", "bool"),
                ("Flag17", "bool"),
                ("Flag18", "bool"),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
                ("Data0", "ref|list|int"),
                ("Unknown3", "ref|string"),
                ("Keys1", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag19", "bool"),
            ),
            virtual_fields=(
                VirtualField(name="Binary_StatsKeys", fields=("GrantedFlags",), alias=True),
                VirtualField(name="BinaryStats", fields=("GrantedFlags",), alias=True),
            ),
        ),
        "BuffTemplates.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BuffDefinitionsKey", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Buff_StatValues", "ref|list|int"),
                ("AuraRadius", "int"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("BuffVisualsKey", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Unknown0", "float"),
                ("Flag0", "bool"),
                ("StatsKey", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("InPresence", "bool"),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "BuffVisualOrbArt.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|ref|string"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "int"),
                ("MonsterExpiredSound", "ref|out", {"key": "SoundEffects.dat"}),
                ("PlayerExpiredSound", "ref|out", {"key": "SoundEffects.dat"}),
                ("PlayerAcquiredSound", "ref|out", {"key": "SoundEffects.dat"}),
                ("Key0", "ref|out"),
                ("Flag0", "bool"),
                ("Unknown5", "int"),
            )
        ),
        "BuffVisualOrbTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "float"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Unknown3", "float"),
                ("Unknown4", "int"),
                ("Flag0", "bool"),
                ("RadiusStat", "ref|out", {"key": "Stats.dat"}),
                ("HeightStat", "ref|out", {"key": "Stats.dat"}),
                ("Unknown5", "int"),
                ("Unknown6", "float"),
                ("Unknown7", "int"),
                ("Unknown8", "float"),
                ("Flag1", "bool"),
                ("Unknown9", "float"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
            )
        ),
        "BuffVisualOrbs.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BuffVisualOrbTypesKey", "ref|out", {"key": "BuffVisualOrbTypes.dat"}),
                ("BuffVisualOrbArtKeys", "ref|list|ref|out", {"key": "BuffVisualOrbArt.dat"}),
                (
                    "Player_BuffVisualOrbArtKeys",
                    "ref|list|ref|out",
                    {"key": "BuffVisualOrbArt.dat"},
                ),
                ("BuffVisualOrbArtKeys2", "ref|list|ref|out", {"key": "BuffVisualOrbArt.dat"}),
            )
        ),
        "BuffVisualSetEntries.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("BuffVisual", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Unknown1", "int"),
            )
        ),
        "BuffVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BuffDDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("EPKFiles1", "ref|list|ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("EPKFiles2", "ref|list|ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("PreloadGroups", "ref|list|ref|out", {"key": "PreloadGroups.dat"}),
                ("Flag0", "bool"),
                ("BuffName", "ref|string"),
                ("MiscAnimated1", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimated2", "ref|out", {"key": "MiscAnimated.dat"}),
                ("BuffDescription", "ref|string"),
                ("EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("HasExtraArt", "bool"),
                ("ExtraArt", "ref|string"),
                ("Data0", "ref|list|int"),
                ("EPKFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("BuffVisualOrbs", "ref|list|ref|out", {"key": "BuffVisualOrbs.dat"}),
                ("MiscAnimated3", "ref|out", {"key": "MiscAnimated.dat"}),
                ("WeaponEffect", "ref|out", {"key": "SkillWeaponEffects.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Data1", "ref|list|ref|string"),
            )
        ),
        "BuffVisualsArtVariations.dat": TableSpec(
            layout=(
                ("Buff", "ref|string"),
                ("BuffVisual", "ref|list|ref|out", {"key": "BuffVisuals.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "BuiltInItemFilters.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Filter", "ref|string"),
                ("Unknown0", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown1", "ref|string"),
            )
        ),
        "CharacterAudioEvents.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Event", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                (
                    "Goddess_CharacterTextAudioKeys",
                    "ref|list|ref|out",
                    {
                        "key": "CharacterTextAudio.dat",
                        "description": "For the Goddess Bound/Scorned/Unleashed unique",
                    },
                ),
                (
                    "JackTheAxe_CharacterTextAudioKeys",
                    "ref|list|ref|out",
                    {"key": "CharacterTextAudio.dat", "description": "For Jack the Axe unique"},
                ),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Data0", "ref|list|byte"),
            )
        ),
        "CharacterEventTextAudio.dat": TableSpec(
            layout=(
                ("Event", "ref|out", {"key": "CharacterAudioEvents.dat"}),
                ("Character", "ref|out", {"key": "Characters.dat"}),
                ("TextAudio", "ref|list|ref|out", {"key": "CharacterTextAudio.dat"}),
            )
        ),
        "CharacterPanelDescriptionModes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("FormatString_Positive", "ref|string"),
                ("FormatString_Negative", "ref|string"),
            )
        ),
        "CharacterPanelStats.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("StatsKeys1", "ref|list|ref|out", {"key": "Stats.dat"}),
                (
                    "CharacterPanelDescriptionModesKey",
                    "ref|out",
                    {"key": "CharacterPanelDescriptionModes.dat"},
                ),
                ("StatsKeys2", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsKeys3", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("CharacterPanelTabsKey", "ref|out", {"key": "CharacterPanelTabs.dat"}),
                ("Flag0", "bool"),
                (
                    "StatDescriptionFunctions",
                    "ref|list|ref|out",
                    {"key": "StatDescriptionFunctions.dat"},
                ),
                ("Unknown0", "int"),
                ("Flag1", "bool"),
            )
        ),
        "CharacterPanelTabs.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Text", "ref|string"),
                ("Unknown1", "int"),
            )
        ),
        "CharacterStartQuestState.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("QuestKeys", "ref|list|ref|out", {"key": "Quest.dat"}),
                ("QuestFlags", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("NPCs", "ref|list|ref|out", {"key": "NPCs.dat"}),
                ("MapPinsKeys", "ref|list|ref|out", {"key": "MapPins.dat"}),
                ("Keys0", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Areas", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
            )
        ),
        "CharacterStartStateSet.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "CharacterStartStates.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("CharactersKey", "ref|out", {"key": "Characters.dat"}),
                ("Level", "int"),
                ("PassiveSkillsKeys", "ref|list|ref|out", {"key": "PassiveSkills.dat"}),
                ("CharacterStartStateSetKey", "ref|out", {"key": "CharacterStartStateSet.dat"}),
                ("HubArea", "ref|out", {"key": "WorldAreas.dat"}),
                (
                    "CharacterStartQuestStateKeys",
                    "ref|list|ref|out",
                    {"key": "CharacterStartQuestState.dat"},
                ),
                ("Flag0", "bool"),
                ("InfoText", "ref|string"),
                ("Ascendancy", "ref|out", {"key": "Ascendancy.dat"}),
            )
        ),
        "CharacterTextAudio.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("SoundFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("ParrotSoundFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "Characters.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("ACTFile", "ref|string", {"file_path": True, "file_ext": ".act"}),
                ("BaseMaxLife", "int"),
                ("BaseMaxMana", "int"),
                ("WeaponSpeed", "int", {"description": "Attack Speed in milliseconds"}),
                ("MinDamage", "int"),
                ("MaxDamage", "int"),
                ("MaxAttackDistance", "int"),
                ("Icon", "ref|string"),
                ("IntegerId", "int"),
                ("BaseStrength", "int"),
                ("BaseDexterity", "int"),
                ("BaseIntelligence", "int"),
                ("StartingMeleeSkill", "ref|list|ref|out", {"key": "GrantedEffectsPerLevel.dat"}),
                ("Description", "ref|string"),
                ("StartSkillGem", "ref|out", {"key": "SkillGems.dat"}),
                ("Key0", "ref|out"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("CharacterSize", "int"),
                ("IntroSoundFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("StartWeapons", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Gender", "ref|string"),
                ("TraitDescription", "ref|string"),
                ("StartSupportGem", "ref|out", {"key": "SkillGems.dat"}),
                ("Key1", "ref|out", {"key": "SkillGems.dat"}),
                ("Key2", "ref|out", {"key": "SkillGems.dat"}),
                ("StartingWeaponBase", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown2", "int"),
                ("Mods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("PassiveTreeImage", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("TencentVideo", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("AttrsAsId", "ref|string"),
                ("LoginScreen", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("PlayerCritter", "ref|string"),
                ("PlayerEffect", "ref|string"),
                ("AfterImage", "ref|string"),
                ("Mirage", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("CloneImmobile", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("ReplicateClone", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("LightningClone", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown5", "float"),
                ("Unknown6", "float"),
                ("SkillTreeBackground", "ref|string"),
                ("Clone", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Double", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("MirageWarrior", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("DoubleTwo", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("DarkExile", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Attr", "ref|string"),
                ("AttrLowercase", "ref|string"),
                ("Script", "ref|string"),
                ("GhostArmMtx", "ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Unknown7", "int"),
                ("Key3", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Key4", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown8", "int"),
                ("Unknown9", "float"),
                ("LightningCloneBreach", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Key5", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "ChatColours.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("HASH32", "uint"))
        ),
        "ChatIcons.dat": TableSpec(layout=(("Icon", "ref|string"), ("Image", "ref|string"))),
        "ChestClusters.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ChestsKeys", "ref|list|ref|out", {"key": "Chests.dat"}),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "ChestEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Normal_EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Normal_Closed_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Normal_Open_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Magic_EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Unique_EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Rare_EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Magic_Closed_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unique_Closed_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Rare_Closed_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Magic_Open_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unique_Open_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Rare_Open_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
            )
        ),
        "Chests.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Name", "ref|string"),
                ("AOFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown1", "int"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Unknown2", "int"),
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag5", "bool"),
                ("ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("ChestEffectsKey", "ref|out", {"key": "ChestEffects.dat"}),
                ("MinLevel", "int"),
                ("Unknown3", "ref|string"),
                ("MaxLevel", "int"),
                ("Key0", "ref|out"),
                ("UnlockItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                (
                    "Encounter_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("LockedError", "ref|out", {"key": "BackendErrors.dat"}),
                ("InheritsFrom", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("Flag6", "bool"),
                ("MinimapIcons", "ref|out", {"key": "MinimapIcons.dat"}),
                ("Unknown4", "ref|string"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Flag7", "bool"),
                ("Colour", "ref|out", {"key": "Colours.dat"}),
                ("OutlineColour", "ref|out", {"key": "Colours.dat"}),
                ("Flag8", "bool"),
                ("Flag9", "bool"),
                ("LeagueChallenges", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("IsHardmode", "bool"),
                ("StatsHardmode", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag10", "bool"),
                ("ObjectQuickAction", "ref|list|ref|out", {"key": "WorldObjectQuickActions.dat"}),
                ("Flag11", "bool"),
                ("Unknown7", "int"),
            )
        ),
        "ChieftainLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "ClientLakeDifficulty.dat": TableSpec(
            layout=(("Id", "int"), ("Scaling", "float"), ("Unknown0", "int"), ("Unknown1", "int"))
        ),
        "ClientLeagueAction.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("GamepadButton", "ref|out", {"key": "GamepadButton.dat"}),
                ("Unknown0", "int"),
                ("GamepadIcon", "ref|string"),
            )
        ),
        "ClientStrings.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("XBoxText", "ref|string"),
                ("XBoxText2", "ref|string"),
                ("HASH32", "uint"),
                ("PlaystationText", "ref|string"),
                ("Unknown0", "ref|string"),
            )
        ),
        "ClientStrings2.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("XBoxText", "ref|string"),
                ("XBoxText2", "ref|string"),
                ("HASH32", "uint"),
                ("PlaystationText", "ref|string"),
                ("Unknown0", "ref|string"),
            )
        ),
        "CloneShot.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat", "unique": True}),
                ("MiscAnimated1", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimated2", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimated3", "ref|out", {"key": "MiscAnimated.dat"}),
            )
        ),
        "Colours.dat": TableSpec(
            layout=(
                ("Item", "ref|string"),
                ("Red", "int"),
                ("Green", "int"),
                ("Blue", "int"),
                ("RgbCode", "ref|string"),
            )
        ),
        "Commands.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Command", "ref|string"),
                ("SendsGenericCommandPacket", "bool"),
                ("EnglishCommand", "ref|string"),
                ("Description", "ref|string"),
                ("Flag0", "bool"),
            )
        ),
        "CompletionNotification.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Art", "ref|string"),
                ("Sound", "ref|out", {"key": "SoundEffects.dat"}),
                ("PopupMessage", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "ComponentAttributeRequirements.dat": TableSpec(
            layout=(
                (
                    "BaseItemTypesKey",
                    "ref|string",
                    {"key": "BaseItemTypes.dat", "key_id": "Id", "unique": True},
                ),
                ("ReqStr", "int"),
                ("ReqDex", "int"),
                ("ReqInt", "int"),
            )
        ),
        "ComponentCharges.dat": TableSpec(
            layout=(
                (
                    "BaseItemTypesKey",
                    "ref|string",
                    {"key": "BaseItemTypes.dat", "key_id": "Id", "unique": True},
                ),
                ("MaxCharges", "int"),
                ("PerCharge", "int"),
                ("MaxCharges2", "int"),
                ("PerCharge2", "int"),
            )
        ),
        "ConditionalAchievements.dat": TableSpec(
            layout=(
                ("Achievement", "ref|out", {"key": "AchievementItems.dat", "unique": True}),
                ("MinLevel", "int"),
                ("Unknown0", "int"),
            )
        ),
        "CoreLeagues.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("DisableChanceStat", "ref|out", {"key": "Stats.dat"}),
                ("DisableStat", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("LeagueChanceStat", "ref|out", {"key": "Stats.dat"}),
                ("AdditionalLeagueChanceStat", "ref|out", {"key": "Stats.dat"}),
                ("BaseLeagueChanceStat", "ref|out", {"key": "Stats.dat"}),
                ("ForcedSpawnStat", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("LeagueCountOverrideStat", "ref|out", {"key": "Stats.dat"}),
                ("Key0", "ref|out"),
                ("Unknown0", "int"),
                ("Flag2", "bool"),
                ("Key1", "ref|out", {"key": "Stats.dat"}),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Keys0", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag5", "bool"),
                ("Key2", "ref|out", {"key": "Stats.dat"}),
                ("SurpassingChanceStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "CorpseSinkVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("AOFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Flag1", "bool"),
            )
        ),
        "CorpseTypeTags.dat": TableSpec(
            layout=(
                ("Tag", "ref|out", {"key": "Tags.dat"}),
                ("Name", "ref|string"),
                ("RavenousBuff", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Icon", "ref|string"),
                ("Unknown0", "int"),
                ("TypeTag", "ref|out", {"key": "TypeTags.dat"}),
                ("Unknown1", "ref|string"),
                ("MinimapIcon", "ref|out", {"key": "MinimapIcons.dat"}),
            )
        ),
        "CosmeticsEquipPanelMode.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("PanelUpperBackground", "ref|string"),
                ("UpperBackground", "ref|string"),
            )
        ),
        "CostTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("FormatText", "ref|string"),
                ("Divisor", "int"),
            )
        ),
        "CountdownTimers.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BackgroundArt", "ref|string"),
                ("Text", "ref|string"),
                ("FightCountdown", "ref|out", {"key": "SoundEffects.dat"}),
                ("Countdown", "ref|list|ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "float"),
                ("Unknown4", "int"),
                ("Unknown5", "float"),
            )
        ),
        "CraftingBenchOptions.dat": TableSpec(
            layout=(
                ("HideoutNPCsKey", "ref|out", {"key": "HideoutNPCs.dat"}),
                ("Order", "int"),
                ("AddMod", "ref|out", {"key": "Mods.dat"}),
                ("Cost_BaseItemTypes", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Cost_Values", "ref|list|int"),
                ("RequiredLevel", "int"),
                ("Name", "ref|string"),
                ("CraftingBenchCustomAction", "int"),
                ("ItemClasses", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("Links", "int"),
                ("SocketColours", "ref|string"),
                ("Sockets", "int"),
                ("ItemQuantity", "int"),
                ("Keys0", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("Description", "ref|string"),
                ("IsDisabled", "bool"),
                ("IsAreaOption", "bool"),
                (
                    "RecipeIds",
                    "ref|list|int",
                    {"key": "RecipeUnlockDisplay.dat", "key_id": "RecipeId"},
                ),
                ("Tier", "int"),
                (
                    "CraftingItemClassCategories",
                    "ref|list|ref|out",
                    {"key": "CraftingItemClassCategories.dat"},
                ),
                ("Unknown0", "int"),
                ("Data0", "ref|list|byte"),
                ("AchievementItems", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("AddEnchantment", "ref|out", {"key": "Mods.dat"}),
                ("SortCategory", "ref|out", {"key": "CraftingBenchSortCategories.dat"}),
                ("ModType", "ref|out", {"key": "ModType.dat"}),
                ("Flag0", "bool"),
                ("Unknown3", "int"),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
                ("Key1", "ref|out", {"key": "Stats.dat"}),
                ("Key2", "ref|out", {"key": "Stats.dat"}),
                ("MapDevice", "bool"),
                ("PassiveSkills", "ref|list|ref|out", {"key": "PassiveSkills.dat"}),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("Data1", "ref|list|int"),
                ("Flag1", "bool"),
            ),
            virtual_fields=(
                VirtualField(name="Cost", fields=("Cost_BaseItemTypes", "Cost_Values"), zip=True),
                VirtualField(name="AddModOrEnchantment", fields=("AddMod", "AddEnchantment")),
            ),
        ),
        "CraftingBenchSortCategories.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|out", {"key": "ClientStrings.dat"}),
                ("IsVisible", "bool"),
                ("Type", "ref|out", {"key": "CraftingBenchTypes.dat"}),
            )
        ),
        "CraftingBenchSpecificOptionId.dat": TableSpec(
            layout=(("Unknown0", "ref|string", {"unique": True}), ("Key0", "ref|out"))
        ),
        "CraftingBenchTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("HideoutDoodad", "ref|out", {"key": "HideoutCraftingBenchDoodads.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "CraftingBenchUnlockCategories.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("UnlockType", "ref|string"),
                (
                    "CraftingItemClassCategories",
                    "ref|list|ref|out",
                    {"key": "CraftingItemClassCategories.dat"},
                ),
                ("ObtainingDescription", "ref|string"),
            )
        ),
        "CraftingItemClassCategories.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ItemClasses", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("CategoryCode", "ref|string"),
                ("Text", "ref|string"),
                ("CraftingBenchTypes", "ref|list|ref|out", {"key": "CraftingBenchTypes.dat"}),
            )
        ),
        "CraftingSpreeType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("CurrencyItem", "ref|list|ref|out", {"key": "CurrencyItems.dat"}),
                ("CurrencyCount", "ref|list|int"),
                ("ItemClass", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("Flag0", "bool"),
                ("Text", "ref|string"),
                ("Unknown0", "int"),
                ("Key0", "ref|out"),
            )
        ),
        "CrucibleDifficulty.dat": TableSpec(
            layout=(
                ("Number", "ref|string"),
                ("Name", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "CrucibleEndgameMonsterPacks.dat": TableSpec(
            layout=(
                ("Tier", "ref|string", {"unique": True}),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
            )
        ),
        "CrucibleLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int")),
            virtual_fields=(VirtualField(name="Life", fields=("MoreLife",), alias=True),),
        ),
        "CruciblePlayerClassOffsets.dat": TableSpec(
            layout=(
                ("Character", "ref|out", {"key": "Characters.dat", "unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "CrucibleTags.dat": TableSpec(
            layout=(("Tag", "ref|string", {"unique": True}), ("Flag0", "bool"))
        ),
        "CurrencyApplyModeAlternativeCurrency.dat": TableSpec(
            layout=(
                ("CurrencyItem", "ref|out", {"key": "CurrencyItems.dat", "unique": True}),
                ("AltCurrencyUse", "ref|out", {"key": "CurrencyItems.dat"}),
            )
        ),
        "CurrencyExchange.dat": TableSpec(
            layout=(
                ("Item", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Category", "ref|out", {"key": "CurrencyExchangeCategories.dat"}),
                ("SubCategory", "ref|out", {"key": "CurrencyExchangeCategories.dat"}),
                ("EnabledInStandardLeague", "bool"),
                ("EnabledInChallengeLeague", "bool"),
                ("GoldPurchaseFee", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "CurrencyExchangeCategories.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Name", "ref|string"))
        ),
        "CurrencyItems.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("StackSize", "int"),
                ("CurrencyUseType", "int"),
                ("Action", "ref|string"),
                ("Directions", "ref|string"),
                (
                    "FullStack_BaseItemTypesKey",
                    "ref|out",
                    {
                        "key": "BaseItemTypes.dat",
                        "description": "Full stack transforms into this item",
                    },
                ),
                ("Description", "ref|string"),
                ("Usage_AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Scroll", "bool"),
                ("Possession_AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("Keys0", "ref|list|ref|out"),
                ("Data0", "ref|list|int"),
                ("CurrencyTab_StackSize", "int"),
                ("XBoxDirections", "ref|string"),
                ("Unknown0", "int"),
                ("ModifyMapsAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                (
                    "ModifyContractsAchievements",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("CombineAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("ChangedForHardmode", "bool"),
                ("DescriptionHardmode", "ref|string"),
                ("IsGold", "bool"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            ),
            virtual_fields=(VirtualField(name="Stacks", fields=("StackSize",), alias=True),),
        ),
        "CurrencyStashTabLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("FirstSlotIndex", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("ShowIfEmpty", "bool"),
                ("SlotGroup", "int"),
            )
        ),
        "CurrencyUseEffects.dat": TableSpec(
            layout=(
                ("CurrencyItem", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Unknown0", "int"),
                ("BK2File", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("Flag0", "bool"),
                ("BK2File2", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("Flag1", "bool"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Unknown1", "float"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "CustomAddModCurrency.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("ItemClasses", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("BaseItemTypes", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "CustomLeagueMonsterReplacements.dat": TableSpec(
            layout=(
                ("RegularLeagueMonster", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("GauntletMonster", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "CustomLeagueRoomReplacements.dat": TableSpec(
            layout=(("RegularLeague", "ref|string", {"unique": True}), ("Gauntlet", "ref|string"))
        ),
        "DaemonSpawningData.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MonsterVarieties", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "DamageEffectVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MiscAnimated", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Particles", "ref|list|ref|string", {"file_path": True, "file_ext": ".pet"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Data0", "ref|list|ref|string"),
                ("Data1", "ref|list|ref|string"),
                ("EffectPack", "ref|out", {"key": "MiscEffectPacks.dat"}),
            )
        ),
        "DamageHitEffects.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                (
                    "DamageEffectPC",
                    "ref|list|ref|out",
                    {"key": "DamageEffectVariations.dat", "unique": True},
                ),
                ("DamageEffectConsole", "ref|list|ref|out", {"key": "DamageEffectVariations.dat"}),
            )
        ),
        "DamageParticleEffects.dat": TableSpec(
            layout=(
                ("DamageParticleEffectTypes", "int"),
                ("Variation", "int"),
                ("PETFile", "ref|string", {"file_path": True, "file_ext": ".pet"}),
                ("ImpactSoundData1", "ref|out", {"key": "ImpactSoundData.dat"}),
                ("ImpactSoundData2", "ref|out", {"key": "ImpactSoundData.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "DamageWhenHitEffects.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("HitEffect", "ref|out", {"key": "DamageHitEffects.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "Dances.dat": TableSpec(
            layout=(
                ("MtxTypeKey", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("CharactersKey", "ref|out", {"key": "Characters.dat"}),
            )
        ),
        "DaressoPitFights.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterPack", "ref|out", {"key": "MonsterPacks.dat"}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Flag2", "bool"),
            )
        ),
        "DeepwaterBalancePerLevel.dat": TableSpec(
            layout=(("Key0", "ref|out"), ("Unknown0", "int"))
        ),
        "DeepwaterBiomes.dat": TableSpec(
            layout=(("Id", "ref|string"), ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}))
        ),
        "DeepwaterCharts.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Biome", "ref|out", {"key": "DeepwaterBiomes.dat"}),
            )
        ),
        "DeepwaterConnectionStrings.dat": TableSpec(
            layout=(("Id", "int"), ("Keys0", "ref|list|ref|out", {"key": "ClientStrings.dat"}))
        ),
        "DeepwaterConstants.dat": TableSpec(layout=(("Id", "ref|string"), ("Value", "int"))),
        "DeepwaterCraftingClasses.dat": TableSpec(
            layout=(
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
            )
        ),
        "DeepwaterCraftingCurrencies.dat": TableSpec(
            layout=(
                ("Currency", "ref|out", {"key": "CurrencyItems.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Cost", "int"),
                ("Unknown3", "int"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
                ("NPCAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Unknown4", "int"),
                ("Unknown5", "ref|string"),
                ("Flag0", "bool"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Flag1", "bool"),
            )
        ),
        "DeepwaterCraftingDialogueByClass.dat": TableSpec(
            layout=(
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("NPCDialogue", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("DialogueWeighting", "ref|list|int"),
                ("Unknown0", "int"),
            )
        ),
        "DeepwaterCursedDucats.dat": TableSpec(
            layout=(("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}), ("Id", "int"))
        ),
        "DeepwaterLifeScalingPerLevel.dat": TableSpec(layout=(("Level", "int"), ("Life", "int"))),
        "DeepwaterLockerLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Key0", "ref|out"),
                ("Unknown8", "int"),
                ("Unknown9", "ref|string"),
            )
        ),
        "DeepwaterLootBottleUniqueMessages.dat": TableSpec(
            layout=(
                ("Unique", "ref|out", {"key": "Words.dat"}),
                ("Message", "ref|out", {"key": "ClientStrings2.dat"}),
            )
        ),
        "DeepwaterLootBottles.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Key0", "ref|out"),
                ("Description", "ref|out", {"key": "ClientStrings2.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "DeepwaterRooms.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ArmFiles", "ref|string", {"file_path": True, "file_ext": ".arm"}),
                ("Unknown0", "int"),
                ("Name", "ref|string"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Biome", "ref|out", {"key": "DeepwaterBiomes.dat"}),
                ("Unknown4", "int"),
                ("Key0", "ref|out"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Unknown7", "ref|generic", {"key": "DeepwaterRooms.dat"}),
                ("Special", "bool"),
                ("AchievementItems", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "DeepwaterStatsPerCursedDucat.dat": TableSpec(
            layout=(
                ("Count", "int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
            )
        ),
        "DeepwaterUpgrades.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("QuestState", "int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsValues", "ref|list|int"),
            )
        ),
        "DefaultMonsterStats.dat": TableSpec(
            layout=(
                ("DisplayLevel", "ref|string"),
                ("Damage", "float"),
                ("Evasion", "int"),
                ("Accuracy", "int"),
                ("MonsterLife", "int"),
                ("Experience", "int"),
                ("MinionLife", "int"),
                ("Armour", "int"),
                ("Difficulty", "int"),
                ("MinionDamage", "float"),
                ("AltLife1", "int"),
                ("AltDamage1", "float"),
                ("AltDamage2", "float"),
                ("AltLife2", "int"),
                ("EvasiveEvasion", "int"),
                ("AilmentThreshold", "int"),
                ("MonsterPhysConversionMulti", "int"),
            ),
            virtual_fields=(
                VirtualField(name="Life", fields=("MonsterLife",), alias=True),
                VirtualField(name="AllyLife", fields=("MinionLife",), alias=True),
            ),
        ),
        "DeliriumStashTabLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("FirstSlotIndex", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("SlotSize", "int"),
                ("Flag0", "bool"),
            )
        ),
        "DelveAzuriteShop.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("SpawnWeight", "int"),
                ("Cost", "int"),
                ("MinDepth", "int"),
                ("IsResonator", "bool"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "DelveBiomes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("UIImage", "ref|string"),
                ("SpawnWeight_Depth", "ref|list|int"),
                ("SpawnWeight_Values", "ref|list|int"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Art2D", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag0", "bool"),
                ("Data2", "ref|list|int"),
            )
        ),
        "DelveCatchupDepths.dat": TableSpec(layout=(("Level", "int"), ("Depth", "int"))),
        "DelveCraftingModifierDescriptions.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Description", "ref|string"))
        ),
        "DelveCraftingModifiers.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("AddedModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("NegativeWeight_TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("NegativeWeight_Values", "ref|list|int"),
                ("ForcedAddModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                (
                    "ForbiddenDelveCraftingTagsKeys",
                    "ref|list|ref|out",
                    {"key": "DelveCraftingTags.dat"},
                ),
                (
                    "AllowedDelveCraftingTagsKeys",
                    "ref|list|ref|out",
                    {"key": "DelveCraftingTags.dat"},
                ),
                ("CanMirrorItem", "bool"),
                ("CorruptedEssenceChance", "int"),
                ("CanImproveQuality", "bool"),
                ("HasLuckyRolls", "bool"),
                ("SellPrice_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("CanRollWhiteSockets", "bool"),
                ("Weight_TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("Weight_Values", "ref|list|int"),
                (
                    "DelveCraftingModifierDescriptionsKeys",
                    "ref|list|ref|out",
                    {"key": "DelveCraftingModifierDescriptions.dat"},
                ),
                (
                    "BlockedDelveCraftingModifierDescriptionsKeys",
                    "ref|list|ref|out",
                    {"key": "DelveCraftingModifierDescriptions.dat"},
                ),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "DelveCraftingTags.dat": TableSpec(
            layout=(("TagsKey", "ref|out", {"key": "Tags.dat"}), ("ItemClass", "ref|string"))
        ),
        "DelveDynamite.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("ProjectilesKey", "ref|out", {"key": "Projectiles.dat"}),
                ("Key0", "ref|out"),
                ("Dynamite_MiscObjectsKey", "ref|out", {"key": "MiscObjects.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("MiscAnimatedKey", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown8", "int"),
            )
        ),
        "DelveFeatures.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("SpawnWeight", "ref|list|int"),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Image", "ref|string"),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Data0", "ref|list|int"),
                ("MinDepth", "ref|list|int"),
                ("Description", "ref|string"),
                ("Unknown0", "int"),
                ("Data1", "ref|list|int"),
                ("Data2", "ref|list|int"),
                ("Data3", "ref|list|int"),
                ("Data4", "ref|list|int"),
                ("Data5", "ref|list|byte"),
                ("Data6", "ref|list|byte"),
            )
        ),
        "DelveFlares.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Projectile", "ref|out", {"key": "Projectiles.dat"}),
                ("Object", "ref|out", {"key": "MiscObjects.dat"}),
                ("Unknown0", "int"),
                ("Key0", "ref|out"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "DelveLevelScaling.dat": TableSpec(
            layout=(
                ("Depth", "int"),
                ("MonsterLevel", "int"),
                ("Unknown0", "int"),
                ("SulphiteCost", "int"),
                ("MonsterLevel2", "int"),
                ("MoreMonsterDamage", "int"),
                ("MoreMonsterLife", "int"),
                ("DarknessResistance", "int"),
                ("LightRadius", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
            )
        ),
        "DelveMonsterSpawners.dat": TableSpec(
            layout=(
                ("BaseMetadata", "ref|string"),
                ("Unknown0", "int"),
                ("Monster", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Flag8", "bool"),
                ("Flag9", "bool"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Key0", "ref|out"),
                ("Flag10", "bool"),
                ("Flag11", "bool"),
                ("Unknown13", "int"),
                ("Script", "ref|string"),
                ("Flag12", "bool"),
            )
        ),
        "DelveResourcePerLevel.dat": TableSpec(layout=(("AreaLevel", "int"), ("Sulphite", "int"))),
        "DelveRewardTierConstants.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "DelveRobotVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Joint", "ref|list|ref|string"),
                ("Pet", "ref|out", {"key": "Pet.dat"}),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
            )
        ),
        "DelveRooms.dat": TableSpec(
            layout=(
                ("DelveBiomesKey", "ref|out", {"key": "DelveBiomes.dat"}),
                ("DelveFeaturesKey", "ref|out", {"key": "DelveFeatures.dat"}),
                ("ARMFile", "ref|string", {"file_path": True, "file_ext": ".arm"}),
            )
        ),
        "DelveStashTabLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("FirstSlotIndex", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("SlotSize", "int"),
                ("HideIfEmpty", "bool"),
                ("Image", "ref|string"),
            )
        ),
        "DelveUpgrades.dat": TableSpec(
            layout=(
                ("DelveUpgradeTypeKey", "int", {"enum": "DELVE_UPGRADE_TYPE"}),
                ("UpgradeLevel", "int"),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Cost", "int"),
                ("Unknown0", "int"),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown1", "int"),
            ),
            virtual_fields=(
                VirtualField(name="Stats", fields=("StatsKeys", "StatValues"), zip=True),
            ),
        ),
        "Descendancy.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("BackgroundImage", "ref|string"),
                ("FlavourText", "ref|string"),
                ("CoordinateRect", "ref|string"),
                ("RGBFlavourTextColour", "ref|string"),
                ("UnlockCondition", "ref|string"),
                ("SoundEffectOpen", "ref|out", {"key": "SoundEffects.dat"}),
                ("SoundEffectAccept", "ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown0", "int"),
                ("UIArt", "ref|out", {"key": "UIArtAscendancy.dat"}),
                ("Flag0", "bool"),
                ("PassiveTreeUIArt", "ref|out", {"key": "PassiveSkillTreeUIArt.dat"}),
            )
        ),
        "DescentExiles.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("CharactersKey", "ref|out", {"key": "Characters.dat"}),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "DescentRewardChests.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BaseItemTypesKeys1", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys2", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys3", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys4", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys5", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys6", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys7", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys8", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys9", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys10", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys11", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys12", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("BaseItemTypesKeys13", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("BaseItemTypesKeys14", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "DescentStarterChest.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("CharactersKey", "ref|out", {"key": "Characters.dat"}),
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("SocketColours", "ref|string"),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
            )
        ),
        "DialogueEvent.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Timer", "int"))
        ),
        "DisplayCaseTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Base", "ref|string"),
                ("HoverMiddle", "ref|string"),
                ("HoverRight", "ref|string"),
                ("Glass", "ref|string"),
                ("CrackedGlass", "ref|string"),
                ("TopLeftCorner", "ref|string"),
                ("TopRightCorner", "ref|string"),
                ("BottomLeftCorner", "ref|string"),
                ("BottomRightCorner", "ref|string"),
                ("Unknown1", "float"),
                ("Flag0", "bool"),
            )
        ),
        "DisplayMinionMonsterType.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "DivinationBuffTemplates.dat": TableSpec(
            layout=(
                ("Buff", "ref|out", {"key": "BuffTemplates.dat"}),
                ("DivCardArt", "ref|out", {"key": "DivinationCardArt.dat"}),
            )
        ),
        "DivinationCardArt.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("ArtFile", "ref|string"),
                ("Effects", "ref|list|int", {"enum": "CARD_ANIMATED_EFFECTS"}),
                ("MaskFile", "ref|string"),
            )
        ),
        "DivinationCardStashTabLayout.dat": TableSpec(
            layout=(
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("IsInGame", "bool"),
                ("IsEnabled", "bool"),
            )
        ),
        "DivinationWindowVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("WindowArt", "ref|string"),
                ("ButtonArt", "ref|string"),
            )
        ),
        "Doors.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}), ("Flag0", "bool"))),
        "DroneBaseTypes.dat": TableSpec(
            layout=(
                ("BaseType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Type", "ref|out", {"key": "DroneTypes.dat"}),
                ("Charges", "int"),
                ("Duration", "int"),
                ("EnemyLimit", "int"),
                ("Visual", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Empowerment", "int"),
                ("UseAchievement", "ref|out", {"key": "AchievementItems.dat"}),
                ("CreatedViaPowerCore", "bool"),
            )
        ),
        "DroneTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Key0", "ref|out", {"key": "QuestFlags.dat"}),
                ("Key1", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("DeployText", "ref|string"),
                ("Unknown0", "ref|string"),
                ("UnlockedStat", "ref|out", {"key": "Stats.dat"}),
                ("SocketableText", "ref|string"),
                ("NotPoweredText", "ref|string"),
            )
        ),
        "DropEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
            )
        ),
        "DropPool.dat": TableSpec(
            layout=(
                ("Group", "ref|string", {"unique": True}),
                ("Weight", "int"),
                ("Data0", "ref|list|int"),
                ("WeightHardmode", "int"),
            )
        ),
        "DynamicCraftingBenchTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("BackgroundArt", "ref|string"),
                ("Description", "ref|string"),
                ("Name", "ref|string"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Keys0", "ref|list|ref|out"),
                ("Unknown1", "int"),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Key2", "ref|out"),
                ("Key3", "ref|out"),
                ("Flag0", "bool"),
                ("Key4", "ref|out"),
                ("Key5", "ref|out"),
                ("Key6", "ref|out"),
                ("Key7", "ref|out"),
                ("Key8", "ref|out"),
                ("Key9", "ref|out"),
                ("Key10", "ref|out"),
                ("Unknown2", "ref|string"),
                ("Flag1", "bool"),
                ("OpenSound", "ref|out", {"key": "SoundEffects.dat"}),
                ("CloseSound", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "EclipseMods.dat": TableSpec(
            layout=(
                ("Key", "ref|string", {"unique": True}),
                ("SpawnWeight_TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("SpawnWeight_Values", "ref|list|int"),
                ("ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("IsPrefix", "bool"),
            )
        ),
        "EffectDrivenSkill.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Animation", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Data0", "ref|list|byte"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Data1", "ref|list|byte"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag3", "bool"),
                ("Unknown8", "int"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Flag8", "bool"),
                ("Unknown11", "int"),
                ("Flag9", "bool"),
                ("Flag10", "bool"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
            )
        ),
        "EffectivenessCostConstants.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Multiplier", "float"))
        ),
        "EinharMissions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
            )
        ),
        "EinharPackFallback.dat": TableSpec(
            layout=(
                ("Tags", "ref|out", {"key": "Tags.dat"}),
                ("MonsterPack", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
            )
        ),
        "ElderBossArenas.dat": TableSpec(
            layout=(
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat", "unique": True}),
                ("Unknown0", "int"),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "ElderGuardians.dat": TableSpec(
            layout=(("Id", "ref|string"), ("MapIcon", "ref|string"), ("Name", "ref|string"))
        ),
        "ElderMapBossOverride.dat": TableSpec(
            layout=(
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat", "unique": True}),
                ("MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("TerrainMetadata", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
            )
        ),
        "EmptyVisualSlotOverrides.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "int"),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "EndgamePlayerHideoutApplyMods.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "short"),
                ("Flag0", "bool"),
                ("MissionType", "ref|out", {"key": "AtlasMissionTypes.dat"}),
            )
        ),
        "EndgamePlayerHideoutRewards.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "short"),
                ("Key0", "ref|out"),
                ("Unknown1", "int"),
                ("Unknown2", "ref|string"),
                ("Flag0", "bool"),
                ("Rarity", "ref|out", {"key": "ClientStrings2.dat"}),
            )
        ),
        "EndlessLedgeChests.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("BaseItemTypesKeys", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("SocketColour", "ref|string"),
            )
        ),
        "EntityInfobarStyle.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("FrameLeft", "ref|string"),
                ("FrameMiddle", "ref|string"),
                ("FrameRepeat", "ref|string"),
                ("FrameRight", "ref|string"),
                ("EntityLeft", "ref|string"),
                ("EntityMiddle", "ref|string"),
                ("EntityRepeat", "ref|string"),
                ("EntityRight", "ref|string"),
                ("EntityStats", "ref|string"),
                ("EntityStatsSmall", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("LifeBar", "ref|string"),
                ("LifeBarLeft", "ref|string"),
                ("LifeBarMiddle", "ref|string"),
                ("LifeBarRepeat", "ref|string"),
                ("LifeBarRight", "ref|string"),
            )
        ),
        "EnvironmentTransitions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("OTFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ot"}),
                ("Unknown0", "int"),
                ("Environment", "ref|list|ref|out", {"key": "Environments.dat"}),
                ("Data0", "ref|list|ref|string"),
                ("Unknown1", "float"),
            )
        ),
        "Environments.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Base_ENVFile", "ref|string", {"file_path": True, "file_ext": ".env"}),
                (
                    "Corrupted_ENVFiles",
                    "ref|list|ref|string",
                    {"file_path": True, "file_ext": ".env"},
                ),
                ("QuestFlag1", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlag2", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Data0", "ref|list|int"),
                ("EnvironmentTransitionsKey", "ref|out", {"key": "EnvironmentTransitions.dat"}),
                ("PreloadGroup", "ref|out", {"key": "PreloadGroups.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "float"),
            )
        ),
        "EssenceStashTabLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("FirstSlotIndex", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("IsUpgradableEssenceSlot", "bool"),
            )
        ),
        "EssenceType.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("EssenceType", "int"),
                ("IsCorruptedEssence", "bool"),
                ("WordsKey", "ref|out", {"key": "Words.dat"}),
                ("ChanceForAdditionalEssenceStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "Essences.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Key2", "ref|out"),
                ("Key3", "ref|out"),
                ("Key4", "ref|out"),
                ("Key5", "ref|out"),
                ("Key6", "ref|out"),
                ("Key7", "ref|out"),
                ("Key8", "ref|out"),
                ("Key9", "ref|out"),
                ("Key10", "ref|out"),
                ("Display_Wand_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Bow_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Quiver_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Amulet_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Ring_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Belt_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Gloves_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Boots_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_BodyArmour_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Helmet_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Shield_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("HASH32", "uint"),
                ("DropLevel", "ref|list|int"),
                ("Monster_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("EssenceTypeKey", "ref|out", {"key": "EssenceType.dat"}),
                ("Level", "int"),
                ("Data0", "ref|list|int"),
                ("Display_Weapon_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_MeleeWeapon_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_OneHandWeapon_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_TwoHandWeapon_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_TwoHandMeleeWeapon_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Armour_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_RangedWeapon_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Helmet_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("BodyArmour_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Boots_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Gloves_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Bow_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Wand_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Staff_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("TwoHandSword_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("TwoHandAxe_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("TwoHandMace_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Claw_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Dagger_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("OneHandSword_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("OneHandThrustingSword_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("OneHandAxe_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("OneHandMace_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Sceptre_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Monster_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("ItemLevelRestriction", "int"),
                ("Belt_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Amulet_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Ring_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Jewellery_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Shield_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Display_Items_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("IsScreamingEssence", "bool"),
                ("MemoryLines", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Data1", "ref|list|int"),
                ("Level2", "ref|list|int"),
                ("Key11", "ref|out"),
                ("Flag0", "bool"),
            )
        ),
        "EvergreenAchievements.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "ExecuteGEAL.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MiscAnimated", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Flag0", "bool"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Data0", "ref|list|byte"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Flag3", "bool"),
                ("Script", "ref|string"),
                ("Flag4", "bool"),
                ("Unknown13", "int"),
                ("Flag5", "bool"),
                ("Unknown14", "int"),
                ("Unknown15", "int"),
                ("Flag6", "bool"),
                ("Unknown16", "int"),
                (
                    "MetadataIDs",
                    "ref|list|ref|string",
                    {"file_path": True, "file_ext": ".ot, .otc"},
                ),
                ("ScriptCommand", "ref|string"),
                ("Unknown17", "ref|string"),
                ("Unknown18", "ref|string"),
                ("Unknown19", "ref|string"),
                ("Unknown20", "ref|string"),
                ("Unknown21", "int"),
                ("Flag7", "bool"),
                ("Flag8", "bool"),
                ("Data1", "ref|list|byte"),
                ("Unknown22", "int"),
                ("Flag9", "bool"),
                ("Unknown23", "int"),
                ("Flag10", "bool"),
                ("Unknown24", "int"),
                ("Unknown25", "int"),
                ("Unknown26", "int"),
            )
        ),
        "ExpandingPulse.dat": TableSpec(
            layout=(
                ("IntId", "int"),
                ("StringId", "ref|string", {"unique": True}),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|float"),
                ("Animation", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
            )
        ),
        "ExpeditionAreas.dat": TableSpec(
            layout=(
                ("Area", "ref|out", {"key": "WorldAreas.dat"}),
                ("PosX", "int"),
                ("PosY", "int"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("TextAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("CompletionAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "ExpeditionBalancePerLevel.dat": TableSpec(
            layout=(
                ("Level", "int"),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
            )
        ),
        "ExpeditionCurrency.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Tier", "int"),
                ("Faction", "ref|out", {"key": "ExpeditionFactions.dat"}),
                ("LootSound", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "ExpeditionDeals.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Function", "ref|string"),
                ("Arguments", "ref|string"),
                ("TextAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Description", "ref|string"),
                ("BuyAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("DealFamily", "int"),
            )
        ),
        "ExpeditionFactions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("FactionFlag", "ref|string"),
                ("Unknown0", "int"),
                ("FactionIcon", "ref|string"),
                ("MonsterVarieties", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Progress1", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Progress2Vaal", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Progress3Final", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Tags", "ref|out", {"key": "Tags.dat"}),
            )
        ),
        "ExpeditionGwennenCraftingOptions.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Deal", "ref|out", {"key": "ExpeditionDeals.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("ItemConditions", "ref|list|ref|out", {"key": "ItemConditions.dat"}),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "ref|string"),
                ("Unknown6", "int"),
                ("Flag0", "bool"),
            )
        ),
        "ExpeditionMarkersCommon.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("AOFile", "ref|string"))
        ),
        "ExpeditionNPCs.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("NPCs", "ref|list|ref|out", {"key": "NPCs.dat"}),
                ("RerollItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Key0", "ref|out", {"key": "QuestFlags.dat"}),
                ("Faction", "ref|out", {"key": "ExpeditionFactions.dat"}),
                ("Reroll", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("AllBombsPlaced", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("BombPlacedRemnant", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("BombPlacedTreasure", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("BombPlacedMonsters", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("BombPlacedGeneric", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("EncounterComplete", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "ExpeditionRelicMods.dat": TableSpec(
            layout=(
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Categories", "ref|list|int"),
                ("DestroyAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "ExpeditionRelics.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("ItemTag", "ref|out", {"key": "Tags.dat"}),
                ("AOFile", "ref|string"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
            )
        ),
        "ExpeditionStandaloneLifeScalingPerLevel.dat": TableSpec(
            layout=(("MonsterLevel", "int"), ("Scale", "int"))
        ),
        "ExpeditionStorageLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("Unknown2", "int"),
                ("Flag0", "bool"),
                ("Currency", "ref|out", {"key": "ExpeditionCurrency.dat"}),
            )
        ),
        "ExpeditionTerrainFeatures.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ExtraFeature", "ref|out", {"key": "ExtraTerrainFeatures.dat"}),
                ("ExpeditionFaction", "ref|out", {"key": "ExpeditionFactions.dat"}),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Unknown0", "int"),
                ("Area", "ref|out", {"key": "WorldAreas.dat"}),
                ("ExpeditionAreas", "ref|list|ref|out", {"key": "ExpeditionAreas.dat"}),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("UnearthAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "ExperienceLevels.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Level", "int"), ("Experience", "uint"))
        ),
        "ExplodingStormBuffs.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BuffDefinitionsKey1", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Key0", "ref|out"),
                ("StatValues", "ref|list|int"),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Friendly_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("MiscObjectsKey", "ref|out", {"key": "MiscObjects.dat"}),
                ("MiscAnimatedKey", "ref|out", {"key": "MiscAnimated.dat"}),
                ("BuffVisualsKey", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Enemy_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("BuffDefinitionsKey2", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("IsOnlySpawningNearPlayer", "bool"),
                ("PlayerBuffTemplate", "ref|out", {"key": "BuffTemplates.dat"}),
                ("MonsterBuffTemplate", "ref|out", {"key": "BuffTemplates.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "ExtraTerrainFeatures.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ArmFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".arm"}),
                ("TdtFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".tdt"}),
                ("Flag0", "bool"),
                ("Data0", "ref|list|ref|string"),
                ("Data1", "ref|list|int"),
                ("Unknown0", "ref|generic", {"key": "ExtraTerrainFeatures.dat"}),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Flag1", "bool"),
                ("Unknown1", "int"),
            )
        ),
        "FaridunLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int")),
            virtual_fields=(VirtualField(name="Life", fields=("MoreLife",), alias=True),),
        ),
        "FaridunWishFamilies.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "FaridunWishes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Description", "ref|string"),
                ("Icon", "ref|string"),
                ("Key0", "ref|out"),
                ("Data0", "ref|list|byte"),
                ("Key1", "ref|out"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Name", "ref|string"),
                ("Key2", "ref|out"),
                ("Unknown5", "int"),
                ("Data1", "ref|list|byte"),
                ("Unknown6", "int"),
            )
        ),
        "FishingHookTypes.dat": TableSpec(
            layout=(("Index", "int", {"unique": True}), ("Name", "ref|string"))
        ),
        "FishingLureTypes.dat": TableSpec(
            layout=(("Index", "int", {"unique": True}), ("Name", "ref|string"))
        ),
        "FixedHideoutDoodadTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("HideoutDoodadsKeys", "ref|list|ref|out", {"key": "HideoutDoodads.dat"}),
                ("BaseTypeHideoutDoodadsKey", "ref|out", {"key": "HideoutDoodads.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("UnlockQuest", "ref|out", {"key": "Quest.dat"}),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("Flag1", "bool"),
            )
        ),
        "FixedMissions.dat": TableSpec(
            layout=(
                ("Key0", "ref|out", {"key": "QuestAchievements.dat"}),
                ("Key1", "ref|out"),
                ("Data0", "ref|list|int"),
                ("Key2", "ref|out"),
                ("Key3", "ref|out"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "FlaskStashBaseTypeOrdering.dat": TableSpec(
            layout=(("Flask", "ref|out", {"key": "Flasks.dat", "unique": True}), ("Order", "int"))
        ),
        "Flasks.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Name", "ref|string"),
                ("Type", "int"),
                ("LifePerUse", "int"),
                ("ManaPerUse", "int"),
                ("RecoveryTime", "int", {"description": "in 1/10 s"}),
                ("BuffDefinitionsKey", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("BuffStatValues", "ref|list|int"),
                ("RecoveryTime2", "int"),
                ("BuffStatValues2", "ref|list|int"),
            )
        ),
        "FlavourText.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Text", "ref|string"),
            )
        ),
        "Footprints.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Active_AOFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Idle_AOFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Data0", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Data1", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown0", "int"),
                ("MiscObject", "ref|out", {"key": "MiscObjects.dat"}),
            )
        ),
        "FootstepAudio.dat": TableSpec(layout=(("Id", "ref|string"), ("Index", "int"))),
        "FragmentStashTabLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("FirstSlotIndex", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("Flag0", "bool"),
                ("Tab", "int"),
                ("SlotSize", "int"),
                ("HideIfEmpty", "bool"),
                ("Subtab", "int"),
                ("StoredItems", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag1", "bool"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "int"),
                ("Flag2", "bool"),
            )
        ),
        "GameConstants.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Value", "int"), ("Divisor", "int"))
        ),
        "GameLogos.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("LogoIntl", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("LogoTW", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("AnimatedLogoIntl", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("AnimatedLogoTW", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
            )
        ),
        "GameObjectTasks.dat": TableSpec(layout=(("Id", "ref|string"), ("HASH16", "int"))),
        "GameObjectTasksFromStats.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("GameObjectTask", "ref|out", {"key": "GameObjectTasks.dat"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "GameStats.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Id2", "ref|string"))
        ),
        "GamepadButton.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("XInput", "ref|string"),
                ("Generic", "ref|string"),
                ("DualShock", "ref|string"),
                ("SteamInput", "ref|string"),
                ("DualSense", "ref|string"),
            )
        ),
        "GamepadButtonCombination.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Button1", "ref|out", {"key": "GamepadButton.dat"}),
                ("Button2", "ref|out", {"key": "GamepadButton.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "GamepadThumbstick.dat": TableSpec(
            layout=(("Unknown0", "ref|string", {"unique": True}), ("Unknown1", "ref|string"))
        ),
        "GamepadType.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Console", "ref|string"), ("ImageFile", "ref|string"))
        ),
        "GemEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("GrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
                ("GrantedEffectHardmode", "ref|out", {"key": "GrantedEffects.dat"}),
                ("GrantedEffect2", "ref|out", {"key": "GrantedEffects.dat"}),
                ("GrantedEffect2Hardmode", "ref|out", {"key": "GrantedEffects.dat"}),
                ("SupportText", "ref|string"),
                ("SupportName", "ref|string"),
                ("GemTags", "ref|list|ref|out", {"key": "GemTags.dat"}),
                ("Consumed_ModsKey", "ref|out", {"key": "Mods.dat"}),
                (
                    "ItemColor",
                    "int",
                    {
                        "enum": "GEM_STYLES",
                        "description": "Used by gem icon shader https://gist.github.com/zao/08878df57aba605e5fa1e6373f2dce02",
                    },
                ),
            )
        ),
        "GemTags.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Tag", "ref|string"),
                ("Stat1", "ref|out", {"key": "Stats.dat"}),
                ("Stat2", "ref|out", {"key": "Stats.dat"}),
                ("Stat3", "ref|out", {"key": "Stats.dat"}),
                ("Stat4", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "GenericBuffAuras.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}),)),
        "GenericLeagueRewardTypeVisuals.dat": TableSpec(
            layout=(
                ("Type", "ref|out", {"key": "GenericLeagueRewardTypes.dat"}),
                ("MapIcon", "ref|out", {"key": "MinimapIcons.dat"}),
                ("Animation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "float"),
                ("Icon", "ref|string"),
                ("Name", "ref|string"),
            )
        ),
        "GenericLeagueRewardTypes.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "GeometryAttack.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Animation", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("HitEffect", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Flag0", "bool"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Data0", "ref|list|byte"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Unknown14", "int"),
                ("Unknown15", "int"),
                ("Flag5", "bool"),
                ("Unknown16", "int"),
                ("Flag6", "bool"),
                ("BuffDefinition", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("BuffValues", "ref|list|int"),
                ("Unknown17", "int"),
                ("Flag7", "bool"),
                ("Flag8", "bool"),
                ("BuffVisual", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Flag9", "bool"),
                ("Data1", "ref|list|int"),
                ("Flag10", "bool"),
                ("Flag11", "bool"),
                ("GeometryChannel", "ref|out", {"key": "GeometryChannel.dat"}),
                ("Flag12", "bool"),
                ("Flag13", "bool"),
                ("Data2", "ref|list|byte"),
                ("Flag14", "bool"),
                ("Flag15", "bool"),
                ("Flag16", "bool"),
                ("Flag17", "bool"),
                ("Unknown18", "int"),
                ("Flag18", "bool"),
                ("Flag19", "bool"),
                ("Unknown19", "int"),
                ("Unknown20", "int"),
                ("Unknown21", "int"),
                ("Flag20", "bool"),
                ("ExecuteGeal", "ref|out", {"key": "ExecuteGEAL.dat"}),
                ("GroundEffect", "ref|out", {"key": "GroundEffectTypes.dat"}),
                ("MonsterVariety", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "GeometryChannel.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AnimationStart", "ref|out", {"key": "Animation.dat"}),
                ("AnimationEnd", "ref|out", {"key": "Animation.dat"}),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("MiscAnimated2", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Key0", "ref|out"),
                ("EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "GeometryProjectiles.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Projectile", "ref|out", {"key": "Projectiles.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Flag1", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Flag2", "bool"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Flag3", "bool"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag4", "bool"),
                ("Unknown8", "int"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("GeometryChannel", "ref|out", {"key": "GeometryChannel.dat"}),
                ("Flag7", "bool"),
                ("Key0", "ref|out"),
                ("Unknown9", "int"),
                ("Unknown10", "ref|string"),
                ("Unknown11", "ref|string"),
            )
        ),
        "GeometryTrigger.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("GrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
                ("Animation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
                ("Flag0", "bool"),
                ("Unknown15", "int"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown16", "float"),
                ("Unknown17", "int"),
                ("Unknown18", "int"),
                ("GroundMarker", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown19", "int"),
                ("Flag3", "bool"),
                ("Unknown20", "int"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Unknown21", "int"),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Flag8", "bool"),
                ("Flag9", "bool"),
                ("Unknown22", "int"),
                ("Unknown23", "int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Unknown24", "int"),
                ("Unknown25", "float"),
                ("Unknown26", "int"),
                ("Flag10", "bool"),
                ("Unknown27", "int"),
                ("Unknown28", "int"),
                ("Unknown29", "int"),
            )
        ),
        "GhostItems.dat": TableSpec(
            layout=(
                ("Height", "int"),
                ("Width", "int"),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "GiftWrapArtVariations.dat": TableSpec(
            layout=(
                ("Width", "int"),
                ("Height", "int"),
                ("Unknown0", "int"),
                ("Item", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
            )
        ),
        "GlobalAudioConfig.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Value", "int"), ("Flag0", "bool"))
        ),
        "GoldActScaling.dat": TableSpec(
            layout=(
                ("Act", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "GoldBaseTypePrices.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Cost", "int"),
                ("Unknown0", "float"),
                ("Flag0", "bool"),
            )
        ),
        "GoldConstants.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Unknown0", "int"))
        ),
        "GoldPriceFromItemLevel.dat": TableSpec(
            layout=(("ItemLevel", "int"), ("Unknown0", "int"), ("Unknown1", "int"))
        ),
        "GoldPriceMultiFromTag.dat": TableSpec(
            layout=(
                ("Tag", "ref|out", {"key": "Tags.dat", "unique": True}),
                ("Multiplier", "float"),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Flag1", "bool"),
            )
        ),
        "Grandmasters.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("GMFile", "ref|string", {"file_path": True, "file_ext": ".gm"}),
                ("AISFile", "ref|string", {"file_path": True, "file_ext": ".ais"}),
                ("ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("CharacterLevel", "int"),
                ("Flag0", "bool"),
            )
        ),
        "GrantedEffectQualityStats.dat": TableSpec(
            layout=(
                ("GrantedEffectsKey", "ref|out", {"key": "GrantedEffects.dat"}),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsValuesPermille", "ref|list|int"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
            )
        ),
        "GrantedEffectStatSets.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ImplicitStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("ConstantStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("ConstantStatsValues", "ref|list|int"),
                ("BaseEffectiveness", "float"),
                ("Unknown0", "float"),
                ("IncrementalEffectiveness", "float"),
            )
        ),
        "GrantedEffectStatSetsPerLevel.dat": TableSpec(
            layout=(
                ("StatSet", "ref|out", {"key": "GrantedEffectStatSets.dat"}),
                ("GemLevel", "int"),
                ("PlayerLevelReq", "float"),
                ("SpellCritChance", "int"),
                ("AttackCritChance", "int"),
                ("BaseMultiplier", "int"),
                ("DamageEffectiveness", "int"),
                ("BaseResolvedValues", "ref|list|int"),
                ("AdditionalStatsValues", "ref|list|int"),
                ("GrantedEffects", "ref|list|ref|out", {"key": "GrantedEffects.dat"}),
                ("AdditionalFlags", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("FloatStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                (
                    "InterpolationBases",
                    "ref|list|ref|out",
                    {"key": "EffectivenessCostConstants.dat"},
                ),
                ("AdditionalStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatInterpolations", "ref|list|int"),
                ("FloatStatsValues", "ref|list|float"),
            )
        ),
        "GrantedEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("IsSupport", "bool"),
                (
                    "AllowedActiveSkillTypes",
                    "ref|list|ref|out",
                    {
                        "key": "ActiveSkillType.dat",
                        "description": "This support gem only supports active skills with at least one of these types",
                    },
                ),
                ("SupportGemLetter", "ref|string"),
                ("Attribute", "int", {"enum": "ATTRIBUTES"}),
                (
                    "AddedActiveSkillTypes",
                    "ref|list|ref|out",
                    {
                        "key": "ActiveSkillType.dat",
                        "description": "This support gem adds these types to supported active skills",
                    },
                ),
                (
                    "ExcludedActiveSkillTypes",
                    "ref|list|ref|out",
                    {
                        "key": "ActiveSkillType.dat",
                        "description": "This support gem does not support active skills with one of these types",
                    },
                ),
                (
                    "SupportsGemsOnly",
                    "bool",
                    {
                        "description": "This support gem only supports active skills that come from gem items"
                    },
                ),
                ("HASH32", "uint"),
                ("Data0", "ref|list|int"),
                ("CannotBeSupported", "bool"),
                ("LifeLeechBehaviourCategory", "int"),
                ("CastTime", "int"),
                ("ActiveSkill", "ref|out", {"key": "ActiveSkills.dat"}),
                ("IgnoreMinionTypes", "bool"),
                ("CooldownNotRecoverDuringActive", "bool"),
                ("AddedMinionActiveSkillTypes", "ref|list|ref|out", {"key": "ActiveSkillType.dat"}),
                ("Animation", "ref|out", {"key": "Animation.dat"}),
                ("MultiPartAchievement", "ref|out", {"key": "MultiPartAchievements.dat"}),
                ("Flag0", "bool"),
                ("SupportWeaponRestrictions", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("RegularVariant", "ref|generic", {"key": "GrantedEffects.dat"}),
                (
                    "SkillID",
                    "int",
                    {"description": "Used as the ID for tables like GeometryAttack"},
                ),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag1", "bool"),
                ("StatSet1", "ref|out", {"key": "GrantedEffectStatSets.dat"}),
                ("StatSet2", "ref|list|ref|out", {"key": "GrantedEffectStatSets.dat"}),
                ("SupportName", "ref|string"),
                ("SupportDescription", "ref|string"),
                ("SupportIcon", "ref|string"),
            ),
            virtual_fields=(VirtualField(name="StatSet", fields=("StatSet1",), alias=True),),
        ),
        "GrantedEffectsPerLevel.dat": TableSpec(
            layout=(
                ("GrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
                ("Level", "int"),
                ("PlayerLevelReq", "float"),
                ("CostMultiplier", "int"),
                ("StoredUses", "int"),
                ("Cooldown", "int"),
                ("CooldownBypassType", "int"),
                ("VaalSouls", "int"),
                ("VaalStoredUses", "int"),
                ("CooldownGroup", "int"),
                ("PvPDamageMultiplier", "int"),
                ("SoulGainPreventionDuration", "int"),
                ("AttackSpeedMultiplier", "int"),
                ("Unknown0", "int"),
                ("CostAmounts", "ref|list|int"),
                ("CostTypes", "ref|list|ref|out", {"key": "CostTypes.dat"}),
                ("ManaReservationFlat", "int"),
                ("ManaReservationPercent", "int"),
                ("LifeReservationFlat", "int"),
                ("LifeReservationPercent", "int"),
                ("AttackTime", "int"),
            )
        ),
        "GraphicalItemExchange.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BackgroundArt", "ref|string"),
                ("Red", "int"),
                ("Green", "int"),
                ("Blue", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("ButtonLabel", "ref|out", {"key": "ClientStrings2.dat"}),
                ("Key0", "ref|out"),
                ("Unknown3", "int"),
                ("Flag0", "bool"),
            )
        ),
        "GraphicalItemExchangeSlot.dat": TableSpec(
            layout=(
                ("Item", "ref|out", {"key": "GraphicalItemExchange.dat"}),
                ("Unknown0", "int"),
                ("Inventory", "ref|out", {"key": "Inventories.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("ItemCondition", "ref|list|ref|out", {"key": "ItemConditions.dat"}),
                ("GlowArt", "ref|string"),
                ("Unknown8", "int"),
                ("Unknown9", "ref|string"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "GraphicalItemReceptacle.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BackgroundArt", "ref|string"),
                ("HoverMessage", "ref|out", {"key": "ClientStrings.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown0", "ref|string"),
                ("ErrorMessage", "ref|out", {"key": "ClientStrings.dat"}),
                ("Script", "ref|string"),
                ("Flag2", "bool"),
                ("AreaName", "ref|out", {"key": "ClientStrings2.dat"}),
                ("Icon", "ref|string"),
                ("Description", "ref|out", {"key": "ClientStrings.dat"}),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Flag3", "bool"),
                ("SoundEffect1", "ref|out", {"key": "SoundEffects.dat"}),
                ("SoundEffect2", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "GroundEffectTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "float"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("BuffDefinition1", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("BuffDefinition2", "ref|out", {"key": "BuffDefinitions.dat"}),
            )
        ),
        "GroundEffects.dat": TableSpec(
            layout=(
                ("GroundEffectTypesKey", "ref|out", {"key": "GroundEffectTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("BuffVisual1", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Unknown2", "float"),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("AOFile", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Data1", "ref|list|ref|string"),
                ("EndEffect", "ref|string"),
                ("BuffVisual2", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("MiscObject1", "ref|out", {"key": "MiscObjects.dat"}),
                ("MiscObject2", "ref|out", {"key": "MiscObjects.dat"}),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("BuffVisual3", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Key2", "ref|out"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
            )
        ),
        "Harbingers.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Unknown1", "int"),
            )
        ),
        "HardModeExtraContentChances.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SingleSpawnChance", "int"),
                ("DoubleSpawnChance", "int"),
                ("TripleSpawnChance", "int"),
                ("NoSpawnChance", "int"),
                ("Leagues", "ref|list|ref|out", {"key": "CoreLeagues.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "HardModeExtraContentChancesPerMapTier.dat": TableSpec(
            layout=(
                ("Tier", "int"),
                (
                    "ContentChance",
                    "ref|out",
                    {"key": "HardModeExtraContentChances.dat", "unique": True},
                ),
            )
        ),
        "HarvestCraftCostScalingByBasetype.dat": TableSpec(
            layout=(
                ("Craft", "ref|out", {"key": "HarvestCraftOptions.dat"}),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Scale", "int"),
            )
        ),
        "HarvestCraftFilters.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BaseItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Name", "ref|string"),
            )
        ),
        "HarvestCraftOptionIcons.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
            )
        ),
        "HarvestCraftOptions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("Tier", "ref|out", {"key": "HarvestCraftTiers.dat"}),
                ("Command", "ref|string"),
                ("Parameters", "ref|string"),
                ("MirageAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("HASH16", "ushort"),
                ("Description", "ref|string"),
                ("IsEnchant", "bool"),
                ("LifeforceTypes", "ref|list|int", {"enum": "LIFEFORCE_TYPES"}),
                ("LifeforceCosts", "ref|list|int"),
                ("IsProportionalToStackSize", "bool"),
                ("NecropolisAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("GameMode", "int", {"enum": "GAME_MODES"}),
            ),
            virtual_fields=(
                VirtualField(name="HarvestCraftTiersKey", fields=("Tier",), alias=True),
                VirtualField(
                    name="Lifeforce", fields=("LifeforceTypes", "LifeforceCosts"), zip=True
                ),
            ),
        ),
        "HarvestCraftTiers.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("FrameImage", "ref|string"),
                ("FrameHighlight", "ref|string"),
            )
        ),
        "HarvestInfrastructure.dat": TableSpec(
            layout=(
                ("Object", "ref|string"),
                ("Unknown0", "int"),
                ("ClientStringsKey", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "HarvestLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int")),
            virtual_fields=(VirtualField(name="Life", fields=("MoreLife",), alias=True),),
        ),
        "HarvestPerLevelValues.dat": TableSpec(
            layout=(
                ("Level", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
            )
        ),
        "HarvestSeedItems.dat": TableSpec(
            layout=(("Id", "int"), ("BaseItem", "ref|out", {"key": "BaseItemTypes.dat"}))
        ),
        "HarvestSeeds.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Monster", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Tier", "int"),
                ("Data0", "ref|list|int"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("SeedAnimation", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown0", "float"),
                ("HatchAnimation", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("SeedType", "int"),
                ("Flag0", "bool"),
            )
        ),
        "HeistAreaFormationLayout.dat": TableSpec(
            layout=(
                ("HeistAreasKey", "ref|out", {"key": "HeistAreas.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Flag0", "bool"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
            )
        ),
        "HeistAreas.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown0", "int"),
                ("EnvironmentsKey1", "ref|out", {"key": "Environments.dat"}),
                ("EnvironmentsKey2", "ref|out", {"key": "Environments.dat"}),
                ("HeistJobsKeys", "ref|list|ref|out", {"key": "HeistJobs.dat"}),
                ("Contract_BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Blueprint_BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("DGRFile", "ref|string", {"file_path": True, "file_ext": ".dgr"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Blueprint_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Achievements1", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Achievements2", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Reward", "ref|out", {"key": "ClientStrings.dat"}),
                ("Achievements3", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("RewardHardmode", "ref|out", {"key": "ClientStrings.dat"}),
            ),
            virtual_fields=(VirtualField(name="ClientStringsKey", fields=("Reward",), alias=True),),
        ),
        "HeistBalancePerLevel.dat": TableSpec(
            layout=(
                ("Level", "int"),
                ("Unknown0", "float"),
                ("Unknown1", "float"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "float"),
                ("Unknown5", "float"),
                ("HeistValueScalingKey1", "ref|out", {"key": "HeistValueScaling.dat"}),
                ("HeistValueScalingKey2", "ref|out", {"key": "HeistValueScaling.dat"}),
                ("HeistValueScalingKey3", "ref|out", {"key": "HeistValueScaling.dat"}),
                ("HeistValueScalingKey4", "ref|out", {"key": "HeistValueScaling.dat"}),
                ("HeistValueScalingKey5", "ref|out", {"key": "HeistValueScaling.dat"}),
                ("Unknown6", "float"),
                ("Unknown7", "float"),
                ("Unknown8", "float"),
                ("Unknown9", "float"),
                ("HeistValueScalingKey6", "ref|out", {"key": "HeistValueScaling.dat"}),
                ("HeistValueScalingKey7", "ref|out", {"key": "HeistValueScaling.dat"}),
                ("Unknown10", "float"),
                ("Unknown11", "float"),
                ("Unknown12", "int"),
            )
        ),
        "HeistChestRewardTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Art", "ref|string"),
                ("RewardTypeName", "ref|string"),
                ("Keys0", "ref|list|ref|out"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Weight", "int"),
                ("RewardRoomName2", "ref|string"),
                ("HeistJobsKey", "ref|list|ref|out", {"key": "HeistJobs.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "HeistChests.dat": TableSpec(
            layout=(
                ("ChestsKey", "ref|out", {"key": "Chests.dat"}),
                ("Weight", "int"),
                ("HeistAreasKey", "ref|list|ref|out", {"key": "HeistAreas.dat"}),
                ("HeistChestTypesKey", "int"),
            )
        ),
        "HeistChokepointFormation.dat": TableSpec(
            layout=(
                ("Key0", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("Keys0", "ref|list|ref|out", {"key": "GrantedEffects.dat"}),
                ("Key1", "ref|out", {"key": "GrantedEffects.dat"}),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
            )
        ),
        "HeistConstants.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Value", "float"))
        ),
        "HeistContracts.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("HeistAreasKey", "ref|out", {"key": "HeistAreas.dat"}),
                ("AreaLevel", "int"),
            )
        ),
        "HeistDoodadNPCs.dat": TableSpec(
            layout=(
                ("NPCsKey", "ref|out", {"key": "NPCs.dat"}),
                ("QuestFlag1", "ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlag2", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Stance", "ref|string"),
                ("BetrayalTargetsKey", "ref|out", {"key": "BetrayalTargets.dat"}),
            )
        ),
        "HeistDoors.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "ref|string"),
                ("HeistJobsKey1", "ref|out", {"key": "HeistJobs.dat"}),
                ("HeistJobsKey2", "ref|out", {"key": "HeistJobs.dat"}),
                ("Unknown1", "ref|string"),
                ("Data0", "ref|list|ref|string"),
                ("Data1", "ref|list|ref|string"),
                ("Unknown2", "int"),
                ("HeistAreasKey", "ref|out", {"key": "HeistAreas.dat"}),
            )
        ),
        "HeistEquipment.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("RequiredJob_HeistJobsKey", "ref|out", {"key": "HeistJobs.dat"}),
                ("RequiredLevel", "int"),
            )
        ),
        "HeistGeneration.dat": TableSpec(
            layout=(
                ("Level", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
                ("Unknown15", "int"),
                ("Unknown16", "int"),
                ("Unknown17", "int"),
                ("Unknown18", "int"),
                ("Unknown19", "int"),
            )
        ),
        "HeistIntroAreas.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HeistAreasKey", "ref|out", {"key": "HeistAreas.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("DGRFile", "ref|string", {"file_path": True, "file_ext": ".dgr"}),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Flag0", "bool"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
            )
        ),
        "HeistJobs.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("RequiredSkillIcon", "ref|string"),
                ("SkillIcon", "ref|string"),
                ("Unknown0", "float"),
                ("Unknown1", "int"),
                ("MapIcon", "ref|string"),
                ("Level_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Alert_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Alarm_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Cost_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("ExperienceGain_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("ConsoleBlueprintLegend", "ref|string"),
                ("Description", "ref|string"),
            )
        ),
        "HeistJobsExperiencePerLevel.dat": TableSpec(
            layout=(
                ("HeistJobsKey", "ref|out", {"key": "HeistJobs.dat"}),
                ("Tier", "int"),
                ("Experience", "int"),
                ("MinLevel", "int"),
                ("AchievementItemsKey", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "HeistLockType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HeistJobsKey", "ref|out", {"key": "HeistJobs.dat"}),
                ("SkillIcon", "ref|string"),
            )
        ),
        "HeistNPCAuras.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("GrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
            ),
            virtual_fields=(VirtualField(name="StatsKey", fields=("Stat",), alias=True),),
        ),
        "HeistNPCBlueprintTypes.dat": TableSpec(
            layout=(("NPCsKey", "ref|out", {"key": "NPCs.dat"}), ("Unknown0", "int"))
        ),
        "HeistNPCDialogue.dat": TableSpec(
            layout=(
                ("DialogueEventKey", "ref|out", {"key": "DialogueEvent.dat"}),
                ("HeistNPCsKey", "ref|out", {"key": "HeistNPCs.dat"}),
                ("AudioNormal", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("AudioLoud", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "HeistNPCStats.dat": TableSpec(
            layout=(
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "HeistNPCs.dat": TableSpec(
            layout=(
                ("NPCsKey", "ref|out", {"key": "NPCs.dat", "unique": True}),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("SkillLevel_HeistJobsKeys", "ref|list|ref|out", {"key": "HeistJobs.dat"}),
                ("PortraitFile", "ref|string"),
                ("HeistNPCStatsKeys", "ref|list|ref|out", {"key": "HeistNPCStats.dat"}),
                ("StatValues", "ref|list|float"),
                ("Unknown0", "float"),
                ("SkillLevel_Values", "ref|list|int"),
                ("Name", "ref|string"),
                ("SilhouetteFile", "ref|string"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("HeistNPCsKey", "ref|generic", {"key": "HeistNPCs.dat"}),
                ("StatValues2", "ref|list|float"),
                ("Ally_NPCsKey", "ref|out", {"key": "NPCs.dat"}),
                ("ActiveNPCIcon", "ref|string"),
                ("HeistJobsKey", "ref|out", {"key": "HeistJobs.dat"}),
                ("Equip_AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Inventory", "ref|out", {"key": "Inventories.dat"}),
            )
        ),
        "HeistObjectiveValueDescriptions.dat": TableSpec(
            layout=(
                ("Tier", "int", {"unique": True}),
                ("ValueMultiLessThan", "float"),
                ("Description", "ref|string"),
            )
        ),
        "HeistObjectives.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("ValueMulti", "float"),
                ("Client", "ref|string"),
            )
        ),
        "HeistPatrolPacks.dat": TableSpec(
            layout=(
                ("MonsterPacksKey", "ref|out", {"key": "MonsterPacks.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Flag0", "bool"),
            )
        ),
        "HeistQuestContracts.dat": TableSpec(
            layout=(
                ("HeistContractsKey", "ref|out", {"key": "HeistContracts.dat", "unique": True}),
                ("HeistObjectivesKey", "ref|out", {"key": "HeistObjectives.dat"}),
                ("HeistNPCsKey", "ref|list|ref|out", {"key": "HeistNPCs.dat"}),
                ("HeistJobsKey", "ref|out", {"key": "HeistJobs.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("JobLevel", "int"),
                ("Flag0", "bool"),
                ("HeistRoomsKey1", "ref|out", {"key": "HeistRooms.dat"}),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("HaveObjective", "ref|out", {"key": "QuestFlags.dat"}),
                ("Flag5", "bool"),
                ("QuestActive", "ref|out", {"key": "QuestFlags.dat"}),
                ("HaveQuest", "ref|out", {"key": "QuestFlags.dat"}),
                ("HaveObjective2", "ref|out", {"key": "QuestFlags.dat"}),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Objective", "ref|string"),
                ("Flag8", "bool"),
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag9", "bool"),
                ("HeistIntroAreasKey", "ref|out", {"key": "HeistIntroAreas.dat"}),
                ("Unknown4", "int"),
                ("HeistRoomsKey2", "ref|out", {"key": "HeistRooms.dat"}),
                ("Unknown5", "ref|string"),
            )
        ),
        "HeistRevealingNPCs.dat": TableSpec(
            layout=(
                ("NPCsKey", "ref|out", {"key": "NPCs.dat"}),
                ("PortraitFile", "ref|string"),
                ("NPCAudioKey", "ref|list|ref|out", {"key": "NPCAudio.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "HeistRooms.dat": TableSpec(
            layout=(
                ("HeistAreasKey", "ref|out", {"key": "HeistAreas.dat"}),
                ("Id", "int"),
                ("ARMFile", "ref|string", {"file_path": True, "file_ext": ".arm"}),
                ("HeistJobsKey1", "ref|out", {"key": "HeistJobs.dat"}),
                ("HeistJobsKey2", "ref|out", {"key": "HeistJobs.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "float"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "HeistStorageLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag0", "bool"),
                ("ButtonFile", "ref|string"),
                ("SlotSize", "int"),
                ("HeistJobsKey", "ref|out", {"key": "HeistJobs.dat"}),
                ("Width", "int"),
                ("Height", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
            )
        ),
        "HeistValueScaling.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "float"),
                ("Unknown1", "float"),
            )
        ),
        "HellscapeAOReplacements.dat": TableSpec(
            layout=(
                ("Original", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("HASH32", "uint"),
                ("Replacement", "ref|string", {"file_path": True, "file_ext": ".ao"}),
            )
        ),
        "HellscapeAreaPacks.dat": TableSpec(
            layout=(
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("MonsterPacks", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "HellscapeExperienceLevels.dat": TableSpec(
            layout=(("Level", "int"), ("Experience", "int"))
        ),
        "HellscapeFactions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Key0", "ref|out", {"key": "Environments.dat"}),
                ("Key1", "ref|out", {"key": "Environments.dat"}),
                ("Keys0", "ref|list|ref|out", {"key": "Environments.dat"}),
                ("Unknown0", "int"),
                ("Keys1", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown1", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Boss", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "HellscapeImmuneMonsters.dat": TableSpec(
            layout=(("Monster", "ref|out", {"key": "MonsterVarieties.dat"}),)
        ),
        "HellscapeItemModificationTiers.dat": TableSpec(
            layout=(("Tier", "int"), ("IsMap", "bool"), ("Unknown0", "int"), ("MinItemLvl", "int"))
        ),
        "HellscapeLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int")),
            virtual_fields=(
                VirtualField(name="AreaLevel", fields=("Level",), alias=True),
                VirtualField(name="Scale", fields=("MoreLife",), alias=True),
            ),
        ),
        "HellscapeModificationInventoryLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Column", "int"),
                ("Row", "int"),
                ("IsMapSlot", "bool"),
                ("Unknown0", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("StatValue", "int"),
                ("UnlockedWith", "ref|out", {"key": "HellscapePassives.dat"}),
                ("Quest", "ref|out", {"key": "Quest.dat"}),
            )
        ),
        "HellscapeMods.dat": TableSpec(
            layout=(
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("TiersWhitelist", "ref|list|int"),
                ("TransformAchievement", "ref|out", {"key": "AchievementItems.dat"}),
                ("ModFamilies", "ref|list|ref|out", {"key": "ModFamily.dat"}),
            )
        ),
        "HellscapeMonsterPacks.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterPack", "ref|out", {"key": "MonsterPacks.dat"}),
                ("Faction", "ref|out", {"key": "HellscapeFactions.dat"}),
                ("IsDonutPack", "bool"),
                ("IsElite", "bool"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
            )
        ),
        "HellscapePassiveTree.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AllocationsRequired", "int"),
                ("Passives", "ref|list|ref|out", {"key": "HellscapePassives.dat"}),
            )
        ),
        "HellscapePassives.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsValues", "ref|list|int"),
                ("Points", "int"),
                ("HASH16", "int"),
                ("Icon", "ref|string"),
                ("IconMaxed", "ref|string"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown0", "int"),
                ("Quest", "ref|out", {"key": "Quest.dat"}),
            )
        ),
        "HideoutCraftingBenchDoodads.dat": TableSpec(
            layout=(
                ("CraftingBench", "ref|out", {"key": "HideoutDoodads.dat", "unique": True}),
                (
                    "InterfaceVisuals",
                    "ref|out",
                    {"key": "HideoutCraftingBenchInterfaceVisuals.dat"},
                ),
            )
        ),
        "HideoutCraftingBenchInterfaceVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
            )
        ),
        "HideoutDoodadCategory.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Name", "ref|string"))
        ),
        "HideoutDoodadTags.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Name", "ref|string"),
            )
        ),
        "HideoutDoodads.dat": TableSpec(
            layout=(
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                (
                    "Variation_AOFiles",
                    "ref|list|ref|string",
                    {"file_path": True, "file_ext": ".ao"},
                ),
                ("IsNonMasterDoodad", "bool"),
                ("InheritsFrom", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("Flag0", "bool"),
                ("IsCraftingBench", "bool"),
                ("Tags", "ref|list|ref|out", {"key": "HideoutDoodadTags.dat"}),
                ("Flag1", "bool"),
                ("Hideout", "ref|out", {"key": "Hideouts.dat"}),
                ("Category", "ref|out", {"key": "HideoutDoodadCategory.dat"}),
                ("Unknown0", "int"),
                ("Flag2", "bool"),
                ("AchievementReward", "ref|out", {"key": "AchievementSetRewards.dat"}),
                ("Flag3", "bool"),
                ("HideoutSpecial", "ref|out", {"key": "Hideouts.dat"}),
                ("HideoutItems", "ref|list|ref|generic", {"key": "HideoutDoodads.dat"}),
                ("HideoutItemLink", "ref|generic", {"key": "HideoutDoodads.dat"}),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
            )
        ),
        "HideoutNPCs.dat": TableSpec(
            layout=(
                ("Hideout_NPCsKey", "ref|out", {"key": "NPCs.dat"}),
                ("Regular_NPCsKeys", "ref|list|ref|out", {"key": "NPCs.dat"}),
                ("HideoutDoodadsKey", "ref|out", {"key": "HideoutDoodads.dat"}),
                ("NPCMasterKey", "int"),
                ("Key0", "ref|out"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("Quest", "ref|out", {"key": "Quest.dat"}),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("Ruleset", "ref|out", {"key": "Rulesets.dat"}),
                ("Flag1", "bool"),
            )
        ),
        "HideoutRarity.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Text", "ref|string"))
        ),
        "HideoutStashDoodads.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "HideoutDoodads.dat", "unique": True}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
            )
        ),
        "HideoutWaypointDoodads.dat": TableSpec(
            layout=(
                ("Waypoint", "ref|out", {"key": "HideoutDoodads.dat", "unique": True}),
                ("Script1", "ref|string"),
                ("Script2", "ref|string"),
            )
        ),
        "Hideouts.dat": TableSpec(
            layout=(
                ("HideoutArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("HASH16", "ushort"),
                ("HideoutFile", "ref|string", {"file_path": True, "file_ext": ".hideout"}),
                ("SpawnAreas", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("ClaimSideArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("HideoutImage", "ref|string"),
                ("IsEnabled", "bool"),
                ("Weight", "int"),
                ("Rarity", "ref|out", {"key": "HideoutRarity.dat"}),
                ("NotActsArea", "bool"),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("UnlockMtx", "ref|out", {"key": "MtxTypes.dat"}),
                ("ErrorMessage", "ref|string"),
            )
        ),
        "HudEnergyShieldVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
                ("Unknown5", "ref|string"),
                ("Unknown6", "ref|string"),
                ("Unknown7", "ref|string"),
                ("Flag0", "bool"),
            )
        ),
        "HudLifeVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
                ("Unknown5", "ref|string"),
                ("Unknown6", "ref|string"),
                ("Unknown7", "ref|string"),
                ("Unknown8", "ref|string"),
                ("Unknown9", "ref|string"),
                ("Unknown10", "ref|string"),
                ("Unknown11", "int"),
                ("Unknown12", "ref|string"),
            )
        ),
        "HudManaVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("OrbContent", "ref|string"),
                ("OrbTrim", "ref|string"),
                ("HUDContent", "ref|string"),
                ("HUDTrim", "ref|string"),
                ("FlaskContent", "ref|string"),
                ("Unknown0", "int"),
            )
        ),
        "HudVisualsFromStat.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("LifeVisual", "ref|out", {"key": "HudLifeVisuals.dat"}),
                ("EnergyShieldVisual", "ref|out", {"key": "HudEnergyShieldVisuals.dat"}),
                ("DivinationVisual", "ref|out", {"key": "DivinationWindowVisuals.dat"}),
                ("TradeVisual", "ref|out", {"key": "TradeWindowVisuals.dat"}),
                ("ManaVisual", "ref|out", {"key": "HudManaVisuals.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "ImpactSoundData.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                (
                    "Sound",
                    "ref|string",
                    {
                        "description": "Located in Audio/SoundEffects. Format has SG removed and $(#) replaced with the number"
                    },
                ),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "Incubators.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Unknown0", "int"),
                ("Description", "ref|string"),
                ("HASH16", "int"),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "IncursionArchitect.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("MinLevel", "int"),
            )
        ),
        "IncursionBrackets.dat": TableSpec(
            layout=(
                ("MinLevel", "int"),
                ("Incursion_WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Template_WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Data0", "ref|list|float"),
                ("Unknown0", "float"),
                ("Unknown1", "int"),
            )
        ),
        "IncursionChestRewards.dat": TableSpec(
            layout=(
                ("IncursionRoomsKey", "ref|out", {"key": "IncursionRooms.dat"}),
                ("IncursionChestsKeys", "ref|list|ref|out", {"key": "IncursionChests.dat"}),
                ("ChestMarkerMetadata", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("HASH32", "uint"),
                ("RuthlessIncursionChestsKeys", "ref|list|ref|out", {"key": "IncursionChests.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "IncursionChests.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ChestsKey", "ref|out", {"key": "Chests.dat"}),
                ("UniqueChestsKey", "ref|out", {"key": "UniqueChests.dat"}),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Weight", "int"),
                ("Unknown0", "int"),
            )
        ),
        "IncursionRoomBossFightEvents.dat": TableSpec(
            layout=(
                ("Room", "ref|out", {"key": "IncursionRooms.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
                ("TurretMonster", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "IncursionRooms.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Tier", "int"),
                ("MinLevel", "int"),
                ("RoomUpgrade_IncursionRoomsKey", "ref|generic", {"key": "IncursionRooms.dat"}),
                ("Mods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("PresentARMFile", "ref|string", {"file_path": True, "file_ext": ".arm"}),
                ("HASH16", "uint"),
                ("IncursionArchitectKey", "ref|out", {"key": "IncursionArchitect.dat"}),
                ("PastARMFile", "ref|string", {"file_path": True, "file_ext": ".arm"}),
                ("TSIFile", "ref|string", {"file_path": True, "file_ext": ".tsi"}),
                ("UIIcon", "ref|string"),
                ("FlavourText", "ref|string"),
                ("Description", "ref|string"),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("RoomUpgradeFrom_IncursionRoomsKey", "ref|generic", {"key": "IncursionRooms.dat"}),
                ("ItemisedFlavourText", "ref|out", {"key": "FlavourText.dat"}),
                ("Unknown2", "ref|string"),
                ("Keys0", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Keys1", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Keys2", "ref|list|ref|out", {"key": "Mods.dat"}),
            ),
            virtual_fields=(VirtualField(name="ModsKey", fields=("Mods",), alias=True),),
        ),
        "IncursionUniqueUpgradeComponents.dat": TableSpec(
            layout=(
                ("BaseUnique", "ref|out", {"key": "Words.dat"}),
                ("UpgradeCurrency", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "IndexableNonActiveSupportGems.dat": TableSpec(
            layout=(
                ("Index", "int", {"unique": True}),
                ("SupportGem", "ref|out", {"key": "SkillGems.dat"}),
                ("Name", "ref|string"),
            )
        ),
        "IndexableSkillGems.dat": TableSpec(
            layout=(
                ("Index", "int", {"unique": True}),
                ("SkillGem1", "ref|list|ref|out", {"key": "SkillGems.dat"}),
                ("Name1", "ref|string"),
                ("SkillGem2", "ref|list|ref|out", {"key": "SkillGems.dat"}),
                ("Name2", "ref|string"),
                ("IndexRuthless", "ref|generic", {"key": "IndexableSkillGems.dat"}),
            ),
            virtual_fields=(VirtualField(name="Name", fields=("Name1",), alias=True),),
        ),
        "IndexableSupportGems.dat": TableSpec(
            layout=(
                ("Index", "int", {"unique": True}),
                ("SupportGem", "ref|out", {"key": "SkillGems.dat", "unique": True}),
                ("Name", "ref|string"),
            )
        ),
        "InfluenceAmbushVariations.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "float"),
                ("Monsters", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "float"),
                ("Unknown5", "float"),
            )
        ),
        "InfluenceExalts.dat": TableSpec(
            layout=(
                ("Influence", "int", {"unique": True}),
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "InfluenceModUpgrades.dat": TableSpec(
            layout=(
                ("InfluenceMod", "ref|out", {"key": "Mods.dat"}),
                ("UpgradedMod", "ref|out", {"key": "Mods.dat"}),
                ("HighestTier", "bool"),
            )
        ),
        "InfluenceTags.dat": TableSpec(
            layout=(
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("Influence", "int"),
                ("Tag", "ref|out", {"key": "Tags.dat"}),
            )
        ),
        "InvasionMonsterRestrictions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Data0", "ref|list|int"),
            )
        ),
        "InvasionMonstersPerArea.dat": TableSpec(
            layout=(
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("MonsterVarietiesKeys1", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("MonsterVarietiesKeys2", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "Inventories.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("InventoryIdKey", "int"),
                ("InventoryTypeKey", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown0", "int"),
                ("Flag2", "bool"),
                ("Unknown1", "int"),
                ("Key0", "ref|out"),
            )
        ),
        "ItemClassCategories.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("Key0", "ref|out"),
            )
        ),
        "ItemClassPickupEffect.dat": TableSpec(
            layout=(
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("EffectPack", "ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "ItemClassVisualReplacement.dat": TableSpec(
            layout=(
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat", "unique": True}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "ItemClasses.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("ItemClassCategory", "ref|out", {"key": "ItemClassCategories.dat"}),
                ("RemovedIfLeavesArea", "bool"),
                ("Data0", "ref|list|byte"),
                ("IdentifyAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("AllocateToMapOwner", "bool"),
                ("AlwaysAllocate", "bool"),
                ("CanHaveVeiledMods", "bool"),
                ("PickedUpQuest", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("AlwaysShow", "bool"),
                ("CanBeCorrupted", "bool"),
                ("CanHaveIncubators", "bool"),
                ("CanHaveInfluence", "bool"),
                ("CanBeDoubleCorrupted", "bool"),
                ("CanHaveAspects", "bool"),
                ("CanTransferSkin", "bool"),
                ("ItemStance", "ref|out", {"key": "ItemStances.dat"}),
                ("CanScourge", "bool"),
                ("CanUpgradeRarity", "bool"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("MaxInventoryDimensions", "ref|list|int"),
                ("Unmodifiable", "bool"),
                ("CanBeFractured", "bool"),
                ("EquipAchievements", "ref|out", {"key": "AchievementItems.dat"}),
                ("UsedInMapDevice", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
            )
        ),
        "ItemConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ItemClasses", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Data0", "ref|list|byte"),
                ("UniqueName", "ref|out", {"key": "Words.dat"}),
                ("Key0", "ref|out"),
            )
        ),
        "ItemCostPerLevel.dat": TableSpec(
            layout=(
                ("BaseItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Level", "int"),
                ("Cost", "ref|out", {"key": "ItemCosts.dat"}),
                ("CostHardmode", "ref|out", {"key": "ItemCosts.dat"}),
            )
        ),
        "ItemCosts.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Cost1Currencies", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Cost1Values", "ref|list|int"),
                ("Cost2Currencies", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Cost2Values", "ref|list|int"),
                ("Cost3Currencies", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Cost3Values", "ref|list|int"),
                ("Cost4Currencies", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Cost4Values", "ref|list|int"),
                ("RuthlessWithGold", "ref|list|int"),
            )
        ),
        "ItemExperiencePerLevel.dat": TableSpec(
            layout=(
                ("ItemExperienceType", "ref|out", {"key": "ItemExperienceTypes.dat"}),
                ("ItemCurrentLevel", "int"),
                ("Experience", "int"),
            )
        ),
        "ItemExperienceTypes.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}),)),
        "ItemFrameType.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Flag0", "bool"),
                ("DoubleLine", "bool"),
                ("HeaderSingle", "ref|string"),
                ("HeaderDouble", "ref|string"),
                ("HardmodeHeaderSingle", "ref|string"),
                ("HardmodeHeaderDouble", "ref|string"),
                ("Color", "ref|list|int"),
                ("Separator", "ref|string"),
                ("Flag1", "bool"),
                ("Rarity", "ref|out", {"key": "Rarity.dat"}),
                ("DisplayString", "ref|out", {"key": "ClientStrings.dat"}),
                ("ColorMarkup", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "ItemNoteCode.dat": TableSpec(
            layout=(
                ("CurrencyItem", "ref|out", {"key": "CurrencyItems.dat"}),
                ("Code", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
            )
        ),
        "ItemPickupEffect.dat": TableSpec(
            layout=(
                ("Item", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("EffectPack", "ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "ItemStances.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}),)),
        "ItemVisualEffect.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("DaggerEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("BowEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("OneHandedMaceEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("OneHandedSwordEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Unknown0", "ref|string"),
                ("TwoHandedSwordEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("TwoHandedStaffEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("HASH16", "ushort"),
                ("TwoHandedMaceEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("OneHandedAxeEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("TwoHandedAxeEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("ClawEPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("PETFile", "ref|string", {"file_path": True, "file_ext": ".pet"}),
                ("Shield", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Flag0", "bool"),
                ("Unknown1", "ref|string"),
            )
        ),
        "ItemVisualHeldBodyModel.dat": TableSpec(
            layout=(
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("MarauderAnimatedObject", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("RangerAnimatedObject", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("WitchAnimatedObject", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("DuelistAnimatedObject", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("TemplarAnimatedObject", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("ShadowAnimatedObject", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("ScionAnimatedObject", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("MarauderBone", "ref|string"),
                ("RangerBone", "ref|string"),
                ("WitchBone", "ref|string"),
                ("DuelistBone", "ref|string"),
                ("TemplarBone", "ref|string"),
                ("ShadowBone", "ref|string"),
                ("ScionBone", "ref|string"),
            )
        ),
        "ItemVisualHeldBodyModelOverrideByItemAffiliatedAttributes.dat": TableSpec(
            layout=(
                ("VisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Unknown0", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown1", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown2", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown3", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown4", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown5", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown6", "ref|string", {"file_path": True, "file_ext": ".ao"}),
            )
        ),
        "ItemVisualHeldModelOverrideByItemAffiliatedAttributes.dat": TableSpec(
            layout=(
                ("VisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("Unknown0", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown1", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown2", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown3", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown4", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown5", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown6", "ref|string", {"file_path": True, "file_ext": ".ao"}),
            )
        ),
        "ItemVisualIdentity.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("InventorySoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("HASH16", "ushort"),
                ("AOFile2", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("MarauderSMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".sm"}),
                ("RangerSMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".sm"}),
                ("WitchSMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".sm"}),
                (
                    "DuelistDexSMFiles",
                    "ref|list|ref|string",
                    {"file_path": True, "file_ext": ".sm"},
                ),
                ("TemplarSMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".sm"}),
                ("ShadowSMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".sm"}),
                ("ScionSMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".sm"}),
                ("MarauderShape", "ref|string"),
                ("RangerShape", "ref|string"),
                ("WitchShape", "ref|string"),
                ("DuelistShape", "ref|string"),
                ("TemplarShape", "ref|string"),
                ("ShadowShape", "ref|string"),
                ("ScionShape", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                (
                    "Pickup_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("SMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".sm"}),
                (
                    "Identify_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                (
                    "Corrupt_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("IsAlternateArt", "bool"),
                ("Flag0", "bool"),
                (
                    "CreateCorruptedJewelAchievementItemsKey",
                    "ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("AnimationLocation", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
                ("Unknown5", "ref|string"),
                ("Unknown6", "ref|string"),
                ("Unknown7", "ref|string"),
                ("Unknown8", "ref|string"),
                ("Unknown9", "ref|string"),
                ("Unknown10", "ref|string"),
                ("Unknown11", "ref|string"),
                ("Unknown12", "ref|string"),
                ("IsAtlasOfWorldsMapIcon", "bool"),
                ("IsTier16Icon", "bool"),
                ("KalandraAchievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag1", "bool"),
                ("HeistAchievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown13", "ref|string"),
                ("Composition", "int", {"enum": "ITEM_VISUAL_COMPOSITIONS"}),
                ("UniqueStat1", "ref|out", {"key": "Stats.dat"}),
                ("UniqueStat2", "ref|out", {"key": "Stats.dat"}),
                ("UniqueStat3", "ref|out", {"key": "Stats.dat"}),
                ("UniqueStat4", "ref|out", {"key": "Stats.dat"}),
                ("Keys0", "ref|list|ref|out"),
                ("Keys1", "ref|list|ref|out"),
                ("Unknown14", "ref|string"),
                ("Unknown15", "ref|string"),
                ("Unknown16", "ref|string"),
                ("Keys2", "ref|list|ref|out", {"key": "ItemVisualShaderEffect.dat"}),
                ("Unknown17", "int"),
                ("Flag2", "bool"),
            )
        ),
        "ItemVisualReplacement.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "ItemVisualShaderEffect.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Flag0", "bool"))
        ),
        "ItemisedCorpse.dat": TableSpec(
            layout=(
                ("BaseItem", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("MonsterVariety", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("MonsterAbilities", "ref|string"),
                ("MonsterCategory", "ref|out", {"key": "CorpseTypeTags.dat"}),
            )
        ),
        "ItemisedNecropolisPacks.dat": TableSpec(
            layout=(
                ("Item", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Pack", "ref|out", {"key": "NecropolisPacks.dat"}),
                ("Description", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "ItemisedVisualEffect.dat": TableSpec(
            layout=(
                ("Mtx", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("VisualEffect", "ref|out", {"key": "ItemVisualEffect.dat"}),
                ("VisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("ItemClasses", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("BaseItemTypes", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag0", "bool"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Flag1", "bool"),
                ("Name", "ref|list|ref|out", {"key": "Words.dat"}),
                ("Flag2", "bool"),
                ("Data2", "ref|list|byte"),
                ("Character", "ref|list|ref|out", {"key": "Characters.dat"}),
                ("GrantedEffect", "ref|list|ref|out", {"key": "GrantedEffectsPerLevel.dat"}),
                ("OnKillEffect", "ref|list|ref|out", {"key": "MicrotransactionOnKillEffects.dat"}),
                ("Key0", "ref|out"),
                ("Flag3", "bool"),
                (
                    "EffectSlotType",
                    "ref|out",
                    {"key": "MicrotransactionSkillGemEffectSlotTypes.dat"},
                ),
                ("VisualEffectType", "ref|out", {"key": "ItemisedVisualEffectExclusiveTypes.dat"}),
                ("Flag4", "bool"),
                ("GameObjectTask", "ref|out", {"key": "GameObjectTasks.dat"}),
                ("Unknown0", "int"),
            ),
            virtual_fields=(
                VirtualField(name="BaseItemTypesKey", fields=("BaseItemTypes",), alias=True),
            ),
        ),
        "ItemisedVisualEffectExclusiveTypes.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}),)
        ),
        "JobAssassinationSpawnerGroups.dat": TableSpec(
            layout=(("Key0", "ref|out"), ("Key1", "ref|out"))
        ),
        "JobRaidBrackets.dat": TableSpec(
            layout=(
                ("MinLevel", "int"),
                ("Unknown0", "int"),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "KeywordPopupItemReference.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("UniqueName", "ref|out", {"key": "Words.dat"}),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("FlavourText", "ref|out", {"key": "FlavourText.dat"}),
                ("FrameType", "ref|out", {"key": "ItemFrameType.dat"}),
                ("ItemLevel", "int"),
                ("Flag0", "bool"),
            )
        ),
        "KeywordPopupModReference.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("StatDescription", "ref|string", {"file_path": True, "file_ext": ".csd"}),
            )
        ),
        "KeywordPopups.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Term", "ref|string"),
                ("Definition", "ref|string"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("ItemReference", "ref|out", {"key": "KeywordPopupItemReference.dat"}),
                ("ModReference", "ref|out", {"key": "KeywordPopupModReference.dat"}),
            )
        ),
        "KillstreakThresholds.dat": TableSpec(
            layout=(
                ("Kills", "int"),
                (
                    "MonsterVarietiesKey",
                    "ref|out",
                    {
                        "key": "MonsterVarieties.dat",
                        "description": "Monster that plays the effect, i.e. the 'nova' etc.",
                    },
                ),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "KiracLevels.dat": TableSpec(
            layout=(
                ("MapAreaLevelOffered", "int"),
                ("MapCompletion", "int"),
                ("ShopRerollCost", "int"),
                ("Unknown0", "int"),
            ),
            virtual_fields=(
                VirtualField(name="AreaLevel", fields=("MapAreaLevelOffered",), alias=True),
            ),
        ),
        "LabyrinthAreas.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Normal_WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Cruel_WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Merciless_WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Endgame_WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "LabyrinthBonusItems.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("AreaLevel", "int"),
                ("LabyrinthName", "ref|string"),
            )
        ),
        "LabyrinthCraftOptionTiers.dat": TableSpec(
            layout=(("Id", "ref|string"), ("CraftIcon", "ref|string"))
        ),
        "LabyrinthCraftOptions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("CraftFamily", "int"),
                ("Text", "ref|string"),
                ("Script", "ref|string"),
                ("ScriptArgument", "ref|string"),
                ("HASH16", "ushort"),
                ("Flag0", "bool"),
                ("Tier", "ref|out", {"key": "LabyrinthCraftOptionTiers.dat"}),
                ("Flag1", "bool"),
                ("Achievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag2", "bool"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "LabyrinthExclusionGroups.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "LabyrinthIzaroChests.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True, "file_path": True, "file_ext": ".ot, .otc"}),
                ("ChestsKey", "ref|out", {"key": "Chests.dat"}),
                ("SpawnWeight", "int"),
                ("MinLabyrinthTier", "int"),
                ("MaxLabyrinthTier", "int"),
                ("Unknown0", "int"),
            )
        ),
        "LabyrinthNodeOverrides.dat": TableSpec(
            layout=(
                ("Id1", "ref|string"),
                ("Id2", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
            )
        ),
        "LabyrinthRewardTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ObjectPath", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
            )
        ),
        "LabyrinthSecretEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Buff_BuffDefinitionsKey", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Buff_StatValues", "ref|list|int"),
                ("OTFile", "ref|string", {"file_path": True, "file_ext": ".ot"}),
                ("Buff_StatValuesRuthless", "ref|list|int"),
            )
        ),
        "LabyrinthSecrets.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Id2", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                (
                    "LabyrinthSecretEffectsKeys0",
                    "ref|list|ref|out",
                    {"key": "LabyrinthSecretEffects.dat"},
                ),
                (
                    "LabyrinthSecretEffectsKeys1",
                    "ref|list|ref|out",
                    {"key": "LabyrinthSecretEffects.dat"},
                ),
                (
                    "LabyrinthSecretEffectsKeys2",
                    "ref|list|ref|out",
                    {"key": "LabyrinthSecretEffects.dat"},
                ),
                ("Unknown2", "int"),
                (
                    "LabyrinthSecretEffectsKeys3",
                    "ref|list|ref|out",
                    {"key": "LabyrinthSecretEffects.dat"},
                ),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown3", "int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Name", "ref|string"),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("LabyrinthTierMinimum", "int"),
                ("LabyrinthTierMaximum", "int"),
                ("Flag5", "bool"),
            )
        ),
        "LabyrinthSection.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ExclusionGroup", "ref|out", {"key": "LabyrinthExclusionGroups.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "LabyrinthSectionLayout.dat": TableSpec(
            layout=(
                ("LabyrinthSectionKey", "ref|out", {"key": "LabyrinthSection.dat"}),
                ("Unknown0", "int"),
                (
                    "LabyrinthSectionLayoutKeys",
                    "ref|list|ref|generic",
                    {"key": "LabyrinthSectionLayout.dat"},
                ),
                ("LabyrinthSecretsKey0", "ref|out", {"key": "LabyrinthSecrets.dat"}),
                ("LabyrinthSecretsKey1", "ref|out", {"key": "LabyrinthSecrets.dat"}),
                ("LabyrinthAreasKey", "ref|out", {"key": "LabyrinthAreas.dat"}),
                ("Float0", "float"),
                ("Float1", "float"),
                (
                    "LabyrinthNodeOverridesKeys",
                    "ref|list|ref|out",
                    {"key": "LabyrinthNodeOverrides.dat"},
                ),
            )
        ),
        "LabyrinthTrials.dat": TableSpec(
            layout=(
                ("WorldAreas", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("NPCTextAudioKey", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Unknown3", "ref|string"),
                ("Unknown4", "ref|string"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
            )
        ),
        "LabyrinthTrinkets.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("LabyrinthSecretsKey", "ref|list|ref|out", {"key": "LabyrinthSecrets.dat"}),
                ("Buff_BuffDefinitionsKey", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("Buff_StatValues", "ref|list|int"),
            )
        ),
        "Labyrinths.dat": TableSpec(
            layout=(
                ("Tier", "int"),
                ("Name", "ref|string"),
                ("OfferingItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("RequiredTrials", "ref|list|ref|out", {"key": "LabyrinthTrials.dat"}),
                ("AreaLevel", "int"),
                ("Unknown0", "int"),
                ("JewelReward", "ref|out", {"key": "Words.dat"}),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("MinLevel", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("CraftingFontDescription", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "LakeBossLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int")),
            virtual_fields=(VirtualField(name="Scaling", fields=("MoreLife",), alias=True),),
        ),
        "LakeMetaOptions.dat": TableSpec(layout=(("Id", "ref|string"), ("Data0", "ref|list|int"))),
        "LakeMetaOptionsUnlockText.dat": TableSpec(layout=(("Id", "int"), ("Text", "ref|string"))),
        "LakeRoomCompletion.dat": TableSpec(
            layout=(
                ("Room", "ref|out", {"key": "LakeRooms.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|byte"),
                ("Unknown2", "int"),
            )
        ),
        "LakeRooms.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ARMFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".arm"}),
                ("Script", "ref|string"),
                ("Data0", "ref|list|byte"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsValues", "ref|list|int"),
                ("Description", "ref|string"),
                ("Name", "ref|string"),
                ("Type", "int"),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("Icon", "ref|string"),
                ("Unknown0", "int"),
                ("MinLevel", "int"),
                ("StampFamily", "ref|out", {"key": "StampFamily.dat"}),
                ("Flag0", "bool"),
                ("ExtraStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("ExtraStatsValues", "ref|list|int"),
                ("ReminderText", "ref|string"),
                ("TextAudioIntro", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("TextAudioOutro", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Flag1", "bool"),
            )
        ),
        "LeagueCategoryToDisplayName.dat": TableSpec(
            layout=(("Id", "int"), ("LeagueName", "ref|out", {"key": "LeagueNames.dat"}))
        ),
        "LeagueCustomAtlasTrees.dat": TableSpec(
            layout=(("Id", "int"), ("SkillTree", "ref|out", {"key": "PassiveSkillTrees.dat"}))
        ),
        "LeagueFlag.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Image", "ref|string"),
                ("IsHC", "bool"),
                ("IsSSF", "bool"),
                ("Banner", "ref|string"),
                ("IsRuthless", "bool"),
            )
        ),
        "LeagueInfo.dat": TableSpec(
            layout=(
                ("PanelVersion", "ref|out", {"key": "LeagueInfoPanelVersions.dat"}),
                ("PanelId", "ref|string"),
                ("PanelImage", "ref|string"),
                ("HeaderImage", "ref|string"),
                ("Screenshots", "ref|list|ref|string"),
                ("Description", "ref|string"),
                ("Flag0", "bool"),
                ("TrailerVideoLink", "ref|string"),
                ("BackgroundImage", "ref|string"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("PanelItems", "ref|list|ref|string"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Unknown2", "ref|string"),
                ("Flag3", "bool"),
                ("Unknown3", "float"),
            )
        ),
        "LeagueInfoPanelVersions.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "LeagueNames.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name1", "ref|string"),
                ("Name2", "ref|string"),
            )
        ),
        "LeagueProgressQuestFlags.dat": TableSpec(
            layout=(
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("CompletionString", "ref|out", {"key": "ClientStrings.dat"}),
                ("Boss", "ref|string"),
                ("Flag0", "bool"),
            )
        ),
        "LeagueStaticRewards.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Unknown2", "int"),
                ("Flag0", "bool"),
                ("Data0", "ref|list|int"),
                ("Keys0", "ref|list|ref|out"),
                ("Key2", "ref|out"),
                ("Unknown3", "int"),
            )
        ),
        "LegacyAtlasInfluenceOutcomes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Key0", "ref|out"),
                ("Mods", "ref|list|ref|out", {"key": "Mods.dat"}),
            )
        ),
        "LegionBalancePerLevel.dat": TableSpec(
            layout=(
                ("MinLevel", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "float"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
            )
        ),
        "LegionChestCounts.dat": TableSpec(
            layout=(
                ("LegionFactionsKey", "ref|out", {"key": "LegionFactions.dat"}),
                ("LegionRanksKey", "ref|out", {"key": "LegionRanks.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("MinLevel", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
            )
        ),
        "LegionChestTypes.dat": TableSpec(
            layout=(
                ("Key0", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Chest", "ref|out", {"key": "Chests.dat"}),
                ("HardmodeChest", "ref|out", {"key": "Chests.dat"}),
                ("Unknown0", "int"),
                ("Faction", "ref|out", {"key": "LegionFactions.dat"}),
            )
        ),
        "LegionFactions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SpawnWeight", "int"),
                ("LegionBalancePerLevelKey", "ref|out", {"key": "LegionBalancePerLevel.dat"}),
                ("Unknown0", "float"),
                ("Unknown1", "float"),
                ("BuffVisualsKey", "ref|out", {"key": "BuffVisuals.dat"}),
                ("MiscAnimatedKey1", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimatedKey2", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimatedKey3", "ref|out", {"key": "MiscAnimated.dat"}),
                ("AchievementItemsKeys1", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("MiscAnimatedKey4", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimatedKey5", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown2", "float"),
                ("Unknown3", "float"),
                ("AchievementItemsKeys2", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Shard", "ref|string"),
                ("RewardJewelArt", "ref|string"),
            )
        ),
        "LegionMonsterCounts.dat": TableSpec(
            layout=(
                ("LegionFactionsKey", "ref|out", {"key": "LegionFactions.dat"}),
                ("LegionRanksKey", "ref|out", {"key": "LegionRanks.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
            )
        ),
        "LegionMonsterVarieties.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("LegionFactionsKey", "ref|out", {"key": "LegionFactions.dat"}),
                ("LegionRanksKey", "ref|out", {"key": "LegionRanks.dat"}),
                ("Unknown0", "int"),
                ("MiscAnimatedKey", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Data2", "ref|list|int"),
                ("Data3", "ref|list|int"),
                ("Data4", "ref|list|int"),
                ("Data5", "ref|list|int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Animations", "ref|list|ref|out", {"key": "Animation.dat"}),
                ("MonsterVarietiesKey2", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "LegionRanks.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("LegionBalancePerLevelKey", "ref|out", {"key": "LegionBalancePerLevel.dat"}),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
            )
        ),
        "LegionRewardTypeVisuals.dat": TableSpec(
            layout=(
                ("IntId", "int", {"unique": True}),
                ("MinimapIconsKey", "ref|out", {"key": "MinimapIcons.dat"}),
                ("Unknown0", "ref|string"),
                ("MiscAnimatedKey", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown1", "float"),
                ("Id", "ref|string"),
            )
        ),
        "LevelRelativePlayerScaling.dat": TableSpec(
            layout=(
                ("PlayerLevel", "int", {"unique": True}),
                ("MonsterLevel", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
            )
        ),
        "LevelUpSoundEffect.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SoundEffectStereo", "ref|out", {"key": "SoundEffects.dat"}),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "LoadingScreenOverrides.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "MTXSetBonus.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ChatIcon", "ref|out", {"key": "ChatIcons.dat"}),
                ("Portal", "ref|list|ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("SetBonusStat", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Pets", "ref|list|ref|out", {"key": "Pet.dat"}),
                ("WeaponEffectStats", "ref|list|ref|out", {"key": "Stats.dat"}),
            )
        ),
        "MagicMonsterLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("Life", "int"))
        ),
        "MapCompletionAchievements.dat": TableSpec(
            layout=(
                ("Unknown0", "ref|string"),
                ("MapStatConditionsKeys", "ref|list|ref|out", {"key": "MapStatConditions.dat"}),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("MapTierAchievementsKeys", "ref|list|ref|out", {"key": "MapTierAchievements.dat"}),
                ("Flag0", "bool"),
                ("WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Ruleset", "ref|list|ref|out", {"key": "Rulesets.dat"}),
            )
        ),
        "MapConnections.dat": TableSpec(
            layout=(
                ("MapPinsKey0", "ref|out", {"key": "MapPins.dat"}),
                ("MapPinsKey1", "ref|out", {"key": "MapPins.dat"}),
                ("QuestCompleteFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("RestrictedAreaText", "ref|string"),
                ("QuestGainedFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Key0", "ref|out", {"key": "QuestFlags.dat"}),
                ("Key1", "ref|out", {"key": "QuestFlags.dat"}),
                ("Data0", "ref|list|byte"),
            )
        ),
        "MapCreationInformation.dat": TableSpec(
            layout=(("MapsKey", "ref|out", {"key": "Maps.dat"}), ("Tier", "int"))
        ),
        "MapDeviceLayouts.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Slots", "int"),
                ("Data0", "ref|list|int"),
                ("Receptacle_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Data1", "ref|list|float"),
                ("Data2", "ref|list|float"),
                ("MapKey", "ref|out", {"key": "MapKeys.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Data3", "ref|list|int"),
                ("Data4", "ref|list|int"),
                ("Unknown1", "int"),
                ("Flag1", "bool"),
            )
        ),
        "MapDeviceRecipes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("RecipeItems", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                (
                    "MicrotransactionPortalVariation",
                    "ref|out",
                    {"key": "MicrotransactionPortalVariations.dat"},
                ),
                ("AreaLevel", "int"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("OpenAchievemnts", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag3", "bool"),
                ("Unknown1", "int"),
                ("Mods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Flag4", "bool"),
                ("Data0", "ref|list|int"),
                ("AtlasNode", "ref|out", {"key": "AtlasNode.dat"}),
                ("Flag5", "bool"),
            ),
            virtual_fields=(VirtualField(name="WorldAreasKey", fields=("WorldArea",), alias=True),),
        ),
        "MapDevices.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MiscObject", "ref|out", {"key": "MiscObjects.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("Unknown3", "int"),
                ("Flag1", "bool"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Data1", "ref|list|int"),
                ("HideoutDoodan", "ref|out", {"key": "HideoutDoodads.dat"}),
            )
        ),
        "MapFragmentMods.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("AchievementItemsKey", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("MapFragmentFamilies", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("MinAreaLevel", "int"),
                ("Unknown0", "int"),
                ("MapFragmentLimit", "int"),
                ("Flag6", "bool"),
                ("Data0", "ref|list|int"),
                ("Flag7", "bool"),
            )
        ),
        "MapInhabitants.dat": TableSpec(
            layout=(
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("MonsterPacksKeys", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
            )
        ),
        "MapKeys.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("MapTier", "int"),
                ("KeyTier", "int"),
                ("IsSpecial", "bool"),
            )
        ),
        "MapMissionIcon.dat": TableSpec(
            layout=(("Mission", "ref|string", {"unique": True}), ("Icon", "ref|string"))
        ),
        "MapModIcons.dat": TableSpec(
            layout=(
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Icon", "ref|string"),
                ("Description", "ref|string"),
            )
        ),
        "MapNodeHeader.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Data0", "ref|list|int"),
            )
        ),
        "MapPins.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                (
                    "PositionX",
                    "int",
                    {"description": "X starts at left side of image, can be negative"},
                ),
                (
                    "PositionY",
                    "int",
                    {"description": "Y starts at top side of image, can be negative"},
                ),
                ("Waypoint_WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Name", "ref|string"),
                ("FlavourText", "ref|string"),
                ("QuestFlags", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Act", "int"),
                ("Unknown0", "ref|string"),
                ("QuestFlagVisit", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlagKill", "ref|out", {"key": "QuestFlags.dat"}),
                ("Key0", "ref|out"),
            )
        ),
        "MapPurchaseCosts.dat": TableSpec(
            layout=(
                ("Tier", "int", {"unique": True}),
                ("Cost", "ref|out", {"key": "ItemCosts.dat"}),
                ("CostHardmode", "ref|out", {"key": "ItemCosts.dat"}),
            )
        ),
        "MapRelicInventoryLayout.dat": TableSpec(
            layout=(
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("UnlockQuest", "int"),
                ("UnlockText", "ref|string"),
            )
        ),
        "MapSeries.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("BaseIcon_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Infected_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Shaper_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Elder_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Drawn_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Delirious_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("UberBlight_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Purple_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Memory_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("UberMemory_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Mirage_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
            )
        ),
        "MapSeriesTiers.dat": TableSpec(
            layout=(
                ("MapsKey", "ref|out", {"key": "Maps.dat", "unique": True}),
                ("MapWorldsTier", "int"),
                ("BetrayalTier", "int"),
                ("SynthesisTier", "int"),
                ("LegionTier", "int"),
                ("BlightTier", "int"),
                ("MetamorphosisTier", "int"),
                ("DeliriumTier", "int"),
                ("HarvestTier", "int"),
                ("HeistTier", "int"),
                ("RitualTier", "int"),
                ("ExpeditionTier", "int"),
                ("ScourgeTier", "int"),
                ("ArchnemesisTier", "int"),
                ("SentinelTier", "int"),
                ("KalandraTier", "int"),
                ("SanctumTier", "int"),
                ("CrucibleTier", "int"),
                ("AncestorTier", "int"),
                ("AzmeriTier", "int"),
                ("NecropolisTier", "int"),
                ("SettlersTier", "int"),
                ("SecretsTier", "int"),
                ("KeepersTier", "int"),
                ("MirageTier", "int"),
                ("AbyssalTier", "int"),
                ("Unknown0", "int"),
            ),
            virtual_fields=(
                VirtualField(name="HellscapeTier", fields=("ScourgeTier",), alias=True),
                VirtualField(name="LakeTier", fields=("KalandraTier",), alias=True),
                VirtualField(name="AncestralTier", fields=("AncestorTier",), alias=True),
                VirtualField(name="MercenariesTier", fields=("SecretsTier",), alias=True),
                VirtualField(name="FaridunTier", fields=("MirageTier",), alias=True),
                VirtualField(name="DeepwaterTier", fields=("AbyssalTier",), alias=True),
            ),
        ),
        "MapStashSpecialSubStashGroup.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BaseItemTypes", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Name", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("ElderGuardian", "ref|out", {"key": "ElderGuardians.dat"}),
                ("ShaperGuardian", "ref|out", {"key": "ShaperGuardians.dat"}),
                ("Key0", "ref|out"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|generic", {"key": "MapStashSpecialSubStashGroup.dat"}),
            )
        ),
        "MapStashSpecialTypeEntries.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("MapItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Name", "ref|string"),
                ("Unknown1", "int"),
                ("IsShaperGuardian", "bool"),
                ("IsElderGuardian", "bool"),
                ("ElderGuardian", "ref|out", {"key": "ElderGuardians.dat"}),
                ("Conqueror", "ref|out", {"key": "AtlasExiles.dat"}),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
            )
        ),
        "MapStashSubstashGroup.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Label", "ref|string"),
                ("Icon", "ref|string"),
                ("MapTier", "ref|out", {"key": "MapTiers.dat"}),
                ("Description", "ref|string"),
            )
        ),
        "MapStashUniqueMapInfo.dat": TableSpec(
            layout=(
                ("UniqueMap", "ref|out", {"key": "UniqueMaps.dat"}),
                ("BaseItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("HASH16", "ushort"),
            )
        ),
        "MapStatConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("StatMin", "int"),
                ("StatMax", "int"),
                ("Flag1", "bool"),
            )
        ),
        "MapTierAchievements.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AchievementItemsKey", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("MapTiers", "ref|list|int"),
            )
        ),
        "MapTiers.dat": TableSpec(layout=(("Tier", "int"), ("Level", "int"), ("Level2", "int"))),
        "Maps.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Regular_WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unique_WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("MapUpgrade_BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("MonsterPacksKeys", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
                ("AchievementItem", "ref|out", {"key": "AchievementItems.dat"}),
                ("Tier", "int"),
                ("Shaped_Base_MapsKey", "ref|generic", {"key": "Maps.dat"}),
                ("Shaped_AreaLevel", "int"),
                ("UpgradedFrom_MapsKey", "ref|generic", {"key": "Maps.dat"}),
                ("MapsKey2", "ref|generic", {"key": "Maps.dat"}),
                ("MapsKey3", "ref|generic", {"key": "Maps.dat"}),
                ("MapGeneration", "int", {"enum": "MAP_GENERATION"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
            )
        ),
        "MavenDialog.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("TextAudioT1", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("TextAudioT2", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("TextAudioT3", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("TextAudioT4", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("TextAudioT5", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Flag0", "bool"),
                ("TextAudioT6", "ref|out", {"key": "NPCTextAudio.dat"}),
            )
        ),
        "MavenFights.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("WitnessesRequired", "int"),
                ("AreaLevel", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown2", "int"),
                ("MinMapTier", "int"),
                ("Key0", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown3", "int"),
                ("WitnessAreas", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Key1", "ref|out", {"key": "QuestFlags.dat"}),
                ("Flag0", "bool"),
                ("Data0", "ref|list|byte"),
                ("Achievements1", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Achievements2", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="BaseItemTypesKey", fields=("BaseItemType",), alias=True),
            ),
        ),
        "MavenJewelRadiusKeystones.dat": TableSpec(
            layout=(("Keystone", "ref|out", {"key": "PassiveSkills.dat"}),)
        ),
        "Melee.dat": TableSpec(
            layout=(
                ("ActiveSkill", "ref|out", {"key": "ActiveSkills.dat"}),
                ("Unknown0", "int"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MeleeTrailsKey1", "ref|out", {"key": "MeleeTrails.dat"}),
                ("MeleeTrailsKey2", "ref|out", {"key": "MeleeTrails.dat"}),
                ("MeleeTrailsKey3", "ref|out", {"key": "MeleeTrails.dat"}),
                ("MeleeTrailsKey4", "ref|out", {"key": "MeleeTrails.dat"}),
                ("MeleeTrailsKey5", "ref|out", {"key": "MeleeTrails.dat"}),
                ("MeleeTrailsKey6", "ref|out", {"key": "MeleeTrails.dat"}),
                ("MeleeTrailsKey7", "ref|out", {"key": "MeleeTrails.dat"}),
                ("Flag0", "bool"),
                ("SurgeEffect_EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
            )
        ),
        "MeleeTrails.dat": TableSpec(
            layout=(
                ("EPKFile1", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Unknown0", "int"),
                ("EPKFile2", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Flag0", "bool"),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Flag1", "bool"),
                ("Unknown4", "ref|string"),
            )
        ),
        "MemoryLineModifiers.dat": TableSpec(
            layout=(
                ("MemoryLineType", "ref|out", {"key": "MemoryLineType.dat"}),
                ("Unknown0", "int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
            )
        ),
        "MemoryLineType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MemoryLine", "ref|out", {"key": "AtlasMemoryLine.dat"}),
                ("HASH16", "ushort"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Unknown0", "int"),
                ("Suffix", "ref|string"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("FinalAtlasNode", "ref|out", {"key": "AtlasNode.dat"}),
                ("Unknown3", "int"),
                ("Tier", "int"),
                ("CurrencyItem", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "MercenaryAttributes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
            )
        ),
        "MercenaryBuildExtraStats.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Level24", "int"),
                ("Level68", "int"),
                ("Level84", "int"),
                ("Category", "ref|out", {"key": "MercenaryBuildStatsCategories.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="Value1", fields=("Level24",), alias=True),
                VirtualField(name="Value2", fields=("Level68",), alias=True),
                VirtualField(name="Value3", fields=("Level84",), alias=True),
            ),
        ),
        "MercenaryBuildStatsCategories.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Name", "ref|string"))
        ),
        "MercenaryBuildVisualOverrides.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "MercenaryBuilds.dat"}),
                ("SlotId", "int"),
                ("MtxGameSpecific", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
            )
        ),
        "MercenaryBuilds.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Class", "ref|out", {"key": "MercenaryClasses.dat"}),
                ("Skills1", "ref|list|ref|out", {"key": "MercenarySkills.dat"}),
                ("Skills2Count", "int"),
                ("Skills2", "ref|list|ref|out", {"key": "MercenarySkills.dat"}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|byte"),
                ("Skills3Count", "int"),
                ("Skills3", "ref|list|ref|out", {"key": "MercenarySkills.dat"}),
                ("Data1", "ref|list|ref|string"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("AIFile", "ref|string"),
                ("HASH16", "ushort"),
                ("Name", "ref|string"),
                ("Unknown1", "int"),
                ("IsInfamous", "bool"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Data2", "ref|list|byte"),
                ("Data3", "ref|list|ref|string"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("WieldableTypes", "ref|list|ref|out", {"key": "MercenaryWieldableTypes.dat"}),
                ("ExtraStats", "ref|list|ref|out", {"key": "MercenaryBuildExtraStats.dat"}),
            )
        ),
        "MercenaryClasses.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MonsterVariety", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("TerrainFeature", "ref|out", {"key": "ExtraTerrainFeatures.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("ClassIcon", "ref|string"),
                ("HouseIcon", "ref|string"),
                ("Attribute", "ref|out", {"key": "MercenaryAttributes.dat"}),
                ("HouseBuffIcon", "ref|string"),
                ("MonsterVarietyAllied", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("HouseSpawnChanceStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("AttributeSpawnChanceStats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("HouseName", "ref|string"),
            )
        ),
        "MercenaryDisabledUniques.dat": TableSpec(
            layout=(("UniqueName", "ref|out", {"key": "Words.dat"}),)
        ),
        "MercenaryFlavourText.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Description", "ref|string"),
                ("HASH16", "ushort"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("TagWeight", "ref|list|int"),
            )
        ),
        "MercenaryInventories.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "Inventories.dat"}),
                ("Unknown0", "int"),
                ("PositionX", "int"),
                ("PositionY", "int"),
                ("Unknown1", "int"),
            )
        ),
        "MercenarySkillFamilies.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "MercenarySkills.dat": TableSpec(
            layout=(
                ("GrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
                ("SupportCount", "ref|out", {"key": "MercenarySupportCounts.dat"}),
                ("PossibleSupports", "ref|list|ref|out", {"key": "MercenarySupports.dat"}),
                ("EncounterGrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
                ("Name", "ref|string"),
                ("Description", "ref|string"),
                ("RequiredLevel", "int"),
                ("Unknown0", "int"),
                ("SkillFamily", "ref|out", {"key": "MercenarySkillFamilies.dat"}),
                ("HASH16", "ushort"),
                ("HouseIcon", "ref|string"),
            )
        ),
        "MercenarySupportCounts.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "MercenarySupportFamilies.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "MercenarySupports.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Name", "ref|string"),
                ("SupportFamily", "ref|out", {"key": "MercenarySupportFamilies.dat"}),
                ("HASH16", "ushort"),
                ("GemIcon", "ref|string"),
                ("Tier", "int"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
            )
        ),
        "MercenaryWieldableTypes.dat": TableSpec(
            layout=(("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),)
        ),
        "MetamorphosisStashTabLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("FirstSlotIndex", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("SlotSize", "int"),
            )
        ),
        "MicroMigrationData.dat": TableSpec(
            layout=(
                ("Mtx", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("Unknown0", "int"),
                ("MysteryBox", "ref|out", {"key": "MysteryBoxes.dat"}),
                ("MtxPack", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
            )
        ),
        "MicrotransactionAfkEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("ObjectTask", "ref|out", {"key": "GameObjectTasks.dat"}),
                ("GrantedEffect", "ref|out", {"key": "GrantedEffectsPerLevel.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("FlyingStat", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("EffectPack", "ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Flag1", "bool"),
            )
        ),
        "MicrotransactionAppliedInventoryItemArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "MtxTypeGameSpecific.dat", "unique": True}),
                ("DDSFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Data0", "ref|list|int"),
                ("Keys0", "ref|list|ref|out"),
                ("Keys1", "ref|list|ref|out"),
            )
        ),
        "MicrotransactionCategory.dat": TableSpec(
            layout=(("Id", "int"), ("Name", "ref|string", {"unique": True}), ("Unknown0", "int"))
        ),
        "MicrotransactionCharacterPortraitVariations.dat": TableSpec(
            layout=(
                ("MtxTypeGameSpecific", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "MicrotransactionChargeVariations.dat": TableSpec(
            layout=(
                ("Mtx", "ref|out", {"key": "MtxTypeGameSpecific.dat", "unique": True}),
                ("Unknown0", "int"),
                ("PowerChargeVisual", "ref|out", {"key": "BuffVisuals.dat"}),
                ("EnduranceChargeVisual", "ref|out", {"key": "BuffVisuals.dat"}),
                ("FrenzyChargeVisual", "ref|out", {"key": "BuffVisuals.dat"}),
            )
        ),
        "MicrotransactionCombineFormula.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Result_Mtx", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("Ingredients_Mtx", "ref|list|ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("BK2File", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
            )
        ),
        "MicrotransactionConditionalApparitionEvents.dat": TableSpec(
            layout=(
                ("EventId", "int"),
                ("Apparition", "ref|out", {"key": "MicrotransactionConditionalApparitions.dat"}),
                ("Unknown0", "float"),
                ("Key0", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Key1", "ref|out"),
                ("Key2", "ref|out"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "MicrotransactionConditionalApparitions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                (
                    "PeriodicVariation",
                    "ref|out",
                    {"key": "MicrotransactionPeriodicCharacterEffectVariations.dat"},
                ),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "MicrotransactionCounters.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("CountInterval", "float"),
                ("HASH32", "uint"),
                ("FunctionCall", "ref|string"),
            )
        ),
        "MicrotransactionCursorVariations.dat": TableSpec(
            layout=(
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                ("CursorType", "ref|out", {"key": "WindowCursors.dat"}),
                ("Unknown0", "short"),
            )
        ),
        "MicrotransactionEquippedIconVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "MtxTypeGameSpecific.dat", "unique": True}),
                ("DDSFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Data0", "ref|list|int"),
            )
        ),
        "MicrotransactionFireworksVariations.dat": TableSpec(
            layout=(
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Flag0", "bool"),
            )
        ),
        "MicrotransactionJewelVariations.dat": TableSpec(
            layout=(
                ("Mtx", "ref|out", {"key": "MtxTypeGameSpecific.dat", "unique": True}),
                ("Unknown0", "int"),
                ("ActiveArt", "ref|string"),
                ("BackgroundArt", "ref|string"),
                ("Unknown1", "int"),
                ("BackgroundPupil", "ref|string"),
                ("JewelCircle1", "ref|string"),
                ("JewelCircle2", "ref|string"),
                ("JewelCircleGlow", "ref|string"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("SmokeRing", "ref|string"),
                ("Unknown4", "int"),
                ("Ring", "ref|string"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
            )
        ),
        "MicrotransactionLevelUpEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Animation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("EffectPack", "ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("MiscObject", "ref|out", {"key": "MiscObjects.dat"}),
                ("Unknown0", "ref|string"),
                ("Script", "ref|string"),
                ("Unknown1", "ref|string"),
                ("SoundEffect", "ref|out", {"key": "LevelUpSoundEffect.dat"}),
            )
        ),
        "MicrotransactionObjectEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Script1", "ref|string"),
                ("Script2", "ref|string"),
                ("EffectPack", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
                ("MiscObject", "ref|list|ref|out", {"key": "MiscObjects.dat"}),
                ("CorpseSinkVariation", "ref|out", {"key": "CorpseSinkVariations.dat"}),
                ("MiscAnimated", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Data0", "ref|list|ref|string"),
                ("Unknown4", "float"),
                ("Flag3", "bool"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
            ),
            virtual_fields=(VirtualField(name="Script", fields=("Script1",), alias=True),),
        ),
        "MicrotransactionOnKillBeams.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Beam", "ref|out", {"key": "MiscBeams.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("Flag0", "bool"),
                ("Key0", "ref|out"),
            )
        ),
        "MicrotransactionOnKillConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Rarity", "ref|list|ref|out", {"key": "Rarity.dat"}),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Data2", "ref|list|int"),
                ("Unknown1", "int"),
                ("Flag1", "bool"),
                ("Data3", "ref|list|byte"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
            )
        ),
        "MicrotransactionOnKillEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ObjectEffect1", "ref|out", {"key": "MicrotransactionObjectEffects.dat"}),
                ("ObjectEffect2", "ref|out", {"key": "MicrotransactionObjectEffects.dat"}),
                ("KillCondition", "ref|out", {"key": "MicrotransactionOnKillConditions.dat"}),
                ("HASH32", "uint"),
                ("OnKillBeam", "ref|out", {"key": "MicrotransactionOnKillBeams.dat"}),
                ("Unknown0", "int"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Counter", "ref|list|ref|out", {"key": "MicrotransactionCounters.dat"}),
                ("Data0", "ref|list|int"),
            )
        ),
        "MicrotransactionOnOpenChestEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Animation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("HASH32", "uint"),
                ("Unknown0", "int"),
            )
        ),
        "MicrotransactionPeriodicCharacterEffectVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("MiscObject", "ref|out", {"key": "MiscObjects.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "MicrotransactionPortalVariations.dat": TableSpec(
            layout=(
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                ("Index", "short"),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("MapAOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown0", "float"),
                ("MiscObject", "ref|out", {"key": "MiscObjects.dat"}),
                ("PortalEffect", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown1", "float"),
                ("OTFile", "ref|string", {"file_path": True, "file_ext": ".ot"}),
                ("PortalEffectLarge", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Script", "ref|string"),
            )
        ),
        "MicrotransactionRandomDisguises.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Disguise", "ref|string"),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
            )
        ),
        "MicrotransactionRarityDisplay.dat": TableSpec(
            layout=(
                ("Rarity", "ref|string", {"unique": True}),
                ("ItemFrame", "ref|out", {"key": "ItemFrameType.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
            )
        ),
        "MicrotransactionRecycleOutcomes.dat": TableSpec(
            layout=(("Id", "ref|out", {"key": "MtxTypeGameSpecific.dat"}), ("Unknown0", "int"))
        ),
        "MicrotransactionRecycleSalvageValues.dat": TableSpec(
            layout=(
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "MicrotransactionReviveEffects.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Unknown0", "int"), ("Flag0", "bool"))
        ),
        "MicrotransactionSkillGemEffectSlotTypes.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Type", "ref|string"), ("Unknown0", "int"))
        ),
        "MicrotransactionSlot.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("ShopTag", "ref|out", {"key": "ShopTag.dat"}),
                ("Name", "ref|string"),
                ("InventorySlot", "ref|out", {"key": "Inventories.dat"}),
                ("FlaskSlot", "int"),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag1", "bool"),
                ("Unknown2", "int"),
            )
        ),
        "MicrotransactionSlotAdditionalDefaultOptions.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "ref|string"),
                ("Unknown3", "ref|string"),
            )
        ),
        "MicrotransactionSocialFrameVariations.dat": TableSpec(
            layout=(
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                ("Index", "short"),
                ("BK2File", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
            )
        ),
        "MicrotransactionTiers.dat": TableSpec(
            layout=(("Key0", "ref|out"), ("Data0", "ref|list|int"))
        ),
        "MicrotransactionTrackingMapFragmentTypes.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Unknown0", "int"),
            )
        ),
        "MiniQuestStates.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Data0", "ref|list|byte"),
                ("QuestFlag", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown1", "int"),
            )
        ),
        "MinimapIcons.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MinimapIconRadius", "int"),
                ("LargemapIconRadius", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("MinimapIconPointerMaxDistance", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "MinionDoublingStatTypes.dat": TableSpec(
            layout=(
                ("Index", "int", {"unique": True}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("MinionType", "ref|out", {"key": "MinionType.dat"}),
                ("Name", "ref|string"),
            )
        ),
        "MinionType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("LimitStat", "ref|out", {"key": "Stats.dat"}),
                ("ActiveCountStat", "ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown0", "int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Flag8", "bool"),
                ("Flag9", "bool"),
            )
        ),
        "MiscAnimated.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("PreloadGroupsKeys", "ref|list|ref|out", {"key": "PreloadGroups.dat"}),
                ("EffectCategory", "int"),
                ("Unknown0", "int"),
                ("HASH32", "uint"),
            )
        ),
        "MiscAnimatedArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Animation", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Variant", "int"),
                ("Stats", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "MiscBeams.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "float"),
                ("PreloadGroupsKeys", "ref|list|ref|out", {"key": "PreloadGroups.dat"}),
                ("Unknown1", "int"),
            )
        ),
        "MiscBeamsArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Beam", "ref|list|ref|out", {"key": "MiscBeams.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "MiscCooldowns.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
            )
        ),
        "MiscEffectPacks.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("PreloadGroups", "ref|list|ref|out", {"key": "PreloadGroups.dat"}),
                ("Flag0", "bool"),
                ("PlayerOnly_EPKFile", "ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Flag1", "bool"),
            )
        ),
        "MiscEffectPacksArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("EffectPack", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "MiscObjects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("EffectVirtualPath", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("PreloadGroupsKeys", "ref|list|ref|out", {"key": "PreloadGroups.dat"}),
                ("EffectHASH32", "uint"),
                ("Unknown0", "int"),
                ("ObjectHASH32", "uint"),
            )
        ),
        "MiscObjectsArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MiscObject", "ref|list|ref|out", {"key": "MiscObjects.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "MissionTimerTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Image", "ref|string"),
                ("BackgroundImage", "ref|string"),
                ("SoundEffects", "ref|list|ref|out", {"key": "SoundEffects.dat"}),
                ("Data0", "ref|list|float"),
                ("Key0", "ref|out", {"key": "SoundEffects.dat"}),
                ("Key1", "ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "float"),
                ("Unknown3", "int"),
            )
        ),
        "MissionTransitionTiles.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("TDTFile", "ref|string", {"file_path": True, "file_ext": ".tdt"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "ModEffectStats.dat": TableSpec(
            layout=(
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("ApplyToExplicit", "bool"),
                ("Unknown0", "int"),
                ("ApplyToImplicit", "bool"),
                ("ApplyToPrefix", "bool"),
                ("ApplyToSuffix", "bool"),
                ("Multiplier", "int"),
                ("ApplyToEnchant", "bool"),
            )
        ),
        "ModEquivalencies.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ModsKey0", "ref|out", {"key": "Mods.dat"}),
                ("ModsKey1", "ref|out", {"key": "Mods.dat"}),
                ("ModsKey2", "ref|out", {"key": "Mods.dat"}),
                ("Flag0", "bool"),
                ("AbyssalMods1", "ref|out", {"key": "Mods.dat"}),
                ("AbyssalMods2", "ref|out", {"key": "Mods.dat"}),
                ("AbyssalMods3", "ref|out", {"key": "Mods.dat"}),
            )
        ),
        "ModFamily.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}),)),
        "ModSellPriceTypes.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}),)),
        "ModSlotType.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "ref|string"),
                ("ClientString", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "ModType.dat": TableSpec(
            layout=(
                ("Name", "ref|string", {"unique": True}),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("ModSellPriceTypesKeys", "ref|list|ref|out", {"key": "ModSellPriceTypes.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "Mods.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HASH16", "ushort"),
                ("ModTypeKey", "ref|out", {"key": "ModType.dat"}),
                ("Level", "int"),
                ("StatsKey1", "ref|out", {"key": "Stats.dat"}),
                ("StatsKey2", "ref|out", {"key": "Stats.dat"}),
                ("StatsKey3", "ref|out", {"key": "Stats.dat"}),
                ("StatsKey4", "ref|out", {"key": "Stats.dat"}),
                ("Domain", "int", {"enum": "MOD_DOMAIN"}),
                ("Name", "ref|string"),
                ("GenerationType", "int", {"enum": "MOD_GENERATION_TYPE"}),
                ("Families", "ref|list|ref|out", {"key": "ModFamily.dat"}),
                ("Stat1Min", "int"),
                ("Stat1Max", "int"),
                ("Stat2Min", "int"),
                ("Stat2Max", "int"),
                ("Stat3Min", "int"),
                ("Stat3Max", "int"),
                ("Stat4Min", "int"),
                ("Stat4Max", "int"),
                ("SpawnWeight_TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("SpawnWeight_Values", "ref|list|int"),
                ("TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                (
                    "GrantedEffectsPerLevelKeys",
                    "ref|list|ref|out",
                    {"key": "GrantedEffectsPerLevel.dat"},
                ),
                ("AuraFlags", "ref|list|int"),
                ("MonsterMetadata", "ref|string"),
                ("MonsterKillAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("ChestOpenAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Stat5Min", "int"),
                ("Stat5Max", "int"),
                ("StatsKey5", "ref|out", {"key": "Stats.dat"}),
                (
                    "FullAreaClear_AchievementItemsKey",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("AchievementItemsKey", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("GenerationWeight_TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("GenerationWeight_Values", "ref|list|int"),
                ("ModifyMapsAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("IsEssenceOnlyModifier", "bool"),
                ("Stat6Min", "int"),
                ("Stat6Max", "int"),
                ("StatsKey6", "ref|out", {"key": "Stats.dat"}),
                ("MaxLevel", "int"),
                ("Flag0", "bool"),
                ("CraftingItemClassRestrictions", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("MonsterOnDeath", "ref|string"),
                ("Unknown0", "int"),
                ("HeistAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Stat7Min", "int"),
                ("Stat7Max", "int"),
                ("StatsKey7", "ref|out", {"key": "Stats.dat"}),
                ("StatsKey8", "ref|out", {"key": "Stats.dat"}),
                ("Stat8Min", "int"),
                ("Stat8Max", "int"),
                ("InfluenceTypes", "int"),
                ("ImplicitTagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("HasHardmodeStatValues", "bool"),
                ("Stat1MinHardmode", "int"),
                ("Stat1MaxHardmode", "int"),
                ("Stat2MinHardmode", "int"),
                ("Stat2MaxHardmode", "int"),
                ("Stat3MinHardmode", "int"),
                ("Stat3MaxHardmode", "int"),
                ("Stat4MinHardmode", "int"),
                ("Stat4MaxHardmode", "int"),
                ("Stat5MinHardmode", "int"),
                ("Stat5MaxHardmode", "int"),
                ("Stat6MinHardmode", "int"),
                ("Stat6MaxHardmode", "int"),
                ("Stat7MinHardmode", "int"),
                ("Stat7MaxHardmode", "int"),
                ("Stat8MinHardmode", "int"),
                ("Stat8MaxHardmode", "int"),
                ("BuffTemplate1", "ref|out", {"key": "BuffTemplates.dat"}),
                ("ArchnemesisMinionMod", "ref|generic", {"key": "Mods.dat"}),
                ("HASH32", "uint"),
                ("BuffTemplate2", "ref|list|ref|out", {"key": "BuffTemplates.dat"}),
                ("GameMode", "int", {"enum": "GAME_MODES"}),
                (
                    "GrantedEffectRuthless",
                    "ref|list|ref|out",
                    {"key": "GrantedEffectsPerLevel.dat"},
                ),
                ("IsUnscalable", "bool"),
                ("Keys0", "ref|list|ref|out", {"key": "GrantedEffects.dat"}),
                ("Keys1", "ref|list|ref|out", {"key": "GrantedEffects.dat"}),
                ("DisplayGrantedEffects", "bool"),
                ("Unknown1", "int"),
                ("Flag1", "bool"),
            ),
            virtual_fields=(
                VirtualField(name="BuffTemplate", fields=("BuffTemplate1",), alias=True),
                VirtualField(
                    name="SpawnWeight",
                    fields=("SpawnWeight_TagsKeys", "SpawnWeight_Values"),
                    zip=True,
                ),
                VirtualField(name="Stat1Zip", fields=("StatsKey1", "Stat1Min", "Stat1Max")),
                VirtualField(name="Stat2Zip", fields=("StatsKey2", "Stat2Min", "Stat2Max")),
                VirtualField(name="Stat3Zip", fields=("StatsKey3", "Stat3Min", "Stat3Max")),
                VirtualField(name="Stat4Zip", fields=("StatsKey4", "Stat4Min", "Stat4Max")),
                VirtualField(name="Stat5Zip", fields=("StatsKey5", "Stat5Min", "Stat5Max")),
                VirtualField(name="Stat6Zip", fields=("StatsKey6", "Stat6Min", "Stat6Max")),
                VirtualField(
                    name="StatsKeys",
                    fields=(
                        "StatsKey1",
                        "StatsKey2",
                        "StatsKey3",
                        "StatsKey4",
                        "StatsKey5",
                        "StatsKey6",
                    ),
                ),
                VirtualField(
                    name="Stats",
                    fields=("Stat1Zip", "Stat2Zip", "Stat3Zip", "Stat4Zip", "Stat5Zip", "Stat6Zip"),
                ),
                VirtualField(
                    name="GenerationWeight",
                    fields=("GenerationWeight_TagsKeys", "GenerationWeight_Values"),
                    zip=True,
                ),
                VirtualField(name="Stat1", fields=("StatsKey1", "Stat1Min", "Stat1Max")),
                VirtualField(name="Stat2", fields=("StatsKey2", "Stat2Min", "Stat2Max")),
                VirtualField(name="Stat3", fields=("StatsKey3", "Stat3Min", "Stat3Max")),
                VirtualField(name="Stat4", fields=("StatsKey4", "Stat4Min", "Stat4Max")),
                VirtualField(name="Stat5", fields=("StatsKey5", "Stat5Min", "Stat5Max")),
                VirtualField(name="Stat6", fields=("StatsKey6", "Stat6Min", "Stat6Max")),
            ),
        ),
        "MonsterArmours.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ArtString_SMFile", "ref|string", {"file_path": True, "file_ext": ".sm"}),
            )
        ),
        "MonsterBonuses.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BonusMods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("BuffDefinition", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("BuffStatValues", "ref|list|int"),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
            )
        ),
        "MonsterCategories.dat": TableSpec(
            layout=(
                ("Tag", "ref|out", {"key": "Tags.dat"}),
                ("Name", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
            )
        ),
        "MonsterConditionalEffectPacks.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MiscEffectPack1", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
                ("MiscEffectPack2", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
                ("MiscEffectPack3", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
                ("MiscEffectPack4", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "MonsterConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Rarity", "ref|out", {"key": "Rarity.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("NotRarity", "ref|out", {"key": "Rarity.dat"}),
                ("NotStat", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("MapBoss", "bool"),
                ("NotMapBoss", "bool"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("NotTags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("Unknown0", "int"),
                ("MinimumLevel", "int"),
                ("MaximumLevel", "int"),
                ("HASH32", "uint"),
            )
        ),
        "MonsterDeathAchievements.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Flag0", "bool"),
                ("PlayerConditionsKeys", "ref|list|ref|out", {"key": "PlayerConditions.dat"}),
                (
                    "MonsterDeathConditionsKeys",
                    "ref|list|ref|out",
                    {"key": "MonsterDeathConditions.dat"},
                ),
                ("Area", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("MultiPartAchievement1", "ref|list|ref|out", {"key": "MultiPartAchievements.dat"}),
                ("MapAchievement", "ref|list|ref|out", {"key": "MapTierAchievements.dat"}),
                ("MultiPartAchievement2", "ref|list|ref|out", {"key": "MultiPartAchievements.dat"}),
                ("MultiPartAchievement3", "ref|out", {"key": "MultiPartAchievements.dat"}),
                ("Unknown2", "int"),
                (
                    "NearbyMonsterConditionsKeys",
                    "ref|list|ref|out",
                    {"key": "NearbyMonsterConditions.dat"},
                ),
                ("Flag3", "bool"),
                (
                    "MultiPartAchievementConditionsKeys",
                    "ref|list|ref|out",
                    {"key": "MultiPartAchievementConditions.dat"},
                ),
                ("Data0", "ref|list|int"),
                ("Flag4", "bool"),
                ("LeagueArea", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Stat", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag5", "bool"),
            )
        ),
        "MonsterDeathConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BuffDefinition", "ref|list|ref|out", {"key": "BuffDefinitions.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Stat", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag1", "bool"),
                ("Unknown1", "int"),
                ("Rarity", "ref|out", {"key": "Rarity.dat"}),
                ("Flag2", "bool"),
                ("Mods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Unknown2", "int"),
                ("Animation", "ref|list|ref|out", {"key": "Animation.dat"}),
                ("Unknown3", "int"),
                ("ActiveSkill1", "ref|out", {"key": "ActiveSkills.dat"}),
                ("ActiveSkill2", "ref|out", {"key": "ActiveSkills.dat"}),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
            )
        ),
        "MonsterGroupEntries.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("MonsterGroupNamesId", "int"),
            )
        ),
        "MonsterHeightBrackets.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("BuffVisuals1", "ref|out", {"key": "BuffVisuals.dat"}),
                ("BuffVisuals2", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "float"),
                ("Unknown3", "float"),
                ("Tag", "ref|out", {"key": "Tags.dat"}),
                ("Unknown4", "int"),
                ("Unknown5", "float"),
                ("Unknown6", "float"),
                ("Flag0", "bool"),
            )
        ),
        "MonsterHeights.dat": TableSpec(
            layout=(
                ("MonsterVariety", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "float"),
                ("MonsterHeightBracket", "ref|out", {"key": "MonsterHeightBrackets.dat"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "MonsterMapBossDifficulty.dat": TableSpec(
            layout=(
                ("MapLevel", "int"),
                ("BossLifePercentIncrease", "int"),
                ("BossDamagePercentIncrease", "int"),
                ("Stat1", "ref|out", {"key": "Stats.dat"}),
                ("Stat2", "ref|out", {"key": "Stats.dat"}),
                ("Stat3", "ref|out", {"key": "Stats.dat"}),
                ("BossIncItemQuantity", "int"),
                ("Stat4", "ref|out", {"key": "Stats.dat"}),
                ("BossIncItemRarity", "int"),
                ("Stat5", "ref|out", {"key": "Stats.dat"}),
                ("BossAilmentPercentDecrease", "int"),
            ),
            virtual_fields=(
                VirtualField(name="StatsKey1", fields=("Stat1",), alias=True),
                VirtualField(name="StatsKey2", fields=("Stat2",), alias=True),
                VirtualField(name="StatsKey3", fields=("Stat3",), alias=True),
                VirtualField(name="StatsKey4", fields=("Stat4",), alias=True),
                VirtualField(name="StatsKey5", fields=("Stat5",), alias=True),
                VirtualField(name="Stats", fields=("Stat1", "Stat2", "Stat3", "Stat4", "Stat5")),
            ),
        ),
        "MonsterMapDifficulty.dat": TableSpec(
            layout=(
                ("MapLevel", "int"),
                ("LifePercentIncrease", "int"),
                ("DamagePercentIncrease", "int"),
                ("Stat1", "ref|out", {"key": "Stats.dat"}),
                ("Stat2", "ref|out", {"key": "Stats.dat"}),
                ("Stat3", "ref|out", {"key": "Stats.dat"}),
                ("Stat3Value", "int"),
                ("Stat4", "ref|out", {"key": "Stats.dat"}),
                ("Stat4Value", "int"),
            ),
            virtual_fields=(
                VirtualField(name="StatsKey1", fields=("Stat1",), alias=True),
                VirtualField(name="StatsKey2", fields=("Stat2",), alias=True),
                VirtualField(name="StatsKey3", fields=("Stat3",), alias=True),
                VirtualField(name="StatsKey4", fields=("Stat4",), alias=True),
                VirtualField(name="Stats", fields=("Stat1", "Stat2", "Stat3", "Stat4")),
            ),
        ),
        "MonsterMortar.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Projectile", "ref|out", {"key": "Projectiles.dat"}),
                ("Animation", "ref|out", {"key": "Animation.dat"}),
                ("ImpactAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Flag4", "bool"),
                ("Unknown4", "int"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("BounceAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown5", "int"),
                ("Unknown6", "float"),
                ("Unknown7", "float"),
                ("Unknown8", "float"),
                ("Flag7", "bool"),
                ("ImpactAnimation2", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown9", "ref|string"),
            )
        ),
        "MonsterPackCounts.dat": TableSpec(
            layout=(
                ("Area", "ref|out", {"key": "WorldAreas.dat", "unique": True}),
                ("Unknown0", "int"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("Flag0", "bool"),
                ("Data0", "ref|list|int"),
            )
        ),
        "MonsterPackEntries.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterPacksKey", "ref|out", {"key": "MonsterPacks.dat"}),
                ("Flag", "bool"),
                ("Weight", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "ref|string"),
            )
        ),
        "MonsterPacks.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("WorldAreasKeys", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("MinCount", "int"),
                ("MaxCount", "int"),
                ("BossMonsterSpawnChance", "int"),
                ("BossMonsterCount", "int"),
                (
                    "BossMonster_MonsterVarietiesKeys",
                    "ref|list|ref|out",
                    {"key": "MonsterVarieties.dat"},
                ),
                ("Flag0", "bool"),
                ("Data0", "ref|list|int"),
                ("Grounds", "ref|list|ref|string"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("WorldAreas2", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("Unknown1", "int"),
                ("PackFormation", "ref|out", {"key": "PackFormation.dat"}),
                ("Unknown2", "int"),
                ("Flag1", "bool"),
                ("Data1", "ref|list|ref|string"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Data2", "ref|list|ref|string"),
                ("NecropolisPack", "ref|out", {"key": "NecropolisPacks.dat"}),
            ),
            virtual_fields=(VirtualField(name="TagsKeys", fields=("Tags",), alias=True),),
        ),
        "MonsterProjectileAttack.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Projectile", "ref|out", {"key": "Projectiles.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown0", "int"),
            )
        ),
        "MonsterProjectileSpell.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Projectile", "ref|out", {"key": "Projectiles.dat"}),
                ("Animation", "ref|out", {"key": "Animation.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Flag1", "bool"),
            )
        ),
        "MonsterResistances.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("FireNormal", "int"),
                ("ColdNormal", "int"),
                ("LightningNormal", "int"),
                ("ChaosNormal", "int"),
                ("FireCruel", "int"),
                ("ColdCruel", "int"),
                ("LightningCruel", "int"),
                ("ChaosCruel", "int"),
                ("FireMerciless", "int"),
                ("ColdMerciless", "int"),
                ("LightningMerciless", "int"),
                ("ChaosMerciless", "int"),
            )
        ),
        "MonsterSegments.dat": TableSpec(layout=(("Id", "ref|string"), ("Shapes", "ref|string"))),
        "MonsterSpawnerGroups.dat": TableSpec(
            layout=(("Id", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),)
        ),
        "MonsterSpawnerGroupsPerLevel.dat": TableSpec(
            layout=(
                ("MonsterSpawnerGroupsKey", "ref|out", {"key": "MonsterSpawnerGroups.dat"}),
                ("MinLevel", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "MonsterSpawnerOverrides.dat": TableSpec(
            layout=(
                ("Key0", "ref|out"),
                ("Base_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Override_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "MonsterStatueOverrides.dat": TableSpec(
            layout=(
                ("Monster", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Key2", "ref|out"),
                ("Key3", "ref|out"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "MonsterTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Accuracy", "int"),
                ("IsPlayerMinion", "bool"),
                ("Armour", "int"),
                ("Evasion", "int"),
                ("EnergyShield", "int"),
                ("DamageSpread", "int"),
                ("Resistances", "ref|out", {"key": "MonsterResistances.dat"}),
                ("AltLife1", "bool"),
                ("AltLife2", "bool"),
                ("BaseDamageIgnoresAttackSpeed", "bool"),
            ),
            virtual_fields=(
                VirtualField(name="MonsterResistancesKey", fields=("Resistances",), alias=True),
            ),
        ),
        "MonsterVarieties.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterTypesKey", "ref|out", {"key": "MonsterTypes.dat"}),
                ("MovementSpeed", "int"),
                ("ObjectSize", "int"),
                ("MinimumAttackDistance", "int"),
                ("MaximumAttackDistance", "int"),
                ("ACTFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".act"}),
                ("AOFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                (
                    "BaseMonsterTypeIndex",
                    "ref|string",
                    {"file_path": True, "file_ext": ".ot, .otc"},
                ),
                ("ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "ref|string"),
                ("ModelSizeMultiplier", "int", {"description": "in percent"}),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("ExperienceMultiplier", "int", {"description": "in percent"}),
                ("Data0", "ref|list|int"),
                ("MinAgroRange", "int"),
                ("MaxAgroRange", "int"),
                ("SpotlightColour1", "int"),
                ("SpotlightColour2", "int"),
                ("SpotlightColour3", "int"),
                ("GrantedEffectsKeys", "ref|list|ref|out", {"key": "GrantedEffects.dat"}),
                ("AISFile", "ref|string", {"file_path": True, "file_ext": ".ais"}),
                ("ModsKeys2", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Stance", "ref|string"),
                ("BloodType", "ref|out", {"key": "BloodTypes.dat"}),
                ("Name", "ref|string"),
                ("DamageMultiplier", "int", {"description": "in percent"}),
                ("LifeMultiplier", "int", {"description": "in percent"}),
                ("AttackSpeed", "int", {"description": "in ms"}),
                (
                    "Weapon1_ItemVisualIdentityKeys",
                    "ref|list|ref|out",
                    {"key": "ItemVisualIdentity.dat"},
                ),
                (
                    "Weapon2_ItemVisualIdentityKeys",
                    "ref|list|ref|out",
                    {"key": "ItemVisualIdentity.dat"},
                ),
                ("Back_ItemVisualIdentityKey", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("MainHand_ItemClassesKey", "ref|out", {"key": "ItemClasses.dat"}),
                ("OffHand_ItemClassesKey", "ref|out", {"key": "ItemClasses.dat"}),
                ("Helmet_ItemVisualIdentityKey", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Unknown8", "int"),
                (
                    "KillSpecificMonsterCount_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("Special_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                (
                    "KillRare_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("Flag0", "bool"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
                ("HASH16", "ushort"),
                ("Flag1", "bool"),
                ("Unknown15", "ref|string"),
                (
                    "KillWhileOnslaughtIsActive_AchievementItemsKey",
                    "ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("MonsterSegmentsKey", "ref|out", {"key": "MonsterSegments.dat"}),
                ("MonsterArmoursKey", "ref|out", {"key": "MonsterArmours.dat"}),
                (
                    "KillWhileTalismanIsActive_AchievementItemsKey",
                    "ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("Part1_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Part2_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Endgame_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Key0", "ref|out", {"key": "AchievementItems.dat"}),
                ("Unknown16", "int"),
                ("Unknown17", "int"),
                ("Achievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("MultiPartAchievement", "ref|list|ref|out", {"key": "MultiPartAchievements.dat"}),
                ("Unknown18", "int"),
                ("SinkAnimation_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Flag2", "bool"),
                ("Keys0", "ref|list|ref|out", {"key": "MultiPartAchievements.dat"}),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Unknown19", "int"),
                ("Unknown20", "int"),
                ("Unknown21", "float"),
                ("AilmentThreshold", "int"),
                ("EPKFile", "ref|string"),
                ("Unknown22", "int"),
                (
                    "MonsterConditionalEffectPacksKey",
                    "ref|out",
                    {"key": "MonsterConditionalEffectPacks.dat"},
                ),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Unknown23", "int"),
                ("Flag8", "bool"),
                ("Unknown24", "int"),
                ("Unknown25", "int"),
                ("Unknown26", "int"),
                ("Unknown27", "int"),
                ("Unknown28", "int"),
                ("Unknown29", "int"),
                (
                    "AddonMonsterTypeIndex",
                    "ref|list|ref|string",
                    {"file_path": True, "file_ext": ".ot, .otc"},
                ),
                ("Unknown30", "int"),
                ("Unknown31", "int"),
                ("Unknown32", "int"),
                ("Unknown33", "int"),
                ("Unknown34", "int"),
                ("Flag9", "bool"),
                ("BossHealthBar", "bool"),
                ("Flag10", "bool"),
                ("MonsterCategory", "ref|out", {"key": "MonsterCategories.dat"}),
            )
        ),
        "MonsterVarietiesArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "MouseCursorSizeSettings.dat": TableSpec(
            layout=(("Size", "ref|string"), ("Description", "ref|string"), ("Ratio", "float"))
        ),
        "MoveDaemon.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("MonsterVarietiesKeys", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown15", "int"),
                ("Unknown16", "int"),
                ("Unknown17", "int"),
                ("Unknown18", "int"),
                ("Unknown19", "int"),
                ("Unknown20", "int"),
                ("Flag3", "bool"),
                ("Unknown21", "ref|string"),
                ("Unknown22", "int"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Unknown23", "int"),
                ("Flag6", "bool"),
                ("Unknown24", "float"),
                ("Unknown25", "int"),
                ("Flag7", "bool"),
            )
        ),
        "MtxTypeGameSpecific.dat": TableSpec(
            layout=(
                ("Type", "ref|out", {"key": "MtxTypes.dat", "unique": True}),
                ("HASH32", "uint"),
                ("DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Category", "int"),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                ("Data1", "ref|list|int"),
            )
        ),
        "MtxTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HASH32", "uint"),
                ("Name", "ref|string"),
                ("Unknown0", "ref|string"),
                ("Description1", "ref|string"),
                ("Description2", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Type", "ref|string"),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("ShopTag", "ref|out", {"key": "ShopTag.dat"}),
                ("Unknown2", "ref|string"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag0", "bool"),
                ("Unknown8", "ref|string"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Unknown9", "ref|string"),
                ("Unknown10", "ref|string"),
                ("Unknown11", "ref|string"),
                ("Unknown12", "ref|string"),
            )
        ),
        "MultiPartAchievementAreas.dat": TableSpec(
            layout=(
                ("Achievement", "ref|out", {"key": "MultiPartAchievements.dat"}),
                ("Area", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("MinimumAreaLevel", "int"),
            )
        ),
        "MultiPartAchievementConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MultiPartAchievementsKey1", "ref|out", {"key": "MultiPartAchievements.dat"}),
                ("MultiPartAchievementsKey2", "ref|out", {"key": "MultiPartAchievements.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "MultiPartAchievements.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("Threshold", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown1", "int"),
            )
        ),
        "Music.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SoundFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("BankFile", "ref|string", {"file_path": True, "file_ext": ".bank"}),
                ("HASH16", "int"),
                ("IsAvailableInHideout", "bool"),
                ("Name", "ref|string"),
                ("Unknown0", "ref|string"),
                ("MusicCategories", "ref|list|ref|out", {"key": "MusicCategories.dat"}),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
            )
        ),
        "MusicCategories.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Order", "int"),
                ("Flag0", "bool"),
            )
        ),
        "MysteryBoxes.dat": TableSpec(
            layout=(
                ("MtxTypesKey", "ref|out", {"key": "MtxTypes.dat"}),
                ("BK2File", "ref|string", {"file_path": True, "file_ext": ".bk2"}),
                ("BoxId", "ref|string"),
                ("BundleId", "ref|string"),
                ("Flag0", "bool"),
                ("Logo", "ref|string"),
                ("Gradient", "ref|string"),
            )
        ),
        "NPCAudio.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Audio", "ref|list|ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("Data0", "ref|list|int"),
                ("VolumePercentage", "int"),
                ("QuestFlag1", "ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlag2", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "NPCConversations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("DialogueEvent", "ref|out", {"key": "DialogueEvent.dat"}),
                ("NPCTextAudioKeys", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
            )
        ),
        "NPCDialogueStyles.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HeaderBaseFile", "ref|string"),
                ("ButtomFile", "ref|string"),
                ("BannerFiles", "ref|list|ref|string"),
                ("HeaderFiles", "ref|list|ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|byte"),
                ("Data2", "ref|list|int"),
                ("Data3", "ref|list|int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "float"),
                ("Unknown8", "ref|string"),
                ("Unknown9", "ref|string"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
            )
        ),
        "NPCDivinationWindowVisuals.dat": TableSpec(
            layout=(
                ("NPC", "ref|out", {"key": "NPCs.dat", "unique": True}),
                ("DivinationWindowVisual", "ref|out", {"key": "DivinationWindowVisuals.dat"}),
            )
        ),
        "NPCFollowerVariations.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("MiscAnimatedKey0", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimatedKey1", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Data0", "ref|list|byte"),
                ("Data1", "ref|list|byte"),
                ("Unknown4", "int"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Unknown5", "int"),
            )
        ),
        "NPCMaster.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Signature_ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("SpawnWeight_TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("SpawnWeight_Values", "ref|list|int"),
                ("Currency", "ref|out", {"key": "CurrencyItems.dat"}),
                ("Achievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("AfflictionAchievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("League", "ref|out", {"key": "CoreLeagues.dat"}),
            )
        ),
        "NPCPortraits.dat": TableSpec(
            layout=(
                ("Name", "ref|string", {"unique": True}),
                ("PortraitFile", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "NPCShop.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("TabColours", "ref|list|ref|out", {"key": "Colours.dat"}),
            )
        ),
        "NPCShopSets.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Shop", "ref|out", {"key": "NPCShop.dat"}),
                ("ShopRuthless", "ref|out", {"key": "NPCShop.dat"}),
                ("ShopRuthlessGold", "ref|out", {"key": "NPCShop.dat"}),
                ("Unknown1", "int"),
            )
        ),
        "NPCTalk.dat": TableSpec(
            layout=(
                ("NPCKey", "ref|out", {"key": "NPCs.dat"}),
                ("Unknown0", "int"),
                ("DialogueOption", "ref|string"),
                ("QuestFlag1", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlag2", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlag3", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Script", "ref|string"),
                ("QuestFlag4", "ref|out", {"key": "QuestFlags.dat"}),
                ("Category", "ref|out", {"key": "NPCTalkCategory.dat"}),
                ("QuestRewardOffersKey", "ref|out", {"key": "QuestRewardOffers.dat"}),
                ("QuestFlag5", "ref|out", {"key": "QuestFlags.dat"}),
                ("NPCTextAudioKeys", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("Script2", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Unknown1", "int"),
                ("Data2", "ref|list|int"),
                ("Unknown2", "int"),
                ("Flag2", "bool"),
                ("BaseItemTypes", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Unknown3", "int"),
                ("Flag3", "bool"),
                ("DialogueOption2", "ref|string"),
                ("ConsoleQuickAction", "ref|out", {"key": "NPCTalkConsoleQuickActions.dat"}),
                ("WorldArea1", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown4", "int"),
                ("Data3", "ref|list|byte"),
                ("Unknown5", "int"),
                ("WorldArea2", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown6", "int"),
                ("Key0", "ref|out"),
                ("Flag4", "bool"),
                ("Unknown7", "int"),
                ("Unknown8", "ref|generic", {"key": "NPCTalk.dat"}),
                ("Inventory", "ref|out", {"key": "Inventories.dat"}),
                ("Unknown9", "ref|string"),
                ("Unknown10", "int"),
            )
        ),
        "NPCTalkCategory.dat": TableSpec(layout=(("Id", "ref|string"), ("Flag0", "bool"))),
        "NPCTalkConsoleQuickActions.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Controller", "ref|string"), ("Unknown0", "ref|string"))
        ),
        "NPCTextAudio.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Characters", "ref|list|ref|out", {"key": "Characters.dat"}),
                ("Text", "ref|string"),
                ("Mono_AudioFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("Stereo_AudioFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("HasStereo", "bool"),
                ("Flag0", "bool"),
                ("Video", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("NPCs", "ref|list|ref|out", {"key": "NPCs.dat"}),
                ("NPCPortrait", "ref|out", {"key": "NPCPortraits.dat"}),
                ("Flag1", "bool"),
                ("Unknown3", "float"),
                ("Cooldown", "ref|list|ref|out", {"key": "MiscCooldowns.dat"}),
                ("Unknown4", "int"),
            ),
            virtual_fields=(
                VirtualField(name="CharactersKey", fields=("Characters",), alias=True),
            ),
        ),
        "NPCVendorDialogue.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("NPC", "ref|list|ref|out", {"key": "NPCs.dat"}),
                ("NPCAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
                (
                    "DialogueCondition",
                    "ref|list|ref|out",
                    {"key": "NPCVendorDialogueConditions.dat"},
                ),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Script", "ref|string"),
            )
        ),
        "NPCVendorDialogueConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Rarity", "ref|out", {"key": "Rarity.dat"}),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
                ("Unknown0", "int"),
                ("Key0", "ref|out"),
                ("Unknown1", "int"),
                ("Words", "ref|out", {"key": "Words.dat"}),
            )
        ),
        "NPCs.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Metadata", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("QuestFlags", "ref|out", {"key": "QuestFlags.dat"}),
                ("NPCMasterKey", "ref|out", {"key": "NPCMaster.dat"}),
                ("ShortName", "ref|string"),
                ("Unknown0", "int"),
                ("NPCAudios1", "ref|list|ref|out", {"key": "NPCAudio.dat"}),
                ("NPCAudios2", "ref|list|ref|out", {"key": "NPCAudio.dat"}),
                ("HASH16", "ushort"),
                ("Unknown1", "ref|generic", {"key": "NPCs.dat"}),
                ("Portrait", "ref|out", {"key": "NPCPortraits.dat"}),
                ("DialogueStyle", "ref|out", {"key": "NPCDialogueStyles.dat"}),
                ("Flag0", "bool"),
                ("ShopSet", "ref|out", {"key": "NPCShopSets.dat"}),
                ("Gender", "ref|string"),
                ("Flag1", "bool"),
                ("Unknown2", "int"),
            )
        ),
        "NearbyMonsterConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("MonsterAmount", "int"),
                ("Unknown0", "int"),
                ("IsNegated", "bool"),
                ("Unknown1", "int"),
                ("Data0", "ref|list|int"),
                ("IsLessThen", "bool"),
                ("MinimumHealthPercentage", "int"),
            )
        ),
        "NecropolisCraftBases.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BaseItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("UniqueCraft", "ref|out", {"key": "NecropolisUniqueCrafts.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("CraftItemType", "ref|out", {"key": "NecropolisCraftItemTypes.dat"}),
                ("Name", "ref|string"),
                ("CraftTag", "ref|out", {"key": "Stats.dat"}),
                ("Flag1", "bool"),
            )
        ),
        "NecropolisCraftItemTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ExorciseIcon", "ref|string"),
                ("Name", "ref|string"),
                ("Unknown0", "int"),
                ("IllustratuionIcon", "ref|string"),
                ("TextAudioLong", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Achievements", "ref|out", {"key": "AchievementItems.dat"}),
                ("TextAudioShort", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
            )
        ),
        "NecropolisCraftingMods.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsValues", "ref|list|int"),
                ("CraftingItemType", "ref|out", {"key": "NecropolisCraftItemTypes.dat"}),
                ("Unknown1", "int"),
                ("CorpsesNotConsumed", "bool"),
                ("CraftingItemTypes", "ref|list|ref|out", {"key": "NecropolisCraftItemTypes.dat"}),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("MatchingMonsters", "int"),
            )
        ),
        "NecropolisCraftingModsFromStats.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("CraftingMod", "ref|out", {"key": "NecropolisCraftingMods.dat"}),
            )
        ),
        "NecropolisPackAdditionalPacks.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "NecropolisPacks.dat"}),
                ("MonsterPack", "ref|out", {"key": "MonsterPacks.dat"}),
            )
        ),
        "NecropolisPackImplicitClass.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MoreImplicit", "ref|out", {"key": "NecropolisPackImplicits.dat"}),
                ("LessImplicit", "ref|out", {"key": "NecropolisPackImplicits.dat"}),
            )
        ),
        "NecropolisPackImplicits.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Text", "ref|string"), ("Icon", "ref|string"))
        ),
        "NecropolisPackModTiers.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Icon", "ref|string"),
                ("Name", "ref|string"),
                ("TextColours", "ref|list|ref|string"),
                ("SpecialTier", "bool"),
            )
        ),
        "NecropolisPackMods.dat": TableSpec(
            layout=(
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Tier", "ref|out", {"key": "NecropolisPackModTiers.dat"}),
                ("NextTier", "ref|generic", {"key": "NecropolisPackMods.dat"}),
                ("PrevTier", "ref|generic", {"key": "NecropolisPackMods.dat"}),
            )
        ),
        "NecropolisPacks.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("Icon", "ref|string"),
                ("Description", "ref|string"),
                ("PackLeader1", "ref|string"),
                ("PackLeader2", "ref|string"),
                ("Mod", "ref|out", {"key": "Mods.dat"}),
            )
        ),
        "NecropolisPacksPerArea.dat": TableSpec(
            layout=(
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("Packs", "ref|list|ref|out", {"key": "NecropolisPacks.dat"}),
                ("Data0", "ref|list|int"),
            )
        ),
        "NecropolisUniqueCrafts.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}))
        ),
        "NetTiers.dat": TableSpec(
            layout=(("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}), ("Tier", "int"))
        ),
        "Notifications.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Message", "ref|string"),
                ("Unknown0", "ref|string"),
                ("Unknown1", "int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "Omens.dat": TableSpec(layout=(("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),)),
        "OnKillAchievements.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("GameStat", "ref|out", {"key": "GameStats.dat"}),
            )
        ),
        "OneTimeEvents.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
            )
        ),
        "PCBangRewardMicros.dat": TableSpec(
            layout=(("Mtx", "ref|out", {"key": "MtxTypeGameSpecific.dat"}), ("HASH32", "uint"))
        ),
        "PVPTypes.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Ruleset", "ref|out", {"key": "Rulesets.dat"}))
        ),
        "PackExtrasFromStats.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Key0", "ref|out"),
                ("Unknown0", "int"),
            )
        ),
        "PackFormation.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "PackFrequencyNames.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Frequency", "float"),
                ("Text", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "PackModChancesToApply.dat": TableSpec(
            layout=(
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("Chance", "int"),
                ("Guaranteed", "bool"),
            )
        ),
        "PackSizes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "Pacts.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "PantheonPanelLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("X", "int"),
                ("Y", "int"),
                ("IsMajorGod", "bool"),
                ("CoverImage", "ref|string"),
                ("GodName2", "ref|string"),
                ("SelectionImage", "ref|string"),
                ("Effect1_StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Effect1_Values", "ref|list|int"),
                ("Effect2_StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("GodName3", "ref|string"),
                ("Effect3_Values", "ref|list|int"),
                ("Effect3_StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("GodName4", "ref|string"),
                ("Effect4_StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Effect4_Values", "ref|list|int"),
                ("GodName1", "ref|string"),
                ("Effect2_Values", "ref|list|int"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("IsDisabled", "bool"),
                ("AchievementItems", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("LeagueQuestFlag1", "int"),
                ("LeagueQuestFlag2", "int"),
                ("LeagueQuestFlag3", "int"),
                ("DowngradeFlag1", "ref|out", {"key": "QuestFlags.dat"}),
                ("DowngradeFlag2", "ref|out", {"key": "QuestFlags.dat"}),
                ("DowngradeFlag3", "ref|out", {"key": "QuestFlags.dat"}),
            )
        ),
        "PantheonSouls.dat": TableSpec(
            layout=(
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("CapturedVessel", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("QuestFlagUpgrade", "ref|out", {"key": "QuestFlags.dat"}),
                ("CapturedMonster", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("PanelLayout", "ref|out", {"key": "PantheonPanelLayout.dat"}),
                ("CapturedMonsterDescription", "ref|string"),
                ("Unknown0", "int"),
                ("QuestFlagDowngrade", "ref|out", {"key": "QuestFlags.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="BaseItemTypesKey", fields=("CapturedVessel",), alias=True),
                VirtualField(name="MonsterVarietiesKey", fields=("CapturedMonster",), alias=True),
                VirtualField(name="PantheonPanelLayoutKey", fields=("PanelLayout",), alias=True),
                VirtualField(
                    name="BossDescription", fields=("CapturedMonsterDescription",), alias=True
                ),
                VirtualField(name="WorldAreasKey", fields=("WorldArea",), alias=True),
            ),
        ),
        "PassiveJewelArt.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("SocketedImage", "ref|string"),
                ("SocketedImageLarge", "ref|string"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
            )
        ),
        "PassiveJewelNodeModifyingStats.dat": TableSpec(
            layout=(
                ("JwelStat", "ref|out", {"key": "Stats.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "PassiveJewelRadii.dat": TableSpec(
            layout=(
                ("ID", "ref|string"),
                ("RingOuterRadius", "int"),
                ("RingInnerRadius", "int"),
                ("Radius", "int"),
                ("ClientString", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "PassiveJewelRadiiArt.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Circle1", "ref|string"),
                ("Circle2", "ref|string"),
                ("Glow", "ref|string"),
            )
        ),
        "PassiveJewelSlots.dat": TableSpec(
            layout=(
                ("Slot", "ref|out", {"key": "PassiveSkills.dat"}),
                ("ClusterJewelSize", "ref|out", {"key": "PassiveTreeExpansionJewelSizes.dat"}),
                ("ClusterIndex", "int"),
                ("ReplacesSlot", "ref|generic", {"key": "PassiveJewelSlots.dat"}),
                ("ProxySlot", "ref|out", {"key": "PassiveSkills.dat"}),
                ("StartIndices", "ref|list|int"),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
            )
        ),
        "PassiveOverrideLimits.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Description", "ref|string"), ("Flag0", "bool"))
        ),
        "PassiveSkillFilterCatagories.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Name", "ref|string"))
        ),
        "PassiveSkillFilterOptions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("FilterCatagory", "ref|out", {"key": "PassiveSkillFilterCatagories.dat"}),
                ("Name", "ref|string"),
                ("Unknown0", "ref|string"),
            )
        ),
        "PassiveSkillMasteryArt.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("InactiveIcon", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("ActiveIcon", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("ActiveEffectImage", "ref|string"),
            )
        ),
        "PassiveSkillMasteryEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("HASH16", "ushort"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Stat1Value", "int"),
                ("Stat2Value", "int"),
                ("Stat3Value", "int"),
                ("AchievementItem", "ref|out", {"key": "AchievementItems.dat"}),
                ("GrantedEffect", "ref|out", {"key": "GrantedEffectsPerLevel.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="StatValues", fields=("Stat1Value", "Stat2Value", "Stat3Value")),
                VirtualField(name="StatsZip", fields=("Stats", "StatValues"), zip=True),
                VirtualField(name="StatsKeys", fields=("Stats",), alias=True),
            ),
        ),
        "PassiveSkillMasteryGroups.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MasteryEffects", "ref|list|ref|out", {"key": "PassiveSkillMasteryEffects.dat"}),
                ("Flag0", "bool"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("MasteryCountStat", "ref|out", {"key": "Stats.dat"}),
                ("Art", "ref|out", {"key": "PassiveSkillMasteryArt.dat"}),
            )
        ),
        "PassiveSkillOverrideTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("CounterStat", "ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "PassiveSkillOverrides.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("NodeIcon", "ref|string"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("HASH16", "int"),
                ("PassiveBG", "ref|string"),
                ("Effect", "ref|out", {"key": "GrantedEffectsPerLevel.dat"}),
                ("Type", "ref|out", {"key": "PassiveSkillOverrideTypes.dat"}),
                ("Limit", "ref|out", {"key": "PassiveOverrideLimits.dat"}),
                ("RequiresAdjacent", "int"),
                ("MaxAdjacent", "int"),
                ("AllocatedPassiveSkill", "ref|out", {"key": "PassiveSkills.dat"}),
                ("TattooBlockingPassive", "ref|list|ref|out", {"key": "PassiveSkills.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="PassiveSkillOverrideTypesKey", fields=("Type",), alias=True),
                VirtualField(
                    name="AllocatedPassiveSkillKey", fields=("AllocatedPassiveSkill",), alias=True
                ),
            ),
        ),
        "PassiveSkillStatCategories.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Name", "ref|string"))
        ),
        "PassiveSkillTattooTargetSets.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Set", "ref|list|int"),
                ("Name", "ref|string"),
                ("Qualifier", "ref|string"),
            )
        ),
        "PassiveSkillTattoos.dat": TableSpec(
            layout=(
                ("Tattoo", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Override", "ref|out", {"key": "PassiveSkillOverrides.dat"}),
                ("Set", "ref|out", {"key": "PassiveSkillTattooTargetSets.dat"}),
                ("Tribe", "int"),
                ("OverrideType", "ref|out", {"key": "PassiveSkillOverrideTypes.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="BaseItemTypesKey", fields=("Tattoo",), alias=True),
                VirtualField(
                    name="PassiveSkillOverrideTypesKey", fields=("OverrideType",), alias=True
                ),
            ),
        ),
        "PassiveSkillTreeConnectionArt.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Normal", "ref|string"),
                ("Intermediate2", "ref|string"),
                ("Intermediate", "ref|string"),
                ("Active", "ref|string"),
                ("Mask", "ref|string"),
                ("Ornament1", "ref|string"),
                ("Ornament2", "ref|string"),
            )
        ),
        "PassiveSkillTreeConnectionArtDescriptions.dat": TableSpec(
            layout=(
                ("ConnectionArt", "ref|out", {"key": "PassiveSkillTreeConnectionArt.dat"}),
                ("Unknown0", "float"),
                ("Unknown1", "float"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "PassiveSkillTreeGroupBackgroundArt.dat": TableSpec(
            layout=(
                ("Unknown0", "ref|string"),
                ("Small", "ref|string"),
                ("SmallBlank", "ref|string"),
                ("Medium", "ref|string"),
                ("MediumBlank", "ref|string"),
                ("Large", "ref|string"),
                ("LargeBlank", "ref|string"),
            )
        ),
        "PassiveSkillTreeNodeFrameArt.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Normal", "ref|string"),
                ("CanAllocate", "ref|string"),
                ("Active", "ref|string"),
                ("Mask", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Header", "ref|string"),
            )
        ),
        "PassiveSkillTreeNodeSounds.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Key2", "ref|out"),
            )
        ),
        "PassiveSkillTreeTutorial.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("CharactersKey", "ref|out", {"key": "Characters.dat"}),
                ("PassiveChoiceA", "ref|out", {"key": "PassiveSkills.dat"}),
                ("ChoiceA_Description", "ref|string"),
                ("ChoiceB_Description", "ref|string"),
                ("PassiveChoiceB", "ref|out", {"key": "PassiveSkills.dat"}),
                ("ChoiceA_PassiveTreeURL", "ref|string"),
                ("ChoiceB_PassiveTreeURL", "ref|string"),
                ("NotableChoiceA", "ref|out", {"key": "PassiveSkills.dat"}),
                ("NotableChoiceB", "ref|out", {"key": "PassiveSkills.dat"}),
            )
        ),
        "PassiveSkillTreeUIArt.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Flag0", "bool"),
                ("BackgroundArt", "ref|out", {"key": "PassiveSkillTreeGroupBackgroundArt.dat"}),
                ("PassiveFrame", "ref|out", {"key": "PassiveSkillTreeNodeFrameArt.dat"}),
                ("NotableFrame", "ref|out", {"key": "PassiveSkillTreeNodeFrameArt.dat"}),
                ("KeystoneFrame", "ref|out", {"key": "PassiveSkillTreeNodeFrameArt.dat"}),
                ("ConnectionArt", "ref|out", {"key": "PassiveSkillTreeConnectionArt.dat"}),
                ("StartFrame", "ref|out", {"key": "PassiveSkillTreeNodeFrameArt.dat"}),
                ("Key0", "ref|out", {"key": "PassiveSkillTreeNodeFrameArt.dat"}),
                ("JewelFrame", "ref|out", {"key": "PassiveSkillTreeNodeFrameArt.dat"}),
                ("Unknown0", "ref|string"),
            )
        ),
        "PassiveSkillTreeUIArtAscendancy.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("StartNode", "ref|string"),
                ("PassiveFrameNormal", "ref|string"),
                ("PassiveFrameCanAllocate", "ref|string"),
                ("PassiveFrameActive", "ref|string"),
                ("PassiveFrameMask", "ref|string"),
                ("NotableFrameNormal", "ref|string"),
                ("NotableFrameCanAllocate", "ref|string"),
                ("NotableFrameActive", "ref|string"),
                ("NotableFrameMask", "ref|string"),
                ("SocketFrameNormal", "ref|string"),
                ("SocketFrameCanAllocate", "ref|string"),
                ("SocketFrameActive", "ref|string"),
                ("SocketFrameMask", "ref|string"),
            )
        ),
        "PassiveSkillTrees.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Unknown3", "float"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Flag8", "bool"),
                ("Flag9", "bool"),
                ("Flag10", "bool"),
                ("Name", "ref|out", {"key": "ClientStrings.dat"}),
                ("UIArt", "ref|out", {"key": "PassiveSkillTreeUIArt.dat"}),
                ("PassiveSkillGraph", "ref|string"),
                ("Key0", "ref|out", {"key": "PassiveSkillTreeUIArt.dat"}),
                ("Key1", "ref|out", {"key": "PassiveSkillTreeUIArt.dat"}),
            )
        ),
        "PassiveSkillVariantTypes.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Flag0", "bool"), ("Flag1", "bool"))
        ),
        "PassiveSkillVariants.dat": TableSpec(
            layout=(
                ("Type", "ref|out", {"key": "PassiveSkillVariantTypes.dat"}),
                ("Variant", "ref|out", {"key": "PassiveSkills.dat"}),
            )
        ),
        "PassiveSkills.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Icon_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Stat1Value", "int"),
                ("Stat2Value", "int"),
                ("Stat3Value", "int"),
                ("Stat4Value", "int"),
                (
                    "PassiveSkillGraphId",
                    "ushort",
                    {"description": "Id used by PassiveSkillGraph.psg"},
                ),
                ("Name", "ref|string"),
                ("Characters", "ref|list|ref|out", {"key": "Characters.dat"}),
                ("IsKeystone", "bool"),
                ("IsNotable", "bool"),
                ("FlavourText", "ref|string"),
                ("IsJustIcon", "bool"),
                ("AchievementItem", "ref|out", {"key": "AchievementItems.dat"}),
                ("IsJewelSocket", "bool"),
                ("AscendancyKey", "ref|out", {"key": "Ascendancy.dat"}),
                ("IsAscendancyStartingNode", "bool"),
                ("ReminderStrings", "ref|list|ref|out", {"key": "ReminderText.dat"}),
                ("SkillPointsGranted", "int"),
                ("IsMultipleChoice", "bool"),
                ("IsMultipleChoiceOption", "bool"),
                ("Stat5Value", "int"),
                ("PassiveSkillBuffs", "ref|list|ref|out", {"key": "BuffTemplates.dat"}),
                ("GrantedEffectsPerLevel", "ref|out", {"key": "GrantedEffectsPerLevel.dat"}),
                ("IsAnointmentOnly", "bool"),
                ("Unknown0", "int"),
                ("IsExpansion", "bool"),
                ("IsProxyPassive", "bool"),
                (
                    "SkillType",
                    "int",
                    {
                        "enum": "PASSIVE_SKILL_TYPES",
                        "description": "0: Character, 1: Atlas, 2: Genesis",
                    },
                ),
                ("MasteryGroup", "ref|out", {"key": "PassiveSkillMasteryGroups.dat"}),
                ("AtlasGroup", "ref|out", {"key": "AtlasPassiveSkillTreeGroupType.dat"}),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("NameHardmode", "ref|string"),
                ("HasHardmodeAlternate", "bool"),
                ("Stat1ValueHardmode", "int"),
                ("Stat2ValueHardmode", "int"),
                ("Stat3ValueHardmode", "int"),
                ("Stat4ValueHardmode", "int"),
                ("Stat5ValueHardmode", "int"),
                ("StatsHardmode", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("SkillPointsGrantedHardmode", "int"),
                ("BuffsHardmode", "ref|list|ref|out", {"key": "BuffTemplates.dat"}),
                ("IsAtlasWormhole", "bool"),
                ("DescendancyKey", "ref|out", {"key": "Descendancy.dat"}),
                (
                    "GrantedEffectsPerLevelHardmode",
                    "ref|out",
                    {"key": "GrantedEffectsPerLevel.dat"},
                ),
                ("BrequelSubTree", "ref|out", {"key": "BrequelPassiveSubTrees.dat"}),
                ("IsBrequelStartingNode", "bool"),
                ("Flag0", "bool"),
                ("IsBrequelWomb", "bool"),
                ("Flag1", "bool"),
                ("Unknown1", "int"),
                ("VariantType", "ref|out", {"key": "PassiveSkillVariantTypes.dat"}),
                ("AtlasSubTree", "ref|out", {"key": "AtlasPassiveSkillSubTrees.dat"}),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("UIArt", "ref|out", {"key": "PassiveSkillTreeUIArt.dat"}),
            ),
            virtual_fields=(
                VirtualField(
                    name="StatValues",
                    fields=("Stat1Value", "Stat2Value", "Stat3Value", "Stat4Value", "Stat5Value"),
                ),
                VirtualField(name="StatsZip", fields=("Stats", "StatValues"), zip=True),
                VirtualField(
                    name="StatValuesHardmode",
                    fields=(
                        "Stat1ValueHardmode",
                        "Stat2ValueHardmode",
                        "Stat3ValueHardmode",
                        "Stat4ValueHardmode",
                        "Stat5ValueHardmode",
                    ),
                ),
                VirtualField(
                    name="StatsHardmodeZip",
                    fields=("StatsHardmode", "StatValuesHardmode"),
                    zip=True,
                ),
                VirtualField(name="ReminderTextKeys", fields=("ReminderStrings",), alias=True),
                VirtualField(name="StatsKeys", fields=("Stats",), alias=True),
                VirtualField(name="CharactersKeys", fields=("Characters",), alias=True),
                VirtualField(name="AchievementItemsKey", fields=("AchievementItem",), alias=True),
                VirtualField(
                    name="PassiveSkillBuffsKeys", fields=("PassiveSkillBuffs",), alias=True
                ),
                VirtualField(
                    name="GrantedEffectsPerLevelKey", fields=("GrantedEffectsPerLevel",), alias=True
                ),
            ),
        ),
        "PassiveTreeExpansionJewelSizes.dat": TableSpec(
            layout=(("Name", "ref|string", {"unique": True}),)
        ),
        "PassiveTreeExpansionJewels.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                (
                    "PassiveTreeExpansionJewelSizesKey",
                    "ref|out",
                    {"key": "PassiveTreeExpansionJewelSizes.dat"},
                ),
                ("MinNodes", "int"),
                ("MaxNodes", "int"),
                ("SmallIndices", "ref|list|int"),
                ("NotableIndices", "ref|list|int"),
                ("SocketIndices", "ref|list|int"),
                ("TotalIndices", "int"),
            )
        ),
        "PassiveTreeExpansionSkills.dat": TableSpec(
            layout=(
                ("PassiveSkillsKey", "ref|out", {"key": "PassiveSkills.dat"}),
                ("Mastery_PassiveSkillsKey", "ref|out", {"key": "PassiveSkills.dat"}),
                ("TagsKey", "ref|out", {"key": "Tags.dat"}),
                (
                    "PassiveTreeExpansionJewelSizesKey",
                    "ref|out",
                    {"key": "PassiveTreeExpansionJewelSizes.dat"},
                ),
            )
        ),
        "PassiveTreeExpansionSpecialSkills.dat": TableSpec(
            layout=(
                ("PassiveSkillsKey", "ref|out", {"key": "PassiveSkills.dat"}),
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "Pet.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True, "file_path": True, "file_ext": ".ot, .otc"}),
                ("MtxTypeGameSpecificKey", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("HASH32", "uint"),
                ("HASH16", "ushort"),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Keys0", "ref|list|ref|out"),
                ("HideoutCategory", "ref|out", {"key": "HideoutDoodadCategory.dat"}),
                ("Skills", "ref|list|ref|out", {"key": "GrantedEffectsPerLevel.dat"}),
                ("Unknown1", "int"),
                ("Key0", "ref|out"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("MiscObject", "ref|out", {"key": "MiscObjects.dat"}),
                ("DropEffect", "ref|out", {"key": "DropEffects.dat"}),
            )
        ),
        "PlayerBuffsFromMapStats.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("BuffTemplate", "ref|list|ref|out", {"key": "BuffTemplates.dat"}),
            )
        ),
        "PlayerConditions.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BuffDefinitionsKeys", "ref|list|ref|out", {"key": "BuffDefinitions.dat"}),
                ("Flag0", "bool"),
                ("BuffStacks", "int"),
                ("CharactersKey", "ref|out", {"key": "Characters.dat"}),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Flag1", "bool"),
                ("StatValue", "int"),
                ("BaseItemType", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag2", "bool"),
            )
        ),
        "PlayerTradeWhisperFormats.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Whisper", "ref|string"),
                ("InStash", "bool"),
                ("IsPriced", "bool"),
            )
        ),
        "PortalAudio.dat": TableSpec(
            layout=(
                ("Event", "ref|out", {"key": "PortalAudioEvents.dat"}),
                ("PortalVariation", "ref|out", {"key": "MicrotransactionPortalVariations.dat"}),
                ("NPCAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "PortalAudioEvents.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Unknown0", "int"))
        ),
        "PreloadFromStats.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("Animation", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Object", "ref|list|ref|out", {"key": "MiscObjects.dat"}),
                ("BuffVisual", "ref|list|ref|out", {"key": "BuffVisuals.dat"}),
                ("EffectPack", "ref|list|ref|out", {"key": "MiscEffectPacks.dat"}),
                ("Unknown0", "int"),
                ("GroundEffectTypes", "ref|list|ref|out", {"key": "GroundEffectTypes.dat"}),
            )
        ),
        "PreloadGroups.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}),)),
        "PrimordialBossLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int")),
            virtual_fields=(
                VirtualField(name="AreaLevel", fields=("Level",), alias=True),
                VirtualField(name="Scale", fields=("MoreLife",), alias=True),
            ),
        ),
        "Projectiles.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True, "file_path": True, "file_ext": ".ot, .otc"}),
                ("AOFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("LoopAnimationIds", "ref|list|ref|string"),
                ("ImpactAnimationIds", "ref|list|ref|string"),
                (
                    "ProjectileSpeed",
                    "int",
                    {
                        "description": "Raw speed. The client multiplies this by 0.092 to get world units per second"
                    },
                ),
                (
                    "UseTargetLocation",
                    "bool",
                    {"description": "Projectile ends at point where user clicks on the screen"},
                ),
                ("CollisionRadius", "int"),
                ("RandomizeVisualRotationOnSpawn", "bool"),
                ("Flag0", "bool"),
                ("InheritsFrom", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("Unknown0", "int"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                (
                    "CollisionCandidateRadius",
                    "int",
                    {"description": "Wider radius used to find collision candidates"},
                ),
                ("ApplyProjectileSpeedToAuxiliarySpeed", "bool"),
                ("AuxiliarySpeedCannotBeBelowBase", "bool"),
                ("Stuck_AOFile", "ref|list|ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Bounce_AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("MiscAnimatedFlash", "ref|out", {"key": "MiscAnimated.dat"}),
                ("MiscAnimatedArrowNova", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("VisualScaleMinPercent", "int"),
                ("VisualScaleMaxPercent", "int"),
                ("MiscEffectPackArtVariation", "int"),
                ("FizzleAnimationNames", "ref|list|ref|string"),
                ("InheritOwnerVisualScale", "bool"),
                ("CollisionBehaviourFlags", "ref|list|int"),
                ("Unknown7", "ref|string"),
            )
        ),
        "ProjectilesArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Variant", "int"),
                ("Projectiles", "ref|list|ref|out", {"key": "Projectiles.dat"}),
                ("Unknown0", "int"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
            ),
            virtual_fields=(VirtualField(name="Projectile", fields=("Id",), alias=True),),
        ),
        "Quest.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Act", "int"),
                ("Name", "ref|string"),
                ("Icon_DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("QuestId", "int"),
                ("Flag0", "bool"),
                ("Type", "ref|out", {"key": "QuestType.dat"}),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                ("TrackerGroup", "ref|out", {"key": "QuestTrackerGroup.dat"}),
                ("Flag1", "bool"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
            )
        ),
        "QuestAchievements.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("QuestFlags", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Data0", "ref|list|int"),
                ("AchievementItems", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("NPCs", "ref|list|ref|out", {"key": "NPCs.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "QuestFlags.dat": TableSpec(layout=(("Id", "ref|string"), ("HASH32", "uint"))),
        "QuestItems.dat": TableSpec(
            layout=(
                ("Item", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("TriggeredQuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Key0", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|byte"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("HelpText", "ref|out", {"key": "ClientStrings.dat"}),
                ("Description", "ref|out", {"key": "ClientStrings.dat"}),
                ("Script", "ref|string"),
                ("Key1", "ref|out"),
                ("Key2", "ref|out"),
                ("Unknown1", "int"),
            )
        ),
        "QuestRewardOffers.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("QuestKey", "ref|out", {"key": "Quest.dat"}),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("RewardWindowTake", "ref|out", {"key": "ClientStrings.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("RewardWindowTitle", "ref|out", {"key": "ClientStrings.dat"}),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Key0", "ref|out"),
            )
        ),
        "QuestRewards.dat": TableSpec(
            layout=(
                ("RewardOffer", "ref|out", {"key": "QuestRewardOffers.dat"}),
                ("Unknown0", "int"),
                ("Characters", "ref|list|ref|out", {"key": "Characters.dat"}),
                ("Reward", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("RewardLevel", "int"),
                ("Key0", "ref|out"),
                ("Unknown1", "int"),
                ("Unknown2", "ref|string"),
                ("Data0", "ref|list|byte"),
                ("RewardStack", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Archetypes", "ref|list|ref|out", {"key": "Archetypes.dat"}),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Keys0", "ref|list|ref|out"),
                ("Unknown5", "int"),
                ("Key1", "ref|out"),
                ("Unknown6", "int"),
                ("Data1", "ref|list|byte"),
            )
        ),
        "QuestStates.dat": TableSpec(
            layout=(
                ("Quest", "ref|out", {"key": "Quest.dat"}),
                ("Order", "int"),
                ("FlagsPresent", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("FlagsMissing", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Text", "ref|string"),
                ("Flag0", "bool"),
                ("Message", "ref|string"),
                ("MapPinsKeys1", "ref|list|ref|out", {"key": "MapPins.dat"}),
                ("Unknown0", "int"),
                ("MapPinsTexts", "ref|list|ref|string"),
                ("MapPinsKeys2", "ref|list|ref|out", {"key": "MapPins.dat"}),
                ("Area", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Flag1", "bool"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Unknown1", "int"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Unknown2", "ref|string"),
            ),
            virtual_fields=(VirtualField(name="QuestKey", fields=("Quest",), alias=True),),
        ),
        "QuestStaticRewards.dat": TableSpec(
            layout=(
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown0", "int"),
                ("StatsKeys", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("QuestKey", "ref|out", {"key": "Quest.dat"}),
                ("Unknown1", "int"),
                ("ClientStringsKey", "ref|out", {"key": "ClientStrings.dat"}),
                ("Unknown2", "int"),
                ("StatValuesHardmode", "ref|list|int"),
                ("ClientStringHardmode", "ref|out", {"key": "ClientStrings.dat"}),
                ("Flag0", "bool"),
            )
        ),
        "QuestTrackerGroup.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("QuestType", "ref|out", {"key": "QuestType.dat"}),
            )
        ),
        "QuestType.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Data0", "ref|list|int"))
        ),
        "RaceRewardToMicro.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                ("HASH32", "uint"),
            )
        ),
        "RaceTimes.dat": TableSpec(
            layout=(
                ("RacesKey", "ref|out", {"key": "Races.dat"}),
                ("Index", "int"),
                ("StartUNIXTime", "int"),
                ("EndUNIXTime", "int"),
            )
        ),
        "Races.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Mods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "ref|string"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Area", "ref|list|ref|out", {"key": "WorldAreas.dat"}),
                ("Flag0", "bool"),
                ("Unknown4", "int"),
                ("Data0", "ref|list|int"),
                ("ModFamily", "ref|list|ref|out", {"key": "ModFamily.dat"}),
            )
        ),
        "RareMonsterLifeScalingPerLevel.dat": TableSpec(layout=(("Level", "int"), ("Life", "int"))),
        "Rarity.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MinMods", "int"),
                ("MaxMods", "int"),
                ("Unknown0", "int"),
                ("MaxPrefix", "int"),
                ("Unknown1", "int"),
                ("MaxSuffix", "int"),
                ("Color", "ref|string"),
                ("Text", "ref|string"),
            )
        ),
        "Realms.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Server", "ref|list|ref|string"),
                ("IsEnabled", "bool"),
                ("Server2", "ref|list|ref|string"),
                ("ShortName", "ref|string"),
                ("Data0", "ref|list|ref|generic", {"key": "Realms.dat"}),
                ("Unknown0", "ref|generic", {"key": "Realms.dat"}),
                ("Unknown1", "int"),
                ("IsGammaRealm", "bool"),
                ("SpeedtestUrl", "ref|list|ref|string"),
            )
        ),
        "RecipeUnlockDisplay.dat": TableSpec(
            layout=(
                ("RecipeId", "int", {"unique": True}),
                ("Description", "ref|string"),
                (
                    "CraftingItemClassCategoriesKeys",
                    "ref|list|ref|out",
                    {"key": "CraftingItemClassCategories.dat"},
                ),
                ("UnlockDescription", "ref|string"),
                ("Rank", "int"),
                ("UnlockArea", "ref|out", {"key": "WorldAreas.dat"}),
            )
        ),
        "RecipeUnlockObjects.dat": TableSpec(
            layout=(
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("InheritsFrom", "ref|string", {"file_path": True, "file_ext": ".ot, .otc"}),
                ("RecipeId", "int"),
            )
        ),
        "RecombinableClasses.dat": TableSpec(
            layout=(("Id", "ref|out", {"key": "ItemClasses.dat"}), ("Unknown0", "int"))
        ),
        "RelicInventoryLayout.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Requirement", "ref|string"),
            )
        ),
        "RelicItemEffectVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Unknown0", "int"),
            )
        ),
        "ReminderText.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("TextHardmode", "ref|string"),
            )
        ),
        "RitualBalancePerLevel.dat": TableSpec(
            layout=(
                ("MinLevel", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "float"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
            )
        ),
        "RitualConstants.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Value", "float"))
        ),
        "RitualRuneTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MiscAnimatedKey1", "ref|out", {"key": "MiscAnimated.dat"}),
                ("SpawnWeight", "int"),
                ("LevelMin", "int"),
                ("LevelMax", "int"),
                ("BuffDefinitionsKey", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("BuffStatValues", "ref|list|int"),
                ("SpawnPatterns", "ref|list|ref|out", {"key": "RitualSpawnPatterns.dat"}),
                ("ModsKey", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("MiscAnimatedKey2", "ref|out", {"key": "MiscAnimated.dat"}),
                ("EnvironmentsKey", "ref|out", {"key": "Environments.dat"}),
                ("Unknown0", "int"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("Type", "ref|string"),
                ("Description", "ref|string"),
                ("DaemonSpawningDataKey", "ref|out", {"key": "DaemonSpawningData.dat"}),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
            )
        ),
        "RitualSetKillAchievements.dat": TableSpec(
            layout=(
                ("Achievement", "ref|out", {"key": "AchievementItems.dat"}),
                ("KillBosses", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "RitualSpawnPatterns.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("SpawnOrder", "ref|list|ref|string"),
                ("Flag0", "bool"),
            )
        ),
        "RogueExileGiants.dat": TableSpec(
            layout=(("Id", "ref|out", {"key": "MonsterVarieties.dat", "unique": True}),)
        ),
        "RogueExileLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int")),
            virtual_fields=(VirtualField(name="AdditionalLife", fields=("MoreLife",), alias=True),),
        ),
        "RogueExiles.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Flag0", "bool"),
                ("Key0", "ref|out"),
            )
        ),
        "Rulesets.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Data0", "ref|list|ref|generic", {"key": "Rulesets.dat"}),
                ("Data1", "ref|list|byte"),
                ("Unknown0", "ref|string"),
            )
        ),
        "RunicCircles.dat": TableSpec(
            layout=(
                ("Unknown0", "ref|string"),
                ("Unknown1", "int"),
                ("Data0", "ref|list|int"),
                ("Unknown2", "int"),
            )
        ),
        "SafehouseBYOCrafting.dat": TableSpec(
            layout=(
                ("BetrayalJobsKey", "ref|out", {"key": "BetrayalJobs.dat"}),
                ("BetrayalTargetsKey", "ref|out", {"key": "BetrayalTargets.dat"}),
                ("Rank", "int"),
                ("Craft", "ref|out", {"key": "BYOCrafting.dat"}),
            )
        ),
        "SafehouseCraftingSpreeCurrencies.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("HasSpecificBaseItem", "bool"),
            )
        ),
        "SafehouseCraftingSpreeType.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Currencies", "ref|list|ref|out", {"key": "SafehouseCraftingSpreeCurrencies.dat"}),
                ("CurrencyCount", "ref|list|int"),
                ("Keys0", "ref|list|ref|out"),
                ("Disabled", "bool"),
                ("ItemClassText", "ref|string"),
                ("Unknown0", "int"),
            )
        ),
        "SalvageBoxes.dat": TableSpec(
            layout=(
                ("MtxType", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
            )
        ),
        "SanctumAirlocks.dat": TableSpec(
            layout=(
                ("Floor", "ref|out", {"key": "SanctumFloors.dat"}),
                ("Unknown0", "int"),
                ("Data0", "ref|list|int"),
                ("Area1", "ref|out", {"key": "WorldAreas.dat"}),
                ("Area2", "ref|out", {"key": "WorldAreas.dat"}),
            )
        ),
        "SanctumDefenceIcons.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("DefenceIcon", "ref|string"),
                ("DefenceBrokenIcon", "ref|string"),
                ("BrokenStat", "ref|out", {"key": "Stats.dat"}),
                ("Description", "ref|string"),
            )
        ),
        "SanctumDeferredRewardCategories.dat": TableSpec(
            layout=(
                ("Item", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("NamePlural", "ref|string"),
                ("ScriptReward", "ref|string"),
            )
        ),
        "SanctumDeferredRewards.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("DeferralIcon", "ref|string"),
                ("DeferralCategory", "ref|out", {"key": "SanctumPersistentEffectCategories.dat"}),
                ("RewardCategory", "ref|out", {"key": "SanctumDeferredRewardCategories.dat"}),
                ("Count", "int"),
            )
        ),
        "SanctumFloors.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Area", "ref|out", {"key": "WorldAreas.dat"}),
                ("Title", "ref|out", {"key": "ClientStrings.dat"}),
                ("RoomIcon", "ref|string"),
                ("BossIcon", "ref|string"),
                ("Description", "ref|string"),
                ("Summary", "ref|out", {"key": "ClientStrings.dat"}),
                ("Itemised", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "SanctumFodderLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "SanctumLifeScalingPerLevel.dat": TableSpec(layout=(("Level", "int"), ("MoreLife", "int"))),
        "SanctumPersistentEffectCategories.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Frame", "ref|string"),
                ("Popup", "ref|string"),
                ("Glow", "ref|string"),
                ("Curse", "bool"),
                ("Boon", "bool"),
                ("Icon", "ref|string"),
                ("Name", "ref|string"),
                ("Deferral", "bool"),
            )
        ),
        "SanctumPersistentEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatValues", "ref|list|int"),
                ("Name", "ref|string"),
                ("Icon", "ref|string"),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("EffectCategory", "ref|out", {"key": "SanctumPersistentEffectCategories.dat"}),
                ("NextEffect", "ref|generic", {"key": "SanctumPersistentEffects.dat"}),
                ("Unknown1", "ref|string"),
                ("BoonDesc", "ref|string"),
                ("CurseDesc", "ref|string"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Flag1", "bool"),
                (
                    "ConditionalAchievement",
                    "ref|list|ref|out",
                    {"key": "ConditionalAchievements.dat"},
                ),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("FirstEffect", "ref|generic", {"key": "SanctumPersistentEffects.dat"}),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("HASH16", "int"),
            )
        ),
        "SanctumRoomTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("QuestFlagEnter", "ref|out", {"key": "SessionQuestFlags.dat"}),
                ("QuestFlagComplete", "ref|out", {"key": "SessionQuestFlags.dat"}),
                ("Flag2", "bool"),
                ("Icon", "ref|string"),
                ("Flag3", "bool"),
                ("Description", "ref|string"),
                ("Data0", "ref|list|ref|string"),
                ("Rooms", "ref|list|ref|out", {"key": "SanctumRooms.dat"}),
                ("Unknown0", "ref|string"),
                ("Flag4", "bool"),
            )
        ),
        "SanctumRooms.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ArmFile", "ref|string"),
                ("RoomType", "ref|out", {"key": "SanctumRoomTypes.dat"}),
                ("Script", "ref|string"),
                ("Floor", "ref|out", {"key": "SanctumFloors.dat"}),
                ("Area", "ref|out", {"key": "WorldAreas.dat"}),
            )
        ),
        "SanctumSelectionDisplayOverride.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Reward", "ref|string"),
                ("Icon", "ref|string"),
                ("Downside", "ref|string"),
                ("Item", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Count", "int"),
                ("RewardCategory", "ref|out", {"key": "SanctumDeferredRewardCategories.dat"}),
            )
        ),
        "ScarabTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Tag", "ref|out", {"key": "Tags.dat"}),
                ("DisableDrops", "ref|out", {"key": "Stats.dat"}),
                ("MoreLikely", "ref|out", {"key": "Stats.dat"}),
                ("Count", "ref|out", {"key": "Stats.dat"}),
                ("Key0", "ref|out"),
            )
        ),
        "Scarabs.dat": TableSpec(
            layout=(
                ("Type", "ref|out", {"key": "ScarabTypes.dat"}),
                ("Items", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "ScoutingReports.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("MinMapTier", "int"),
            )
        ),
        "SentinelCraftingCurrency.dat": TableSpec(
            layout=(("Currency", "ref|out", {"key": "BaseItemTypes.dat"}), ("Type", "int"))
        ),
        "SentinelDroneInventoryLayout.dat": TableSpec(
            layout=(
                ("DroneType", "ref|out", {"key": "DroneTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "SentinelPassiveStats.dat": TableSpec(
            layout=(
                ("Key0", "ref|out", {"key": "Stats.dat"}),
                ("Key1", "ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "SentinelPassiveTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("DefaultIcon", "ref|string"),
                ("ActiveIcon", "ref|string"),
                ("DroneType", "ref|out", {"key": "DroneTypes.dat"}),
                ("Unknown0", "int"),
            )
        ),
        "SentinelPassives.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("HASH16", "int"),
                ("Unknown0", "ref|string"),
                ("Stats", "ref|list|ref|out", {"key": "SentinelPassiveStats.dat"}),
                ("Data0", "ref|list|int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("PassiveType", "ref|out", {"key": "SentinelPassiveTypes.dat"}),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
            )
        ),
        "SentinelPowerExpLevels.dat": TableSpec(layout=(("Unknown0", "int"), ("Unknown1", "int"))),
        "SentinelStorageLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("StoredItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("DroneType", "ref|out", {"key": "DroneTypes.dat"}),
                ("Flag0", "bool"),
                ("TabIcon", "ref|string"),
                ("XOffset", "int"),
                ("YOffset", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("SlotSize", "int"),
                ("Key0", "ref|out", {"key": "ItemClasses.dat"}),
            )
        ),
        "SentinelTaggedMonsterStats.dat": TableSpec(
            layout=(
                ("TaggedStat", "ref|out", {"key": "Stats.dat"}),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
                ("BuffTemplate", "ref|list|ref|out", {"key": "BuffTemplates.dat"}),
                ("RewardType1", "ref|out", {"key": "GenericLeagueRewardTypes.dat"}),
                ("RewardType2", "ref|out", {"key": "GenericLeagueRewardTypes.dat"}),
            )
        ),
        "SessionQuestFlags.dat": TableSpec(
            layout=(("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),)
        ),
        "SettlersLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("MoreLife", "int"))
        ),
        "ShaperApparitionAbility.dat": TableSpec(
            layout=(
                ("Index", "int", {"unique": True}),
                ("GrantedEffect", "ref|out", {"key": "GrantedEffects.dat"}),
                ("Name", "ref|string"),
            )
        ),
        "ShaperGuardians.dat": TableSpec(
            layout=(("Id", "ref|string"), ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}))
        ),
        "ShieldTypes.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Block", "int"),
            )
        ),
        "ShopTag.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("IsCategory", "bool"),
                ("Category", "ref|generic", {"key": "ShopTag.dat"}),
                ("PoE2", "bool"),
                ("Unknown0", "ref|string"),
                ("Guild", "bool"),
                ("Unknown1", "ref|generic", {"key": "ShopTag.dat"}),
                ("Unknown2", "ref|string"),
            )
        ),
        "ShrineSounds.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StereoSoundFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("MonoSoundFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
            )
        ),
        "ShrineVisualArtVariations.dat": TableSpec(
            layout=(
                ("Shrine", "ref|out", {"key": "Shrines.dat", "unique": True}),
                ("Unknown0", "int"),
                ("Visual", "ref|out", {"key": "BuffVisuals.dat"}),
            )
        ),
        "Shrines.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("TimeoutInSeconds", "int"),
                ("ChargesShared", "bool"),
                ("Player_ShrineBuffsKey", "ref|out", {"key": "BuffTemplates.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Monster_ShrineBuffsKey", "ref|out", {"key": "BuffTemplates.dat"}),
                ("SummonMonster_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("SummonPlayer_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown2", "int"),
                ("Duration", "int"),
                ("ShrineSoundsKey", "ref|out", {"key": "ShrineSounds.dat"}),
                ("Flag0", "bool"),
                ("AchievementItemsKeys", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("IsPVPOnly", "bool"),
                ("Flag1", "bool"),
                ("IsLesserShrine", "bool"),
                ("Description", "ref|out", {"key": "ClientStrings.dat"}),
                ("Name", "ref|out", {"key": "ClientStrings.dat"}),
                ("Flag2", "bool"),
                ("Mods", "ref|out", {"key": "Mods.dat"}),
                ("MonsterPacks", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
                ("Key0", "ref|out"),
            )
        ),
        "SigilDisplay.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Active_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("Inactive_StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Inactive_ArtFile", "ref|string"),
                ("Active_ArtFile", "ref|string"),
                ("Frame_ArtFile", "ref|string"),
            )
        ),
        "SingleGroundLaser.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("MiscBeams", "ref|out", {"key": "MiscBeams.dat"}),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "ref|string"),
                ("Flag0", "bool"),
                ("Unknown2", "int"),
                ("Flag1", "bool"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("MiscBeamsPulse", "ref|out", {"key": "MiscBeams.dat"}),
                ("MiscAnimatedPulse", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown5", "int"),
                ("Flag2", "bool"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
            )
        ),
        "SkillArtVariations.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("AnimatedArt", "ref|list|ref|out", {"key": "MiscAnimatedArtVariations.dat"}),
                ("BeamArt", "ref|list|ref|out", {"key": "MiscBeamsArtVariations.dat"}),
                ("EffectPacksArt", "ref|list|ref|out", {"key": "MiscEffectPacksArtVariations.dat"}),
                ("ObjectArt", "ref|list|ref|out", {"key": "MiscObjectsArtVariations.dat"}),
                ("Variants", "ref|list|ref|string"),
                ("BuffVisuals", "ref|list|ref|out", {"key": "BuffVisualsArtVariations.dat"}),
                ("Data0", "ref|list|int"),
                ("ProjectileArt", "ref|list|ref|out", {"key": "ProjectilesArtVariations.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                (
                    "MonsterVarieties",
                    "ref|list|ref|out",
                    {"key": "MonsterVarietiesArtVariations.dat"},
                ),
                ("ActiveSkill", "ref|list|ref|out", {"key": "ActiveSkills.dat"}),
                ("GrantedEffect", "ref|list|ref|out", {"key": "GrantedEffects.dat"}),
                ("Mtx", "ref|list|ref|out", {"key": "MtxTypeGameSpecific.dat"}),
            )
        ),
        "SkillGemGoldPricePerQuality.dat": TableSpec(layout=(("Quality", "int"), ("Price", "int"))),
        "SkillGemInfo.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("VideoURL1", "ref|string"),
                ("SkillGemsKey", "ref|out", {"key": "SkillGems.dat"}),
                ("VideoURL2", "ref|string"),
                ("CharactersKeys", "ref|list|ref|out", {"key": "Characters.dat"}),
            )
        ),
        "SkillGemLevelUpEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StrGemAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("DexGemAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("IntGemAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("OtherGemAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
            )
        ),
        "SkillGems.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("StrengthRequirementPercent", "int"),
                ("DexterityRequirementPercent", "int"),
                ("IntelligenceRequirementPercent", "int"),
                ("VaalVariant_BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("IsVaalVariant", "bool"),
                ("MinionGlobalSkillLevelStat", "ref|out", {"key": "Stats.dat"}),
                ("IsSupport", "bool"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("RegisterPrimaryGrantedEffect", "bool"),
                ("RegisterSecondaryGrantedEffect", "bool"),
                ("AwakenedVariant", "ref|generic", {"key": "SkillGems.dat"}),
                ("RegularVariant", "ref|generic", {"key": "SkillGems.dat"}),
                ("GemColour", "int"),
                ("ItemExperienceType", "ref|out", {"key": "ItemExperienceTypes.dat"}),
                (
                    "MtxSlotTypes",
                    "ref|list|ref|out",
                    {"key": "MicrotransactionSkillGemEffectSlotTypes.dat"},
                ),
                ("GemVariants", "ref|list|ref|out", {"key": "GemEffects.dat"}),
            ),
            virtual_fields=(
                VirtualField(
                    name="ExperienceProgression", fields=("ItemExperienceType",), alias=True
                ),
                VirtualField(name="Str", fields=("StrengthRequirementPercent",), alias=True),
                VirtualField(name="Int", fields=("IntelligenceRequirementPercent",), alias=True),
                VirtualField(name="Dex", fields=("DexterityRequirementPercent",), alias=True),
                VirtualField(name="GemEffects", fields=("GemVariants",), alias=True),
            ),
        ),
        "SkillMineVariations.dat": TableSpec(
            layout=(
                ("SkillMinesKey", "int"),
                ("Unknown0", "int"),
                ("MiscObject", "ref|out", {"key": "MiscObjects.dat"}),
            )
        ),
        "SkillMorphDisplay.dat": TableSpec(
            layout=(
                ("Skill", "ref|out", {"key": "ActiveSkills.dat"}),
                ("BuffDefinitions", "ref|list|ref|out", {"key": "BuffDefinitions.dat"}),
                ("DDSFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Unknown0", "int"),
                ("Overlay", "ref|list|ref|string"),
                ("Unknown1", "int"),
                ("Data0", "ref|list|float"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "SkillSurgeEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("GrantedEffectsKey", "ref|out", {"key": "GrantedEffects.dat"}),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Unknown0", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Flag8", "bool"),
                ("Flag9", "bool"),
                ("Flag10", "bool"),
                ("Data0", "ref|list|byte"),
                ("Unknown1", "int"),
            )
        ),
        "SkillTotemVariations.dat": TableSpec(
            layout=(
                ("SkillTotemsKey", "int"),
                ("TotemSkinId", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "SkillTrapVariations.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("Metadata", "ref|string"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
            )
        ),
        "SkillWeaponEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("VisualEffect", "ref|out", {"key": "ItemVisualEffect.dat"}),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
            )
        ),
        "SocketNotches.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Description", "ref|string"),
                ("RedSocketImage", "ref|string"),
                ("BlueSocketImage", "ref|string"),
                ("GreenSocketImage", "ref|string"),
            )
        ),
        "SocketedItemArtOverrides.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Override", "ref|string"),
            )
        ),
        "SoundEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SoundFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("SoundFile_2D", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("Flag0", "bool"),
                ("Unknown0", "ref|string"),
            )
        ),
        "SpawnAdditionalChestsOrClusters.dat": TableSpec(
            layout=(
                ("StatsKey", "ref|out", {"key": "Stats.dat"}),
                ("ChestsKey", "ref|out", {"key": "Chests.dat"}),
                ("ChestClustersKey", "ref|out", {"key": "ChestClusters.dat"}),
            )
        ),
        "SpawnMonsterOnPackDeathStats.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("Monster", "ref|out", {"key": "MonsterVarieties.dat"}),
            )
        ),
        "SpawnObject.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("MiscObjects", "ref|list|ref|out", {"key": "MiscObjects.dat"}),
                ("Data0", "ref|list|byte"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag0", "bool"),
                ("Unknown8", "ref|string"),
                ("Unknown9", "int"),
                ("Flag1", "bool"),
                ("Unknown10", "int"),
            )
        ),
        "SpecialMapPins.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Icon", "ref|string"),
                ("Unknown0", "int"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("WorldArea", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("HASH16", "ushort"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("HighlightIcon", "ref|string"),
                ("Text", "ref|out", {"key": "ClientStrings.dat"}),
                ("PinText", "ref|out", {"key": "ClientStrings.dat"}),
                ("Unknown2", "int"),
                ("AreaName", "ref|out", {"key": "ClientStrings.dat"}),
            )
        ),
        "SpecialRooms.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("ARMFile", "ref|string", {"file_path": True, "file_ext": ".arm"}),
            )
        ),
        "SpecialTiles.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("TDTFile", "ref|string", {"file_path": True, "file_ext": ".tdt"}),
            )
        ),
        "SpectreOverrides.dat": TableSpec(
            layout=(
                ("Monster", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Spectre", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Keys0", "ref|list|ref|out"),
            )
        ),
        "StampChoice.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Room", "ref|out", {"key": "LakeRooms.dat"}),
                ("Unknown0", "int"),
                ("Effect", "ref|string"),
                ("Icon", "ref|string"),
                ("StampFamily", "ref|out", {"key": "StampFamily.dat"}),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("HASH16", "uint"),
            )
        ),
        "StampFamily.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Unknown0", "int"))
        ),
        "StartingPassiveSkills.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("PassiveSkills", "ref|list|ref|out", {"key": "PassiveSkills.dat"}),
            )
        ),
        "StashAvailabilities.dat": TableSpec(
            layout=(("Id", "int"), ("Unknown0", "int"), ("Message", "ref|string"))
        ),
        "StashTabAffinities.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "StashTabAffinityId.dat"}),
                ("Name", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
            )
        ),
        "StashTabAffinityByBaseItemType.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("StashTabAffinityId", "ref|list|ref|out", {"key": "StashTabAffinityId.dat"}),
            )
        ),
        "StashTabAffinityId.dat": TableSpec(layout=(("Id", "ref|string", {"unique": True}),)),
        "StashType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("StashId", "int"),
                ("Id2", "ref|string"),
                ("StorageSlots", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Icon", "ref|string"),
            )
        ),
        "StashtabAffinityByItemClassCategory.dat": TableSpec(
            layout=(
                (
                    "ItemClassCategory",
                    "ref|out",
                    {"key": "ItemClassCategories.dat", "unique": True},
                ),
                ("StashTabAffinityId", "ref|out", {"key": "StashTabAffinityId.dat"}),
            )
        ),
        "StatDescriptionFunctions.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("TranslationId", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
            )
        ),
        "StatVisuals.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("EPKFiles", "ref|list|ref|string", {"file_path": True, "file_ext": ".epk"}),
                ("Flag0", "bool"),
            )
        ),
        "StaticLifeBarStyle.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("FrameLeftArt", "ref|string"),
                ("FrameMiddleArt", "ref|string"),
                ("FrameRightArt", "ref|string"),
                ("BossOrnamentArt", "ref|string"),
            )
        ),
        "StatisticTrackingMapDeviceLabels.dat": TableSpec(
            layout=(
                ("MapDevice", "ref|out", {"key": "StatisticTrackingMapDevices.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "ref|string"),
            )
        ),
        "StatisticTrackingMapDevices.dat": TableSpec(
            layout=(
                ("Doodad", "ref|out", {"key": "HideoutDoodads.dat"}),
                ("Unknown0", "ref|string"),
                ("IconDefault", "ref|string"),
                ("IconHover", "ref|string"),
                ("IconGlow", "ref|string"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
            )
        ),
        "StatisticTrackingMicrotransactionCounterType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Name", "ref|string"),
            )
        ),
        "StatisticTrackingMicrotransactions.dat": TableSpec(
            layout=(
                (
                    "MtxTypeGameSpecific",
                    "ref|out",
                    {"key": "MtxTypeGameSpecific.dat", "unique": True},
                ),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown0", "int"),
                ("Flag3", "bool"),
            )
        ),
        "StatisticTrackingMicrotransactionsStatistics.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "StatisticTrackingMicrotransactions.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("ItemVisualIdentity", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("Flag0", "bool"),
                ("Icon", "ref|string"),
                ("Flag1", "bool"),
                ("Text", "ref|out", {"key": "ClientStrings.dat"}),
                ("Type", "ref|out", {"key": "StatisticTrackingMicrotransactionCounterType.dat"}),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "Stats.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                (
                    "IsPublic",
                    "bool",
                    {"description": "Sends changes to registered external stat listeners"},
                ),
                ("IsLocal", "bool"),
                ("IsWeaponLocal", "bool"),
                ("Semantics", "int"),
                (
                    "IsParty",
                    "bool",
                    {"description": "Routes changes into the party-visible stat update list"},
                ),
                ("IsVirtual", "bool"),
                ("MainHandAlias_StatsKey", "ref|generic", {"key": "Stats.dat"}),
                ("OffHandAlias_StatsKey", "ref|generic", {"key": "Stats.dat"}),
                (
                    "IsProxied",
                    "bool",
                    {
                        "description": "Propagates changes into child or layered stat containers for recalculation"
                    },
                ),
                ("HASH32", "uint"),
                (
                    "BelongsActiveSkillsKey",
                    "ref|list|ref|string",
                    {"key": "ActiveSkills.dat", "key_id": "Id"},
                ),
                ("Category", "ref|out", {"key": "PassiveSkillStatCategories.dat"}),
                ("Flag0", "bool"),
                (
                    "IsApplyDamageFunctionStat",
                    "bool",
                    {"description": "Marks stats that are registered by ApplyDamageFunctions"},
                ),
                ("IsScalable", "bool"),
                ("ContextFlags", "ref|list|ref|out", {"key": "VirtualStatContextFlags.dat"}),
                ("DotFlag", "ref|list|ref|out", {"key": "VirtualStatContextFlags.dat"}),
            )
        ),
        "StatsAffectingGeneration.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("StatValue", "int"),
                ("Flag0", "bool"),
            )
        ),
        "StatsFromSkillStats.dat": TableSpec(
            layout=(
                ("StatChance", "ref|out", {"key": "Stats.dat"}),
                ("StatGuaranteed", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "Strongboxes.dat": TableSpec(
            layout=(
                ("ChestsKey", "ref|out", {"key": "Chests.dat", "unique": True}),
                ("SpawnWeight", "int"),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("SpawnWeightIncrease", "ref|out", {"key": "Stats.dat"}),
                ("SpawnWeightHardmode", "int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
            )
        ),
        "SuicideExplosion.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("AnimationAlternate", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Unknown0", "int"),
                ("Flag4", "bool"),
            )
        ),
        "SummonedSpecificBarrels.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Chest", "ref|out", {"key": "Chests.dat"}),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Key2", "ref|out"),
                ("Unknown0", "ref|string"),
            ),
            virtual_fields=(VirtualField(name="ChestsKey", fields=("Chest",), alias=True),),
        ),
        "SummonedSpecificMonsters.dat": TableSpec(
            layout=(
                ("Id", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                (
                    "GameObjectRegisterKey",
                    "int",
                    {
                        "description": "Fallback key used to load game-object resources when MonsterVarietiesKey is null"
                    },
                ),
                ("SummonEffect", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Flag2", "bool"),
                ("BuffDefinition", "ref|out", {"key": "BuffDefinitions.dat"}),
                ("BuffVisual", "ref|out", {"key": "BuffVisuals.dat"}),
                ("Unknown2", "int"),
                ("Flag3", "bool"),
                ("Unknown3", "int"),
                ("Unknown4", "ref|string"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Unknown5", "int"),
            )
        ),
        "SummonedSpecificMonstersOnDeath.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown1", "int"),
                ("Flag0", "bool"),
            )
        ),
        "SummonedSpecificMonstersOnDeathStats.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "Stats.dat", "unique": True}),
                ("Monster", "ref|out", {"key": "SummonedSpecificMonstersOnDeath.dat"}),
                ("Flag0", "bool"),
                ("MapStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "SurgeEffects.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Key0", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Data0", "ref|list|float"),
                ("Keys0", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("Data1", "ref|list|ref|string"),
            )
        ),
        "SurgeTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SurgeEffects", "ref|list|ref|out", {"key": "SurgeEffects.dat"}),
                ("IntId", "int"),
            )
        ),
        "SynthesisAreaSize.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
            )
        ),
        "SynthesisAreas.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Weight", "int"),
                ("TopologiesKey", "ref|out", {"key": "Topologies.dat"}),
                ("MonsterPacksKeys", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
                ("ArtFile", "ref|string"),
                ("Name", "ref|string"),
                ("SynthesisAreaSizeKey", "ref|out", {"key": "SynthesisAreaSize.dat"}),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "SynthesisBonuses.dat": TableSpec(
            layout=(
                ("ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "SynthesisBrackets.dat": TableSpec(
            layout=(
                ("WorldAreasKey1", "ref|out", {"key": "WorldAreas.dat"}),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("WorldAreasKey2", "ref|out", {"key": "WorldAreas.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "SynthesisFragmentDialogue.dat": TableSpec(
            layout=(
                ("Area", "ref|out", {"key": "SynthesisAreas.dat"}),
                ("NPCTextAudioKey1", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("NPCTextAudioKey2", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("NPCTextAudioKey3", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("NPCTextAudioKey4", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("NPCTextAudioKey5", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("NPCTextAudioKey6", "ref|out", {"key": "NPCTextAudio.dat"}),
            )
        ),
        "SynthesisGlobalMods.dat": TableSpec(
            layout=(
                ("ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Weight", "int"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
            )
        ),
        "SynthesisMonsterExperiencePerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("ExperienceBonus", "int"))
        ),
        "SynthesisRewardCategories.dat": TableSpec(layout=(("Id", "ref|string"),)),
        "SynthesisRewardTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("ArtFile", "ref|string"),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "TableCharge.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Unknown1", "float"),
                ("Unknown2", "float"),
                ("Flag0", "bool"),
                ("Key0", "ref|out"),
                ("Flag1", "bool"),
                ("TravelAnimation", "ref|list|ref|out", {"key": "MiscAnimated.dat"}),
                ("ImpactAnimation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Key1", "ref|out"),
                ("Key2", "ref|out"),
                ("Unknown7", "int"),
                ("Flag4", "bool"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
                ("Flag5", "bool"),
                ("Flag6", "bool"),
                ("Unknown15", "int"),
            )
        ),
        "TableMonsterSpawners.dat": TableSpec(
            layout=(
                ("Metadata", "ref|string"),
                ("AreaLevel", "int"),
                ("SpawnsMonsters", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Flag4", "bool"),
                ("Flag5", "bool"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Key0", "ref|out"),
                ("Flag6", "bool"),
                ("Flag7", "bool"),
                ("Script1", "ref|string"),
                ("Flag8", "bool"),
                ("Flag9", "bool"),
                ("Script2", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
                ("Unknown15", "int"),
                ("Unknown16", "int"),
                ("Unknown17", "int"),
                ("Unknown18", "int"),
                ("Unknown19", "int"),
            )
        ),
        "Tags.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HASH32", "uint"),
                ("DisplayString", "ref|string"),
                ("Name", "ref|string"),
            )
        ),
        "TalismanMonsterMods.dat": TableSpec(
            layout=(
                ("ModTypeKey", "ref|out", {"key": "ModType.dat"}),
                ("ModsKey", "ref|out", {"key": "Mods.dat"}),
            )
        ),
        "TalismanPacks.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("MonsterPacksKeys", "ref|list|ref|out", {"key": "MonsterPacks.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Key0", "ref|out"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("MonsterPacksKey", "ref|out", {"key": "MonsterPacks.dat"}),
            )
        ),
        "Talismans.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("SpawnWeight", "int"),
                ("ModsKey", "ref|out", {"key": "Mods.dat"}),
                ("Tier", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Key0", "ref|out"),
                ("Key1", "ref|out"),
                ("Unknown0", "int"),
            )
        ),
        "TalkingPetAudioEvents.dat": TableSpec(
            layout=(
                ("Event", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("BaseItemTypeKey", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("ItemClass", "ref|list|ref|out", {"key": "ItemClasses.dat"}),
                ("RepeatCooldown", "int"),
            )
        ),
        "TalkingPetNPCAudio.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "TalkingPetAudioEvents.dat"}),
                ("NPC", "ref|out", {"key": "TalkingPets.dat"}),
                ("NPCAudio", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
                ("Animation", "ref|string"),
                ("Flag0", "bool"),
                ("NPCAudio2", "ref|list|ref|out", {"key": "NPCTextAudio.dat"}),
            )
        ),
        "TalkingPets.dat": TableSpec(
            layout=(
                ("Id", "ref|out", {"key": "NPCs.dat", "unique": True}),
                ("Pet", "ref|list|ref|out", {"key": "Pet.dat"}),
            )
        ),
        "TencentAutoLootPetCurrencies.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("Flag0", "bool"),
                ("Data0", "ref|list|byte"),
            )
        ),
        "TencentAutoLootPetCurrenciesExcludable.dat": TableSpec(
            layout=(("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat"}),)
        ),
        "TerrainPlugins.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
            )
        ),
        "TieredMicrotransactions.dat": TableSpec(
            layout=(
                ("MTX", "ref|out", {"key": "MtxTypeGameSpecific.dat", "unique": True}),
                ("TierThresholds", "ref|list|int"),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
                ("Data0", "ref|list|int"),
                ("Key1", "ref|out", {"key": "Stats.dat"}),
                ("TierCount", "int"),
                ("Keys0", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("Data1", "ref|list|int"),
                ("Data2", "ref|list|int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Key2", "ref|out", {"key": "Stats.dat"}),
                ("Flag2", "bool"),
            )
        ),
        "TieredMicrotransactionsVisuals.dat": TableSpec(
            layout=(
                ("MTX", "ref|out", {"key": "MtxTypeGameSpecific.dat"}),
                ("Tier", "int"),
                ("Description", "ref|string"),
                ("DDSFile", "ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("Unknown0", "int"),
                ("Unknown1", "ref|string"),
            )
        ),
        "TimeTrackingMapDeviceInterfaceArtVariation.dat": TableSpec(
            layout=(
                ("MapDevice", "ref|out", {"key": "MapDevices.dat", "unique": True}),
                ("Art", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Data2", "ref|list|int"),
            )
        ),
        "Tinctures.dat": TableSpec(
            layout=(
                ("BaseItem", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                (
                    "DebuffInterval",
                    "int",
                    {"description": "1 stack of Mana Burn is applied every x milliseconds"},
                ),
                ("Cooldown", "int"),
            )
        ),
        "Tips.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("TextXBox", "ref|string"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Data0", "ref|list|byte"),
                ("Unknown2", "int"),
            )
        ),
        "Topologies.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("DGRFile", "ref|string", {"file_path": True, "file_ext": ".dgr"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Data0", "ref|list|int"),
                ("Unknown3", "int"),
                ("Flag0", "bool"),
            )
        ),
        "TormentSpirits.dat": TableSpec(
            layout=(
                ("MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Spirit_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Touched_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Possessed_ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("MinZoneLevel", "int"),
                ("MaxZoneLevel", "int"),
                ("SpawnWeight", "int"),
                ("SummonedMonster_MonsterVarietiesKey", "ref|out", {"key": "MonsterVarieties.dat"}),
                ("Unknown0", "int"),
                ("ModsKeys0", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("ModsKeys1", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("PlayerPossessedMod", "ref|out", {"key": "Mods.dat"}),
                ("Animation", "ref|out", {"key": "MiscAnimated.dat"}),
                ("Key0", "ref|out"),
                ("Key1", "ref|out", {"key": "Mods.dat"}),
            )
        ),
        "TormentedSpiritLifeScalingPerLevel.dat": TableSpec(
            layout=(("Level", "int"), ("Life", "int"))
        ),
        "TradeMarketCategory.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("StyleFlag", "int"),
                ("Group", "ref|out", {"key": "TradeMarketCategoryGroups.dat"}),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("IsDisabled", "bool"),
            )
        ),
        "TradeMarketCategoryGroups.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Name", "ref|string"))
        ),
        "TradeMarketCategoryListAllClass.dat": TableSpec(
            layout=(
                ("TradeCategory", "ref|out", {"key": "TradeMarketCategory.dat"}),
                ("ItemClass", "ref|out", {"key": "ItemClasses.dat"}),
            )
        ),
        "TradeMarketImplicitModDisplay.dat": TableSpec(
            layout=(("Mod", "ref|out", {"key": "Mods.dat", "unique": True}), ("Text", "ref|string"))
        ),
        "TradeMarketIndexItemAs.dat": TableSpec(
            layout=(
                ("Item", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("IndexAs", "ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "TradeWindowVisuals.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("PCTradeWindow", "ref|string"),
                ("ConsoleTradeWindow", "ref|string"),
                ("Data0", "ref|list|int"),
                ("Data1", "ref|list|int"),
                ("Data2", "ref|list|int"),
                ("Data3", "ref|list|int"),
                ("Data4", "ref|list|int"),
                ("Flag0", "bool"),
            )
        ),
        "TriggerBeam.dat": TableSpec(
            layout=(
                ("Unknown0", "int"),
                ("Keys0", "ref|list|ref|out", {"key": "MiscBeams.dat"}),
                ("Keys1", "ref|list|ref|out", {"key": "MiscBeams.dat"}),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Flag1", "bool"),
                ("Data1", "ref|list|int"),
                ("Flag2", "bool"),
                ("Unknown5", "int"),
                ("Flag3", "bool"),
            )
        ),
        "TriggerSpawners.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Data0", "ref|list|int"),
                ("Unknown0", "int"),
                ("Data1", "ref|list|int"),
                ("Flag0", "bool"),
            )
        ),
        "TriggeredAudioEventVolumeOverrides.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "float"),
                ("Actions", "ref|list|ref|out", {"key": "ActionTypes.dat"}),
                ("Unknown1", "float"),
            )
        ),
        "TryTheNewLeagueVersions.dat": TableSpec(
            layout=(("League", "ref|string"), ("Logo", "ref|string"))
        ),
        "Tutorial.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("UIFile", "ref|string", {"file_path": True, "file_ext": ".ui"}),
                ("ClientString", "ref|out", {"key": "ClientStrings.dat"}),
                ("IsEnabled", "bool"),
                ("Unknown0", "int"),
                ("QuestFlags", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("QuestFlagComplete", "ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown1", "int"),
                ("Data0", "ref|list|int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Unknown2", "int"),
                ("Flag2", "bool"),
            )
        ),
        "TypeTags.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Tag", "ref|out", {"key": "Tags.dat"}),
                ("Name", "ref|string"),
                ("Icon", "ref|string"),
                ("Key0", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "UIArtAscendancy.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("AscendancyButtonNormal", "ref|string"),
                ("AscendancyInfoPlate", "ref|string"),
                ("ButtonBackground", "ref|string"),
                ("ButtonBackgroundDouble", "ref|string"),
                ("NameBackground", "ref|string"),
                ("AscendancyButtonHighlight", "ref|string"),
                ("AscendancyButtonPressed", "ref|string"),
                ("Color", "ref|string"),
                ("ClientStrings", "ref|out", {"key": "ClientStrings.dat"}),
                ("RespcBGTop", "ref|string"),
                ("RespcBGMiddle", "ref|string"),
                ("RespcBGBottom", "ref|string"),
                ("Unknown0", "int"),
            )
        ),
        "UILocation.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
            )
        ),
        "UISize.dat": TableSpec(layout=(("Id", "ref|string"), ("Width", "int"), ("Height", "int"))),
        "UITalkText.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("UITalkCategoriesKey", "int"),
                ("OGGFile", "ref|string", {"file_path": True, "file_ext": ".ogg"}),
                ("Text", "ref|string"),
                ("Flag0", "bool"),
                ("NPCTextAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
            )
        ),
        "UltimatumEncounterTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("ProgressBarText", "ref|string"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("NormalAchievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("InscribedAchievement", "ref|out", {"key": "AchievementItems.dat"}),
                ("EncounterChanceStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "UltimatumEncounters.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Description", "ref|string"),
                ("ModTypes", "ref|list|ref|out", {"key": "UltimatumModifierTypes.dat"}),
                ("BossARMFile", "ref|string"),
                ("Type", "ref|out", {"key": "UltimatumEncounterTypes.dat"}),
                ("Icon", "ref|string"),
                ("HASH16", "int"),
                ("Flag0", "bool"),
                ("Unknown0", "int"),
                ("Flag1", "bool"),
            )
        ),
        "UltimatumItemisedRewards.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("HASH16", "int"),
                ("RewardText", "ref|string"),
                ("ItemVisualIdentityKey", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("RewardType", "int"),
                ("SacrificeItem", "ref|out", {"key": "BaseItemTypes.dat"}),
                ("SacrificeAmount", "int"),
                ("SacrificeText", "ref|string"),
                ("Flag0", "bool"),
                ("TrialMods", "ref|list|ref|out", {"key": "Mods.dat"}),
            )
        ),
        "UltimatumLifeScalingPerLevel.dat": TableSpec(
            layout=(("Unknown0", "int"), ("Unknown1", "int"))
        ),
        "UltimatumMapModifiers.dat": TableSpec(
            layout=(
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("Mods", "ref|list|ref|out", {"key": "UltimatumModifiers.dat"}),
            )
        ),
        "UltimatumModifierTypes.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Flag0", "bool"))
        ),
        "UltimatumModifiers.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Types", "ref|list|ref|out", {"key": "UltimatumModifierTypes.dat"}),
                ("ExtraMods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("TypesFiltered", "ref|list|ref|out", {"key": "UltimatumModifierTypes.dat"}),
                ("DaemonSpawningData", "ref|out", {"key": "DaemonSpawningData.dat"}),
                ("PreviousTier", "ref|generic", {"key": "UltimatumModifiers.dat"}),
                ("Flag0", "bool"),
                ("Radius", "int"),
                ("Name", "ref|string"),
                ("Icon", "ref|string"),
                ("HASH16", "int"),
                ("TypesExtra", "ref|list|ref|out", {"key": "UltimatumModifierTypes.dat"}),
                ("MonsterTypesApplyingRuin", "int"),
                ("MiscAnimated", "ref|out", {"key": "MiscAnimated.dat"}),
                ("BuffTemplates", "ref|list|ref|out", {"key": "BuffTemplates.dat"}),
                ("Tier", "int"),
                ("Unknown0", "int"),
                ("Description", "ref|string"),
                ("MonsterSpawners", "ref|list|ref|string"),
                ("Flag1", "bool"),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
                ("TextAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("UniqueMapMod", "ref|out", {"key": "Mods.dat"}),
            ),
            virtual_fields=(
                VirtualField(name="PreviousTiers", fields=("PreviousTier",), alias=True),
            ),
        ),
        "UltimatumTrialMasterAudio.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Variant", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("TextAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("RoundsMin", "int"),
                ("RoundsMax", "int"),
            )
        ),
        "UniqueChests.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("WordsKey", "ref|out", {"key": "Words.dat"}),
                ("FlavourTextKey", "ref|out", {"key": "FlavourText.dat"}),
                ("MinLevel", "int"),
                ("ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("SpawnWeight", "int"),
                ("Data0", "ref|list|int"),
                ("AOFile", "ref|string", {"file_path": True, "file_ext": ".ao"}),
                ("Flag0", "bool"),
                ("DaemonMods", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("LockedError", "ref|out", {"key": "BackendErrors.dat"}),
                ("ChestsKey", "ref|out", {"key": "Chests.dat"}),
                ("Achievement", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "UniqueJewelLimits.dat": TableSpec(
            layout=(("JewelName", "ref|out", {"key": "Words.dat"}), ("Limit", "int"))
        ),
        "UniqueMapRelicLimits.dat": TableSpec(
            layout=(("Idol", "ref|out", {"key": "Words.dat", "unique": True}), ("Limit", "int"))
        ),
        "UniqueMaps.dat": TableSpec(
            layout=(
                (
                    "ItemVisualIdentityKey",
                    "ref|out",
                    {"key": "ItemVisualIdentity.dat", "unique": True},
                ),
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("WordsKey", "ref|out", {"key": "Words.dat"}),
                ("FlavourTextKey", "ref|out", {"key": "FlavourText.dat"}),
                ("Flag0", "bool"),
                ("Name", "ref|string"),
                ("IsDropDisabled", "bool"),
            )
        ),
        "UniqueStashLayout.dat": TableSpec(
            layout=(
                ("WordsKey", "ref|out", {"key": "Words.dat"}),
                ("ItemVisualIdentityKey", "ref|out", {"key": "ItemVisualIdentity.dat"}),
                ("UniqueStashTypesKey", "ref|out", {"key": "UniqueStashTypes.dat"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("OverrideWidth", "int"),
                ("OverrideHeight", "int"),
                ("ShowIfEmptyChallengeLeague", "bool"),
                ("ShowIfEmptyStandard", "bool"),
                ("RenamedVersion", "ref|generic", {"key": "UniqueStashLayout.dat"}),
                ("BaseVersion", "ref|generic", {"key": "UniqueStashLayout.dat"}),
                ("IsAlternateArt", "bool"),
            )
        ),
        "UniqueStashTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Order", "int"),
                ("Width", "int"),
                ("Height", "int"),
                ("TotalCount", "int"),
                ("Unknown0", "int"),
                ("Name", "ref|string"),
                ("StandardCount", "int"),
                ("Image", "ref|string"),
                ("ChallengeLeagueCount", "int"),
                ("IsDisabled", "bool"),
            )
        ),
        "UniqueUpgradesClient.dat": TableSpec(
            layout=(
                ("BaseItemType", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("ItemVisualIdentity", "ref|list|ref|out", {"key": "ItemVisualIdentity.dat"}),
            )
        ),
        "VillageAssignWorkerTextAudio.dat": TableSpec(
            layout=(
                ("JobType", "ref|out", {"key": "VillageJobTypes.dat"}),
                ("Key0", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key1", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key2", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key3", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key4", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key5", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key6", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key7", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key8", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key9", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key10", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("Key11", "ref|out", {"key": "NPCTextAudio.dat"}),
            )
        ),
        "VillageBalancePerLevelShared.dat": TableSpec(
            layout=(
                ("MaxAccountLevel", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("GoldRespecCost", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "VillageBaseStats.dat": TableSpec(
            layout=(("Stat", "ref|out", {"key": "Stats.dat"}), ("StatValue", "int"))
        ),
        "VillageExports.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("ShippingValue", "int"),
                ("Icon", "ref|string"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Icon2", "ref|string"),
                ("Name2", "ref|string"),
                ("IconCombined", "ref|string"),
                ("Result", "ref|generic", {"key": "VillageExports.dat"}),
                ("Unknown2", "int"),
            )
        ),
        "VillageFarmAdjacency.dat": TableSpec(
            layout=(("Plot", "int"), ("AdjacentPlots", "ref|list|int"))
        ),
        "VillageJobSkillLevels.dat": TableSpec(
            layout=(("JobLevel", "int"), ("PlayerLevelRequired", "int"))
        ),
        "VillageJobTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Icon", "ref|string"),
                ("StateText", "ref|string"),
                ("MaxWorkersStat", "ref|out", {"key": "Stats.dat"}),
                ("Flag0", "bool"),
                ("JobSpeedStat", "ref|out", {"key": "Stats.dat"}),
            )
        ),
        "VillageJobs.dat": TableSpec(
            layout=(
                ("JobType", "ref|out", {"key": "VillageJobTypes.dat"}),
                ("Unknown0", "int"),
                ("Status", "ref|string"),
                ("Stat", "ref|out", {"key": "Stats.dat"}),
                ("StatValue", "int"),
            )
        ),
        "VillageMappingBonusStats.dat": TableSpec(
            layout=(("Stats", "ref|out", {"key": "Stats.dat"}), ("PercentChance", "int"))
        ),
        "VillageMappingPerTier.dat": TableSpec(
            layout=(("Id", "int"), ("Unknown0", "int"), ("Unknown1", "int"), ("Unknown2", "int"))
        ),
        "VillageProduction.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Input", "ref|out", {"key": "VillageResources.dat"}),
                ("Output", "ref|out", {"key": "VillageResources.dat"}),
                ("BaseProductionTime", "int"),
                ("Job", "ref|out", {"key": "VillageJobs.dat"}),
            )
        ),
        "VillageRecruitBalancePerTier.dat": TableSpec(layout=(("Id", "int"), ("Unknown0", "int"))),
        "VillageResources.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Export", "ref|out", {"key": "VillageExports.dat"}),
                ("Unknown0", "int"),
                ("PopupIcon", "ref|out", {"key": "WorldPopupIconTypes.dat"}),
            )
        ),
        "VillageSharedConstants.dat": TableSpec(layout=(("Id", "ref|string"), ("Value", "int"))),
        "VillageShippingFailures.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Text", "ref|string"),
                ("Exports", "ref|list|ref|out", {"key": "VillageExports.dat"}),
                ("ResourceLostPercent", "int"),
                ("PortBonusLostPercent", "int"),
                ("Unknown0", "int"),
                ("CrewMembersLost", "int"),
                ("Unknown1", "int"),
                ("SubText", "ref|string"),
                ("Unknown2", "int"),
            )
        ),
        "VillageShippingPorts.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Name", "ref|string"),
                ("FlagArt", "ref|string"),
                ("MapLineArt", "ref|string"),
                ("ReturnMessage", "ref|string"),
                ("Flag0", "bool"),
                ("PositionX", "int"),
                ("PositionY", "int"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("DistanceFromPort", "int"),
                ("Flag1", "bool"),
                ("RiskMultiplier", "float"),
                ("Key0", "ref|out"),
            )
        ),
        "VillageTownLayout.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Job", "ref|out", {"key": "VillageJobs.dat"}),
                ("JobType", "ref|out", {"key": "VillageJobTypes.dat"}),
                ("MapButtonArt", "ref|string"),
                ("Name", "ref|string"),
                ("PositionX", "int"),
                ("PositionY", "int"),
                ("Export", "ref|out", {"key": "VillageExports.dat"}),
            )
        ),
        "VillageUniqueDisenchantValues.dat": TableSpec(
            layout=(
                ("UniqueName", "ref|out", {"key": "Words.dat", "unique": True}),
                ("Value", "float"),
                ("RuthlessValue", "float"),
            )
        ),
        "VillageUpgradeCategories.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("ScriptArgs", "ref|string"),
                ("Name", "ref|string"),
                ("Icon", "ref|string"),
                ("Text", "ref|string"),
                ("JobType", "ref|out", {"key": "VillageJobTypes.dat"}),
            )
        ),
        "VillageUpgrades.dat": TableSpec(
            layout=(
                ("Category", "ref|out", {"key": "VillageUpgradeCategories.dat"}),
                ("Tier", "int"),
                ("Text", "ref|string"),
                ("Unknown0", "int"),
                ("UpgradeResource", "ref|list|ref|out", {"key": "VillageResources.dat"}),
                ("UpgradeResourceCount", "ref|list|int"),
                ("GoldCost", "int"),
                ("RuneItem", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
                ("Data0", "ref|list|int"),
                ("Stats", "ref|list|ref|out", {"key": "Stats.dat"}),
                ("StatsValues", "ref|list|int"),
                ("UpgradeTextAudio", "ref|out", {"key": "NPCTextAudio.dat"}),
            )
        ),
        "VirtualStatContextFlags.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Unknown0", "int"))
        ),
        "VoteState.dat": TableSpec(
            layout=(("Id", "ref|string", {"unique": True}), ("Text", "ref|string"))
        ),
        "VoteType.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Text", "ref|string"),
                ("AcceptText", "ref|string"),
                ("RejectText", "ref|string"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
            )
        ),
        "WarbandsGraph.dat": TableSpec(
            layout=(
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Connections", "ref|list|int"),
            )
        ),
        "WarbandsMapGraph.dat": TableSpec(
            layout=(
                ("WorldAreasKey", "ref|out", {"key": "WorldAreas.dat"}),
                ("Connections", "ref|list|int"),
            )
        ),
        "WarbandsPackMonsters.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Flag0", "bool"),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Flag3", "bool"),
                ("Unknown1", "int"),
                ("Tier4_MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Tier3_MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Tier2_MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Tier1_MonsterVarietiesKeys", "ref|list|ref|out", {"key": "MonsterVarieties.dat"}),
                ("Tier1Name", "ref|string"),
                ("Tier2Name", "ref|string"),
                ("Tier3Name", "ref|string"),
                ("Tier4Name", "ref|string"),
                ("Tier1Art", "ref|string"),
                ("Tier2Art", "ref|string"),
                ("Tier3Art", "ref|string"),
                ("Tier4Art", "ref|string"),
            )
        ),
        "WarbandsPackNumbers.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("SpawnChance", "int"),
                ("MinLevel", "int"),
                ("MaxLevel", "int"),
                ("Tier4Number", "int"),
                ("Unknown0", "int"),
                ("Tier3Number", "int"),
                ("Unknown1", "int"),
                ("Tier2Number", "int"),
                ("Unknown2", "int"),
                ("Tier1Number", "int"),
            )
        ),
        "WeaponClasses.dat": TableSpec(
            layout=(("ItemClass", "ref|out", {"key": "ItemClasses.dat"}), ("Unknown0", "int"))
        ),
        "WeaponImpactSoundData.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
            )
        ),
        "WeaponPassiveSkillTypes.dat": TableSpec(
            layout=(("Id", "ref|string"), ("Unknown0", "int"))
        ),
        "WeaponPassiveSkills.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("Tier", "int"),
                ("Mod", "ref|out", {"key": "Mods.dat"}),
                ("NodeSpawnLocation", "ref|list|int"),
                ("Tags", "ref|list|ref|out", {"key": "CrucibleTags.dat"}),
                ("Icon", "ref|string"),
                ("Type", "ref|out", {"key": "WeaponPassiveSkillTypes.dat"}),
                ("Achievements", "ref|list|ref|out", {"key": "AchievementItems.dat"}),
            )
        ),
        "WeaponPassiveTreeBalancePerItemLevel.dat": TableSpec(
            layout=(
                ("Level", "int"),
                ("Bar1", "int"),
                ("Bar2", "int"),
                ("Bar3", "int"),
                ("Bar4", "int"),
                ("Bar5", "int"),
            )
        ),
        "WeaponPassiveTreeUniqueBaseTypes.dat": TableSpec(
            layout=(("UniqueBase", "ref|out", {"key": "BaseItemTypes.dat"}), ("Unknown0", "int"))
        ),
        "WeaponTypes.dat": TableSpec(
            layout=(
                ("BaseItemTypesKey", "ref|out", {"key": "BaseItemTypes.dat", "unique": True}),
                ("Critical", "int"),
                ("Speed", "int", {"description": "1000 / speed -> attacks per second"}),
                ("DamageMin", "int"),
                ("DamageMax", "int"),
                ("RangeMax", "int"),
                ("Unknown0", "int"),
            )
        ),
        "WindowCursors.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("CursorDefault", "ref|string", {"file_path": True, "file_ext": ".bmp"}),
                ("CursorClick", "ref|string", {"file_path": True, "file_ext": ".bmp"}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("CursorHover", "ref|string", {"file_path": True, "file_ext": ".bmp"}),
                ("Description", "ref|string"),
                ("IsEnabled", "bool"),
                ("Unknown2", "int"),
            )
        ),
        "Words.dat": TableSpec(
            layout=(
                ("Wordlist", "int", {"enum": "WORDLISTS"}),
                ("Text", "ref|string"),
                ("SpawnWeight_Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("SpawnWeight_Values", "ref|list|int"),
                ("HASH32", "uint"),
                ("Text2", "ref|string"),
                (
                    "Inflection",
                    "ref|string",
                    {"description": "the inflection identifier used for i18n in related fields"},
                ),
            ),
            virtual_fields=(
                VirtualField(name="WordlistsKey", fields=("Wordlist",), alias=True),
                VirtualField(name="SpawnWeight_TagsKeys", fields=("SpawnWeight_Tags",), alias=True),
            ),
        ),
        "WorldAreaLeagueChances.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Data0", "ref|list|int"),
                ("Unknown3", "int"),
                ("Unknown4", "int"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Unknown12", "int"),
                ("Unknown13", "int"),
                ("Unknown14", "int"),
                ("Unknown15", "int"),
                ("Unknown16", "int"),
                ("Unknown17", "int"),
                ("Unknown18", "int"),
                ("Unknown19", "int"),
                ("Unknown20", "int"),
                ("Unknown21", "int"),
                ("Unknown22", "int"),
                ("Unknown23", "int"),
                ("Unknown24", "int"),
                ("Unknown25", "int"),
                ("Unknown26", "int"),
                ("Unknown27", "int"),
                ("Unknown28", "int"),
                ("Unknown29", "int"),
                ("Unknown30", "int"),
                ("Unknown31", "int"),
                ("Unknown32", "int"),
                ("Unknown33", "int"),
                ("Unknown34", "int"),
                ("Unknown35", "int"),
                ("Unknown36", "int"),
                ("Unknown37", "int"),
                ("Unknown38", "int"),
                ("Unknown39", "int"),
                ("Unknown40", "int"),
                ("Data1", "ref|list|int"),
            )
        ),
        "WorldAreas.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Name", "ref|string"),
                ("Act", "int"),
                ("IsTown", "bool"),
                ("HasWaypoint", "bool"),
                ("Connections_WorldAreasKeys", "ref|list|ref|generic", {"key": "WorldAreas.dat"}),
                ("AreaLevel", "int"),
                ("HASH16", "ushort"),
                ("Unknown0", "int"),
                ("Unknown1", "int"),
                ("LoadingScreens", "ref|list|ref|string", {"file_path": True, "file_ext": ".dds"}),
                ("StartQuestFlags", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("EndQuestFlags", "ref|list|ref|out", {"key": "QuestFlags.dat"}),
                ("Unknown2", "int"),
                ("TopologiesKeys", "ref|list|ref|out", {"key": "Topologies.dat"}),
                ("ParentTown_WorldAreasKey", "ref|generic", {"key": "WorldAreas.dat"}),
                ("Unknown3", "int"),
                ("Key0", "ref|out", {"key": "QuestFlags.dat"}),
                ("Key1", "ref|out", {"key": "QuestFlags.dat"}),
                (
                    "Bosses_MonsterVarietiesKeys",
                    "ref|list|ref|out",
                    {"key": "MonsterVarieties.dat"},
                ),
                (
                    "Monsters_MonsterVarietiesKeys",
                    "ref|list|ref|out",
                    {"key": "MonsterVarieties.dat"},
                ),
                ("SpawnWeight_TagsKeys", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("SpawnWeight_Values", "ref|list|int"),
                ("IsMapArea", "bool"),
                (
                    "FullClear_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("PVPType", "ref|out", {"key": "PVPTypes.dat"}),
                ("AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("ModsKeys", "ref|list|ref|out", {"key": "Mods.dat"}),
                ("Unknown4", "int"),
                ("VaalArea", "ref|list|ref|generic", {"key": "WorldAreas.dat"}),
                ("Flag0", "bool"),
                ("MaxLevel", "int"),
                ("AreaTypeTags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("IsHideout", "bool"),
                ("Inflection", "ref|string"),
                ("Unknown5", "int"),
                ("Unknown6", "int"),
                ("Tags", "ref|list|ref|out", {"key": "Tags.dat"}),
                ("IsVaalArea", "bool"),
                ("IsLabyrinthAirlock", "bool"),
                ("IsLabyrinthArea", "bool"),
                (
                    "TwinnedFullClear_AchievementItemsKey",
                    "ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("Enter_AchievementItemsKey", "ref|out", {"key": "AchievementItems.dat"}),
                ("TSIFile", "ref|string", {"file_path": True, "file_ext": ".tsi"}),
                ("Key2", "ref|out"),
                (
                    "WaypointActivation_AchievementItemsKeys",
                    "ref|list|ref|out",
                    {"key": "AchievementItems.dat"},
                ),
                ("IsUniqueMapArea", "bool"),
                ("IsLabyrinthBossArea", "bool"),
                ("FirstEntry_NPCTextAudioKey", "ref|out", {"key": "NPCTextAudio.dat"}),
                ("FirstEntry_SoundEffectsKey", "ref|out", {"key": "SoundEffects.dat"}),
                ("FirstEntry_NPCsKey", "ref|string", {"key": "NPCs.dat", "key_id": "Id"}),
                ("Unknown7", "int"),
                ("EnvironmentsKey", "ref|out", {"key": "Environments.dat"}),
                ("Unknown8", "int"),
                ("TerrainPlugin", "ref|out", {"key": "TerrainPlugins.dat"}),
                ("Flag1", "bool"),
                ("Flag2", "bool"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
                ("Unknown11", "int"),
                ("Data0", "ref|list|int"),
                ("LeagueChance1", "ref|out", {"key": "WorldAreaLeagueChances.dat"}),
                ("Unknown12", "int"),
                ("LeagueChance2", "ref|out", {"key": "WorldAreaLeagueChances.dat"}),
                ("Ruleset", "ref|out", {"key": "Rulesets.dat"}),
                ("Unknown13", "int"),
                ("QuestFlag", "ref|out", {"key": "QuestFlags.dat"}),
                ("QuestState", "int"),
                ("Data1", "ref|list|byte"),
            ),
            virtual_fields=(
                VirtualField(name="AreaType_TagsKeys", fields=("AreaTypeTags",), alias=True),
                VirtualField(name="VaalArea_WorldAreasKeys", fields=("VaalArea",), alias=True),
                VirtualField(name="TagsKeys", fields=("Tags",), alias=True),
            ),
        ),
        "WorldObjectDisplayedApplicableItems.dat": TableSpec(
            layout=(
                ("Id", "ref|string"),
                ("BaseItemType", "ref|list|ref|out", {"key": "BaseItemTypes.dat"}),
            )
        ),
        "WorldObjectQuickActions.dat": TableSpec(
            layout=(("Id", "ref|string"), ("UIArt", "ref|string"), ("String", "ref|string"))
        ),
        "WorldPopupIconTypes.dat": TableSpec(
            layout=(
                ("Id", "ref|string", {"unique": True}),
                ("Unknown0", "ref|string"),
                ("Unknown1", "int"),
                ("Unknown2", "int"),
                ("Flag0", "bool"),
                ("Unknown3", "float"),
                ("Unknown4", "float"),
                ("Unknown5", "float"),
                ("Unknown6", "ref|string"),
                ("SoundEffect", "ref|out", {"key": "SoundEffects.dat"}),
                ("Flag1", "bool"),
                ("Unknown7", "int"),
                ("Unknown8", "int"),
                ("Unknown9", "int"),
                ("Unknown10", "int"),
            )
        ),
        "ZanaInfluenceCostPerCurrency.dat": TableSpec(
            layout=(("Action", "ref|string", {"unique": True}), ("Cost", "int"), ("Flag0", "bool"))
        ),
    },
)
