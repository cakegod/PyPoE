namespace game;
import std;

// The client indexes these lists from one and leaves holes between codes.
fn mod_domains(first: bool, patch: u8[:]) -> const u8[:][>..] {
    if first {
        return words("item flask monster chest area - templar_relic - crafted jewel atlas leaguestone abyss_jewel map_device dummy delve delve_area synthesis_a synthesis_globals synthesis_bonus affliction_jewel heist_area heist_npc heist_trinket watchstone veiled expedition_relic unveiled primordial_altar sentinel memory_lines sanctum_relic crucible_remnant tincture affliction_charm necropolis_monster map_relic brequel_graft deepwater_chart deepwater_border mercenary ducat_crafted harvest_tree legion_monolith");
    }
    var names = words("item flask monster chest strongbox area - sanctum_relic - crafted misc atlas leaguestone - map_device dummy - delve_area synthesis_a synthesis_globals synthesis_bonus affliction_jewel heist_area heist_npc heist_trinket watchstone veiled desecrated");
    let modern = patch.len == 0 || at_least(patch, "1.0.0.1");
    if modern { names.push("reforged"); names.push("conquerors"); }
    names.append(words("expedition_relic - sentinel memory_line sanctified_relic tablet ultimatum_key vault_key incursion_limb"));
    if modern { names.push("assassin_coin"); }
    return names;
}

fn mod_generations(first: bool) -> const u8[:][>..] {
    if first {
        return words("prefix suffix unique nemesis corrupted bloodlines torment tempest talisman enchantment essence - bestiary delve_area synthesis_a synthesis_globals synthesis_bonus blight blight_tower monster_affliction flask_enchantment_enkindling flask_enchantment_instilling expedition_logbook scourge_benefit scourge_detriment scourge_gimmick - searing_exarch_implicit eater_of_worlds_implicit - crucible_tree crucible_tree_mutation azmeri_empowered_monster necropolis_monster necropolis_devoted_monster memory_altar deepwater_voyage_planner");
    }
    return words("prefix suffix unique nemesis corrupted bloodlines torment tempest talisman - essence - bestiary delve_area synthesis_a synthesis_globals synthesis_bonus blight - monster_affliction - - expedition_logbook - - scourge_gimmick - - - - - - instilled azmeri_empowered_monster");
}

fn mod_code(names: const u8[:][:], raw: u8[:]) -> i64 {
    if raw.len == 0 { return 0; }
    var key = str(trim(raw)); to_lower(key);
    for c, i in key { if c == ' ' || c == '-' { key[i] = '_'; } }
    for name, i in names { if key == name && name != "-" { return i + 1; } }
    return -1;
}

fn mod_matches(domain: i64, generation: i64, mode: i64, want_domain: i64, want_generation: i64, want_mode: i64) -> bool {
    return (want_domain == 0 || domain == want_domain) && (want_generation == 0 || generation == want_generation) && (want_mode == 0 || mode == 0 || mode == want_mode);
}

fn mod_csd(first: bool, name: u8[:], generation: i64) -> const u8[:] {
    if name == "monster" { return "monster_stat_descriptions.csd"; }
    if name == "chest" || name == "strongbox" { return "chest_stat_descriptions.csd"; }
    if name == "deepwater_border" || (name == "deepwater_chart" && generation == 37) { return "deepwater_implicit_stat_descriptions.csd"; }
    if name == "area" || name == "deepwater_chart" || name == "delve_area" || name == "map_device" || name == "crafted" || (!first && (name == "synthesis_a" || name == "synthesis_bonus" || name == "heist_area")) { return "map_stat_descriptions.csd"; }
    if name == "atlas" || (first && name == "watchstone") { return "atlas_stat_descriptions.csd"; }
    if name == "leaguestone" { return "leaguestone_stat_descriptions.csd"; }
    if name == "heist_npc" { return "heist_equipment_stat_descriptions.csd"; }
    if name == "sentinel" { return "sentinel_stat_descriptions.csd"; }
    if name == "templar_relic" || (!first && name == "sanctum_relic") { return "sanctum_relic_stat_descriptions.csd"; }
    if name == "expedition_relic" { return if first { "expedition_relic_stat_descriptions.csd" } else { "expedition_relic_special_stat_descriptions.csd" }; }
    if name == "tablet" { return "tablet_stat_descriptions.csd"; }
    if name == "primordial_altar" { return "primordial_altar_stat_descriptions.csd"; }
    if name == "tincture" { return "tincture_stat_descriptions.csd"; }
    if name == "map_relic" { return "atlas_relic_stat_descriptions.csd"; }
    if name == "brequel_graft" { return "graft_stat_descriptions.csd"; }
    if name == "harvest_tree" { return "harvest_stat_descriptions.csd"; }
    if name == "legion_monolith" { return "legion_stat_descriptions.csd"; }
    return "stat_descriptions.csd";
}
