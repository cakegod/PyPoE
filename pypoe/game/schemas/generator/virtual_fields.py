lazy from collections.abc import Iterator

from pypoe.game.constants.shared import MOD_STAT_COLUMNS
from pypoe.game.schemas.fields import Alias, VirtualField, Zip

_STAT_VALUES = ("Stat1Value", "Stat2Value", "Stat3Value", "Stat4Value", "Stat5Value")
_POE2_GAME = 2


def _mod_stats(game: int) -> Iterator[VirtualField]:
    for key, stat, low, high in MOD_STAT_COLUMNS:
        inputs = (key, low, high)
        yield Alias(key, stat) if game == _POE2_GAME else VirtualField(stat, inputs)
        yield VirtualField(f"{stat}Zip", inputs)
    yield VirtualField("StatsKeys", tuple(key for key, *_ in MOD_STAT_COLUMNS))
    yield VirtualField("Stats", tuple(f"{stat}Zip" for _, stat, *_ in MOD_STAT_COLUMNS))


VIRTUAL_FIELDS: dict[int, dict[str, list[VirtualField]]] = {
    1: {
        "AfflictionStartDialogue": [Alias("Achievements", "NecropolisAchievements")],
        "AlternatePassiveSkills": [Alias("Icon_DDSFile", "DDSIcon")],
        "AncestralTrialTribes": [Alias("NPC", "NPCHub")],
        "AtlasNode": [Alias("WorldAreasKey", "Area1")],
        "BetrayalDialogue": [
            Alias("Art", "IconArt"),
            Alias("MissionCompletion_AcheivementItemsKey", "MissionCompletion_AchievementItemsKey"),
        ],
        "BetrayalRanks": [
            Alias("SafehouseLeader_AcheivementItemsKey", "SafehouseLeader_AchievementItemsKey")
        ],
        "BlightCraftingItems": [Alias("BaseItemTypesKey", "Oil")],
        "BuffDefinitions": [
            Alias("Binary_StatsKeys", "GrantedFlags"),
            Alias("BinaryStats", "GrantedFlags"),
        ],
        "CraftingBenchOptions": [
            Zip(name="Cost", fields=("Cost_BaseItemTypes", "Cost_Values")),
            VirtualField(name="AddModOrEnchantment", fields=("AddMod", "AddEnchantment")),
        ],
        "CrucibleLifeScalingPerLevel": [Alias("Life", "MoreLife")],
        "CurrencyItems": [Alias("Stacks", "StackSize")],
        "DefaultMonsterStats": [Alias("Life", "MonsterLife"), Alias("AllyLife", "MinionLife")],
        "DelveUpgrades": [Zip("Stats", ("StatsKeys", "StatValues"))],
        "Descendancy": [Alias("UIArt", "PassiveTreeUIArt")],
        "FaridunLifeScalingPerLevel": [Alias("Life", "MoreLife")],
        "GrantedEffects": [Alias("StatSet", "StatSet1")],
        "GrantedEffectsPerLevel": [
            VirtualField(
                name="StatValues",
                fields=(*_STAT_VALUES, "Stat6Value", "Stat7Value", "Stat8Value", "Stat9Value"),
            ),
            VirtualField(
                name="StatFloats",
                fields=(
                    "Stat1Float",
                    "Stat2Float",
                    "Stat3Float",
                    "Stat4Float",
                    "Stat5Float",
                    "Stat6Float",
                    "Stat7Float",
                    "Stat8Float",
                ),
            ),
            Zip("Stats", ("StatsKeys", "StatValues")),
            Zip("Costs", ("CostTypesKeys", "CostAmounts")),
        ],
        "HarvestLifeScalingPerLevel": [Alias("Life", "MoreLife")],
        "HarvestCraftOptions": [
            Alias("HarvestCraftTiersKey", "Tier"),
            Alias("LifeforceCostType", "LifeforceType"),
            Alias("SacredBlossomCost", "SacredCost"),
            Zip("Lifeforce", ("LifeforceTypes", "LifeforceCosts")),
        ],
        "HellscapeLifeScalingPerLevel": [Alias("AreaLevel", "Level"), Alias("Scale", "MoreLife")],
        "HeistAreas": [Alias("ClientStringsKey", "Reward")],
        "IndexableSkillGems": [Alias("Name", "Name1")],
        "KiracLevels": [Alias("AreaLevel", "MapAreaLevelOffered")],
        "LakeBossLifeScalingPerLevel": [Alias("Scaling", "MoreLife")],
        "LakeMetaOptions": [Alias("TextAudio", "TextAudioIntro")],
        "MapPurchaseCosts": [
            Zip("NormalPurchase", ("NormalPurchase_BaseItemTypesKeys", "NormalPurchase_Costs")),
            Zip("MagicPurchase", ("MagicPurchase_BaseItemTypesKeys", "MagicPurchase_Costs")),
            Zip("RarePurchase", ("RarePurchase_BaseItemTypesKeys", "RarePurchase_Costs")),
            Zip("UniquePurchase", ("UniquePurchase_BaseItemTypesKeys", "UniquePurchase_Costs")),
        ],
        "MapSeriesTiers": [
            Alias("HellscapeTier", "ScourgeTier"),
            Alias("LakeTier", "KalandraTier"),
            Alias("AncestralTier", "AncestorTier"),
            Alias("MercenariesTier", "SecretsTier"),
            Alias("FaridunTier", "MirageTier"),
            Alias("DeepwaterTier", "AbyssalTier"),
        ],
        "MercenaryBuildExtraStats": [
            Alias("Value1", "Level24"),
            Alias("Value2", "Level68"),
            Alias("Value3", "Level84"),
        ],
        "MicrotransactionObjectEffects": [Alias("Script", "Script1")],
        "Mods": [
            Alias("BuffTemplate", "BuffTemplate1"),
            Zip("SpawnWeight", ("SpawnWeight_TagsKeys", "SpawnWeight_Values")),
            *_mod_stats(1),
            Zip("GenerationWeight", ("GenerationWeight_TagsKeys", "GenerationWeight_Values")),
        ],
        "MonsterTypes": [Alias("MonsterResistancesKey", "Resistances")],
        "NPCShopSets": [Alias("QuestFlag", "QuestFlag5")],
        "PantheonSouls": [
            Alias("BaseItemTypesKey", "CapturedVessel"),
            Alias("MonsterVarietiesKey", "CapturedMonster"),
            Alias("PantheonPanelLayoutKey", "PanelLayout"),
            Alias("BossDescription", "CapturedMonsterDescription"),
        ],
        "PassiveSkills": [
            VirtualField(name="StatValues", fields=_STAT_VALUES),
            Zip("StatsZip", ("Stats", "StatValues")),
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
            Zip("StatsHardmodeZip", ("StatsHardmode", "StatValuesHardmode")),
            Alias("ReminderTextKeys", "ReminderStrings"),
        ],
        "PassiveSkillMasteryEffects": [
            VirtualField(name="StatValues", fields=_STAT_VALUES[:3]),
            Zip("StatsZip", ("Stats", "StatValues")),
        ],
        "PassiveSkillOverrides": [Alias("PassiveSkillOverrideTypesKey", "Type")],
        "PassiveSkillTattoos": [
            Alias("BaseItemTypesKey", "Tattoo"),
            Alias("PassiveSkillOverrideTypesKey", "OverrideType"),
        ],
        "PrimordialBossLifeScalingPerLevel": [
            Alias("AreaLevel", "Level"),
            Alias("Scale", "MoreLife"),
        ],
        "ProjectilesArtVariations": [Alias("Projectile", "Id")],
        "RogueExileLifeScalingPerLevel": [Alias("AdditionalLife", "MoreLife")],
        "WorldAreas": [
            Alias("AreaType_TagsKeys", "AreaTypeTags"),
            Alias("VaalArea_WorldAreasKeys", "VaalArea"),
        ],
        "SkillGems": [
            Alias("ExperienceProgression", "ItemExperienceType"),
            Alias("Str", "StrengthRequirementPercent"),
            Alias("Int", "IntelligenceRequirementPercent"),
            Alias("Dex", "DexterityRequirementPercent"),
            Alias("GemEffects", "GemVariants"),
        ],
    },
    2: {
        # when a column is renamed in the schema add it here with Alias(<old name>, <new name>)
        "AddBuffToTargetVarieties": [Alias("StatsKeys", "Stats1Keys")],
        "BuffDefinitions": [Alias("BinaryStats", "GrantedFlags")],
        "DefaultMonsterStats": [Alias("Life", "MonsterLife")],
        "GamblePrices": [Alias("Cost", "BaseCost")],
        "MiniQuestStates": [
            Alias("QuestFlags1", "QuestFlagsStart"),
            Alias("QuestFlags2", "QuestFlagsEnd"),
        ],
        "Mods": [*_mod_stats(2)],
        "MinionStats": [Alias("Stat", "MinionStat")],
        "MonsterPacks": [Alias("Formation", "PackFormation"), Alias("TagsKeys", "Tags")],
        "NPCTextAudio": [Alias("NPCs", "NPCPortrait")],
        "PantheonPanelLayout": [Alias("QuestFlag", "QuestFlag1")],
        "PassiveSkills": [
            Alias("AtlasnodeGroup", "AtlasNodeGroup"),
            Alias("KeystoneId", "AudioEvent"),
        ],
        "ShapeShiftFormClones": [
            Alias("Metadata", "AfterImageEffect"),
            Alias("Metadata2", "PlayerEffect"),
        ],
        "ShapeShiftTransformData": [Alias("ShapeShiftForm", "BaseForm")],
        "Tutorial": [Alias("QuestFlag", "QuestFlagComplete")],
        "WeaponTypes": [Alias("Critical", "CritChance")],
        "WorldAreas": [Alias("Bosses", "Bosses_MonsterVarietiesKeys")],
    },
}
