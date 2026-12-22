// Resolve the patch layout and bundle locations once per selection. Keep the
// binary tables in their consumer's scope, separate from the lookup plan.
import std;
import dictionary;
import game from "../game";
import storage from "../storage";

fn gem_candidate(lang: u8[:], name: u8[:], root_index: i64, suffix: u8[:]) -> u8[>..] {
    if lang == "English" {
        return str(if root_index == 0 { "Data/Balance/" } else { "Data/" }, name, suffix);
    }
    if root_index == 0 { return str("Data/Balance/", lang, "/", name, suffix); }
    if root_index == 1 { return str("Data/", lang, "/", name, suffix); }
    if root_index == 2 { return str("Data/Balance/", name, suffix); }
    return str("Data/", name, suffix);
}

fn gem_root_count(lang: u8[:]) -> i64 { return if lang == "English" { 2 } else { 4 }; }

root struct GemData {
    root:    const u8[:],
    build:   const u8[:],
    lang:    const u8[:],
    bytes:   u8[][>..]                            = [],
    fields:  game::Column[>..]                    = [],
    tables:  dictionary<const u8[:], game::Table> = dictionary<const u8[:], game::Table> {},
    strings: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
}

fn gem_table(d: GemData&, name: u8[:]) -> game::Table {
    let found = d.tables.get(name);
    if found { return found; }
    return game::Table { "", d.fields[..0], 8, 0, 0, 0 };
}

enum GemUse { Catalogue, Skill, Support, Command, Keywords }

struct GemTable { use: GemUse, name: const u8[:], required: bool = false }
let GEM_TABLES = [
    GemTable { GemUse.Catalogue, "BaseItemTypes", true },
    GemTable { GemUse.Catalogue, "ItemClasses", true },
    GemTable { GemUse.Catalogue, "ClientStrings", true },
    GemTable { GemUse.Catalogue, "SkillGems", true },
    GemTable { GemUse.Catalogue, "GemEffects" },
    GemTable { GemUse.Catalogue, "GrantedEffects" },
    GemTable { GemUse.Catalogue, "Tags" },
    GemTable { GemUse.Catalogue, "FlavourText" },
    GemTable { GemUse.Skill, "ActiveSkills", true },
    GemTable { GemUse.Skill, "GrantedEffectStatSets", true },
    GemTable { GemUse.Skill, "GrantedEffectStatSetsPerLevel", true },
    GemTable { GemUse.Skill, "GrantedEffectsPerLevel", true },
    GemTable { GemUse.Skill, "Stats", true },
    GemTable { GemUse.Skill, "GemTags", true },
    GemTable { GemUse.Skill, "ItemExperienceTypes" },
    GemTable { GemUse.Skill, "ItemExperiencePerLevel" },
    GemTable { GemUse.Skill, "CostTypes" },
    GemTable { GemUse.Skill, "GrantedEffectQualityStats" },
    GemTable { GemUse.Skill, "GrantedEffectLabels" },
    GemTable { GemUse.Skill, "ActiveSkillWeaponRequirement" },
    GemTable { GemUse.Skill, "WieldableClasses" },
    GemTable { GemUse.Skill, "ItemClassCategories" },
    GemTable { GemUse.Skill, "Projectiles" },
    GemTable { GemUse.Skill, "ActiveSkillType" },
    GemTable { GemUse.Support, "SupportGems" },
    GemTable { GemUse.Support, "SupportGemFamily" },
    GemTable { GemUse.Support, "UncutGemTiers" },
    GemTable { GemUse.Command, "MinionType" },
    GemTable { GemUse.Command, "MonsterVarieties" },
    GemTable { GemUse.Keywords, "KeywordPopups" },
];

struct GemTableRequest { paths: const u8[:][:], layout: const u8[:] = "" }

root struct GemTablePlan {
    index:    storage::Index&,
    bytes:    u8[][>..]            = [],
    paths:    const u8[:][>..]     = [],
    requests: GemTableRequest[>..] = [],
}

