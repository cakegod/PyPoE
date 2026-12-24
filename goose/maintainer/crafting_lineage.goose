namespace maintainer;
import std;
const crafting_tables = ["Essences", "EssenceMods", "EssenceTargetItemCategories", "SoulCores", "SoulCoreStats", "SoulCoreStatCategories", "SoulCoreTypes", "SoulCoreLimits", "LiquidEmotionOutcomes", "BlightCraftingItems", "BlightCraftingRecipes", "BlightCraftingResults", "BaseItemTypes", "Mods", "Stats", "ItemClasses", "PassiveSkills"];
const crafting_kinds = ["Essence", "EssenceMod", "EssenceCategory", "SoulCore", "SoulCoreStat", "SoulCoreCategory", "SoulCoreType", "SoulCoreLimit", "LiquidEmotionOutcome", "BlightCraftingItem", "BlightCraftingRecipe", "BlightCraftingResult", "Item", "Modifier", "Stat", "ItemClass", "Passive"];
const cr_ess = 0; const cr_mod = 1; const cr_category = 2; const cr_soul = 3; const cr_stat = 4; const cr_soulcat = 5; const cr_type = 6; const cr_limit = 7;
const cr_liquid = 8; const cr_blight = 9; const cr_recipe = 10; const cr_result = 11; const cr_base = 12; const cr_modifier = 13; const cr_stats = 14; const cr_class = 15; const cr_passive = 16;
fn with_crafting_lineage<F>(c: WorldLineageCapture, inputs: PassiveTopologyInput[:]) -> bool {
    let refs = [
        WorldReference { cr_ess, "BaseItemType", cr_base, "ref|out" }, WorldReference { cr_ess, "MonsterTankMods", cr_modifier, "ref|list|ref|out" },
        WorldReference { cr_ess, "MonsterMod", cr_modifier, "ref|out" }, WorldReference { cr_ess, "UpgradeResult", cr_ess, "ref|generic" },
        WorldReference { cr_ess, "MapStat", cr_stats, "ref|out" }, WorldReference { cr_mod, "Essence", cr_ess, "ref|out" }, WorldReference { cr_mod, "TargetItemCategory", cr_category, "ref|out" },
        WorldReference { cr_mod, "Mod", cr_modifier, "ref|out" }, WorldReference { cr_mod, "DisplayMod", cr_modifier, "ref|out" }, WorldReference { cr_mod, "OutcomeMods", cr_modifier, "ref|list|ref|out" },
        WorldReference { cr_category, "ItemClasses", cr_class, "ref|list|ref|out" }, WorldReference { cr_soul, "BaseItemType", cr_base, "ref|out" }, WorldReference { cr_soul, "Type", cr_type, "ref|out" },
        WorldReference { cr_soul, "Limit", cr_limit, "ref|out" }, WorldReference { cr_soul, "TierHigher", cr_soul, "ref|generic" },
        WorldReference { cr_stat, "SoulCore", cr_soul, "ref|out" }, WorldReference { cr_stat, "StatCategory", cr_soulcat, "ref|out" }, WorldReference { cr_stat, "Stats", cr_stats, "ref|list|ref|out" },
        WorldReference { cr_stat, "BondedStats", cr_stats, "ref|list|ref|out" }, WorldReference { cr_soulcat, "TargetItemClasses", cr_class, "ref|list|ref|out" },
        WorldReference { cr_type, "EffectStat", cr_stats, "ref|out" }, WorldReference { cr_type, "SocketedStat", cr_stats, "ref|out" },
        WorldReference { cr_liquid, "BaseItemType", cr_base, "ref|out" },
        WorldReference { cr_liquid, "RubyPrefix", cr_modifier, "ref|out" }, WorldReference { cr_liquid, "RubySuffix", cr_modifier, "ref|out" },
        WorldReference { cr_liquid, "EmeraldPrefix", cr_modifier, "ref|out" }, WorldReference { cr_liquid, "EmeraldSuffix", cr_modifier, "ref|out" },
        WorldReference { cr_liquid, "SapphirePrefix", cr_modifier, "ref|out" }, WorldReference { cr_liquid, "SapphireSuffix", cr_modifier, "ref|out" },
        WorldReference { cr_liquid, "DiamondPrefix", cr_modifier, "ref|out" }, WorldReference { cr_liquid, "DiamondSuffix", cr_modifier, "ref|out" },
        WorldReference { cr_blight, "BaseItemType", cr_base, "ref|out" }, WorldReference { cr_blight, "EnchantedMod", cr_modifier, "ref|out" },
        WorldReference { cr_recipe, "BlightCraftingResult", cr_result, "ref|out" }, WorldReference { cr_recipe, "BlightCraftingItems", cr_blight, "ref|list|ref|out" },
        WorldReference { cr_result, "Mod", cr_modifier, "ref|out" }, WorldReference { cr_result, "PassiveSkill", cr_passive, "ref|out" }];
    let fields = [
        WorldField { cr_ess, "TankModValues", "ref|list|int" }, WorldField { cr_ess, "Perfect", "bool" }, WorldField { cr_ess, "Tier", "int" },
        WorldField { cr_mod, "Text", "ref|string" }, WorldField { cr_mod, "OutcomeModWeights", "ref|list|int" }, WorldField { cr_category, "Text", "ref|string" },
        WorldField { cr_soul, "RequiredLevel", "int" }, WorldField { cr_soul, "IsSocketBound", "bool" }, WorldField { cr_soul, "CanSocketInMartialArtistSlots", "bool" },
        WorldField { cr_soul, "CanSocketInUniqueItems", "bool" }, WorldField { cr_soul, "CanSocketInJewellery", "bool" }, WorldField { cr_soul, "CanSocketInCorruptedSanctified", "bool" },
        WorldField { cr_stat, "StatsValues", "ref|list|int" }, WorldField { cr_stat, "BondedStatsValues", "ref|list|int" },
        WorldField { cr_soulcat, "Display", "ref|string" }, WorldField { cr_type, "Name", "ref|string" }, WorldField { cr_limit, "Limit", "int" }, WorldField { cr_limit, "Text", "ref|string" },
        WorldField { cr_liquid, "RadiusJewel", "int" }, WorldField { cr_blight, "Tier", "int" }, WorldField { cr_blight, "UseType", "int" }, WorldField { cr_blight, "NameShort", "ref|string" }];
    let ids = [cr_category, cr_soulcat, cr_type, cr_limit, cr_recipe, cr_result, cr_base, cr_modifier, cr_stats, cr_class, cr_passive];
    let pairs = [
        RawLineagePair { cr_mod, "OutcomeMods", "OutcomeModWeights", cr_modifier, "essence outcome weight slot" },
        RawLineagePair { cr_stat, "Stats", "StatsValues", cr_stats, "soulcore ordinary stat slot" },
        RawLineagePair { cr_stat, "BondedStats", "BondedStatsValues", cr_stats, "soulcore bonded stat slot" }];
    return with_raw_lineage(c, inputs, RawLineageSpec { names: crafting_tables, kinds: crafting_kinds, references: refs, fields: fields, identities: ids, pairs: pairs, sparse_from: cr_base, .. }) { sources, rows, tables => F(sources, rows[..]); true };
}