fn gem_catalogue(plan: GemTablePlan&, d: GemData&, err: u8[>..]&, inspect: bool = false) -> bool {
    var preferred: const u8[:][>..] = [];
    var by_name = dictionary<const u8[:], i64> {};
    for table, i in GEM_TABLES {
        let lang = if table.use == GemUse.Keywords { "English" } else { d.lang };
        let at = plan.paths.len;
        for r in gem_root_count(lang) {
            for suffix in [".datc64", ".dat64", ".dat"] {
                plan.paths.push(plan.bytes.push(gem_candidate(lang, table.name, r, suffix))[..]);
            }
        }
        preferred.push(plan.paths[at]);
        by_name.insert(table.name, i);
        plan.requests.push(GemTableRequest { plan.paths[at..] });
    }
    // Place all first choices before the fallbacks. The storage reader can
    // stop its backward scan as soon as every preferred path is resolved.
    let count = preferred.len;
    for &entry in plan.requests { preferred.append(entry.paths[1..]); }
    if !storage::index_data(d.root, preferred, plan.index, count) { err.append("Cannot read gem index."); return false; }
    game::each_layout(2, d.build) { name, description =>
        let slot = by_name.get(name);
        if slot { plan.requests[slot].layout = description; }
    };
    if !inspect { return plan.load_tables(d, GemUse.Catalogue, err); }
    // Raw inspection can run on a minimal client without any rendering data.
    for name in ["BaseItemTypes", "ItemClasses", "SkillGems"] {
        if !plan.require_table(d, name, err) { return false; }
    }
    if gem_table(d, "SkillGems").count == 0 { return true; }
    return plan.require_table(d, "GemEffects", err) && plan.require_table(d, "GrantedEffects", err);
}

fn gem_table_file(root: u8[:], table: GemTable, paths: const u8[:][:], index: storage::Index&, found: bool&, err: u8[>..]&) -> u8[>..] {
    var raw: u8[>..] = [];
    for path in paths {
        var present = false;
        if storage::load_checked(root, path, index, raw, present) { found = true; break; }
        if present { format(err, "Cannot read ", table.name); break; }
    }
    if !found && table.required && err.len == 0 { format(err, "Cannot read ", table.name); }
    return raw;
}

fn load_table(plan: GemTablePlan&, d: GemData&, i: i64, required: bool, err: u8[>..]&) -> bool {
    var table = GEM_TABLES[i];
    table.required = required;
    let loaded = d.tables.get(table.name);
    if loaded {
        if required && loaded.width == 0 { format(err, "Cannot read ", table.name); return false; }
        return true;
    }
    if i >= plan.requests.len { format(err, "No source for ", table.name); return false; }
    let entry .= plan.requests[i];
    let start = d.fields.len;
    d.fields.append(game::layout(entry.layout, 8));
    let cols = d.fields[start..];
    var found = false;
    let raw .= d.bytes.push(gem_table_file(d.root, table, entry.paths, plan.index, found, err));
    if err.len > 0 { return false; }
    if !found {
        d.tables.insert(GEM_TABLES[i].name, game::Table { "", cols, 8, 0, 0, 0 });
        return true;
    }
    let t = game::open_dat(raw, cols, 8);
    if t.width == 0 {
        format(err, "Unexpected DAT layout for ", table.name, ". Check --patch and the local game files.");
        return false;
    }
    d.tables.insert(GEM_TABLES[i].name, t);
    return true;
}

fn require_table(plan: GemTablePlan&, d: GemData&, name: u8[:], err: u8[>..]&) -> bool {
    for table, i in GEM_TABLES {
        if table.name == name { return plan.load_table(d, i, true, err); }
    }
    format(err, "Unknown gem table ", name);
    return false;
}

fn load_tables(plan: GemTablePlan&, d: GemData&, use: GemUse, err: u8[>..]&) -> bool {
    for table, i in GEM_TABLES {
        if table.use == use && !plan.load_table(d, i, table.required, err) { return false; }
    }
    return true;
}
