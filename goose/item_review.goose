import item_history;
import std;
import json;

// A lookup can name a variant alone. An exported variant also needs a skill.
fn item_identity(fields: json::Node&, expected: u8[:] = "") -> const u8[:], const u8[:] {
    let base = json::member(fields, "base_item_id");
    let direct = json::member(fields, "metadata_id");
    var selected: json::Node? = direct;
    if base { selected .= base; }
    let id, ok = json::as_string(selected);
    if !ok || (base && direct) || !valid_metadata(id) || (expected.len > 0 && expected != id) { return "", "Item identity requires exactly one explicit game metadata ID"; }
    for key in ["skill_id", "gem_effect_id"] {
        let attr = json::member(fields, key);
        if attr {
            let text, valid = json::as_string(attr);
            if !valid || !baseline_id(text) { return "", if key == "skill_id" { "Invalid Item identity field skill_id" } else { "Invalid Item identity field gem_effect_id" }; }
        }
    }
    if expected.len > 0 && json::member(fields, "gem_effect_id") && !json::member(fields, "skill_id") { return "", "A gem variant requires an explicit skill_id"; }
    return id, "";
}
fn guided_error(article: u8[:], fields: GemField[:]) -> const u8[:] {
    var historical = false;
    var at = 0;
    while at < article.len {
        let start = find(article[at..], "{{");
        if start < 0 { break; }
        at += start + 2;
        let begin = at;
        while at < article.len && !contains("{|}", article[at]) { at++; }
        if at == article.len || article[at] == '{' { continue; }
        var name: u8[>..] = [];
        for c in folded(article[begin..at]) { if !is_space(c) && c != '_' { name.push(c); } }
        let tag = if starts_with(name, "template:") { name[9..] } else { name[..] };
        if tag == "bots" || tag == "nobots" { return "Article has bot restrictions"; }
        if tag == "historicalcontent" || tag == "unreleased" { historical = true; }
    }
    if historical { return "Article is marked as historical or unreleased"; }
    let kind = gem_value(fields, "class_id");
    if skill_gem_class(kind) || uncut_gem_class(kind) || (any(fields) { gem_table_field(it.key) || command_word("gem_format skill_id gem_effect_id", it.key) }) { return "Gem infobox"; }
    if kind.len == 0 || gem_value(fields, "base_item").len > 0 || (any(fields) { it.key == "rarity_id" && it.value != "normal" }) { return "Expected an ordinary base item, not a unique or unidentified item"; }
    if gem_value(fields, "removal_version").len > 0 || folded(gem_value(fields, "release_version")) == "unreleased" || (any(fields) { it.key == "is_in_game" && !command_word("yes true 1", folded(it.value)) }) { return "Item is marked as historical or unavailable"; }
    return "";
}
struct GemCapabilities { editable: bool = false, owned: bool = false, progression: bool = false, stat_text: bool = false }
fn numbered_key(value: u8[:], prefix: u8[:]) -> bool {
    return starts_with(value, prefix) && value.len > prefix.len && value[prefix.len] != '0' && (all(value[prefix.len..]) { digit(it) });
}
fn gem_capabilities(key: u8[:]) -> GemCapabilities {
    if gem_table_field(key) || command_word("gem_format gem_level_count gem_fixed_level", key) { return GemCapabilities { false, true, true }; }
    if command_word("gem_effect_id is_vaal_skill_gem vaal_variant_id", key) { return GemCapabilities { false, true }; }
    if key == "gem_min_level" { return GemCapabilities { true, true, true }; }
    if command_word("gem_tags gem_tier support_item_level gem_description active_skill_name additional_skill_ids is_support support_gem_category item_class_id_restriction equipment_requirement cast_time max_level stat_text strength_percent dexterity_percent intelligence_percent", key) { return GemCapabilities { true, true, false, key == "stat_text" }; }
    let quality = starts_with(key, "quality_type");
    let section = starts_with(key, "skill_section");
    let prefix, suffix, more = split_once(if quality { key[8..] } else if section { key[6..] } else { key }, '_');
    if section { return GemCapabilities { false, numbered_key(prefix, "section") && command_word("name kind text", suffix) }; }
    let common = prefix == "static";
    if quality {
        if !numbered_key(prefix, "type") || suffix.len == 0 { return GemCapabilities {}; }
    } else if !common && numbered_key(prefix, "level") {
        if !more { return GemCapabilities { true, true, true }; }
        if suffix.len == 0 { return GemCapabilities {}; }
    } else if !common || !more { return GemCapabilities {}; }
    if suffix == "stat_text" { return GemCapabilities { true, true, true, true }; }
    if quality && suffix == "breakpoints" { return GemCapabilities { true, prefix == "type1", true }; }
    let stat, attr, sep = split_once(suffix, '_');
    if numbered_key(stat, "stat") && (attr == "id" || attr == "value") { return GemCapabilities { true, true, true }; }
    if !quality && gem_mechanical(suffix, "1", common) { return GemCapabilities { true, true, true }; }
    return GemCapabilities { true };
}

// A zero from an integer DAT column is evidence; a false, null or
// floating-point zero in a saved projection must not clear an editor's field.
fn source_evidence(key: const u8[:], value: json::Node?, cleared: const u8[:][>..]&) -> u8[>..] {
    if !command_word("required_strength required_dexterity required_intelligence armour_min armour_max evasion_min evasion_max energy_shield_min energy_shield_max movement_speed reload_time flask_life flask_mana flask_duration stack_size_currency_tab crafting_mod_level_min crafting_item_level_max required_level ward_min ward_max spirit", key) { return str(""); }
    let n, ok = json::as_i64(value);
    if !ok { return str("Missing client value for ", key); }
    if n < 0 && key != "movement_speed" { return str("Invalid client value for ", key); }
    if n == 0 && key != "spirit" { cleared.push(key); }
    return str("");
}
fn range_bound(text: u8[:]) -> i64 {
    let integer, fraction, point = split_once(text, '.');
    if integer.len == 0 || !(all(integer) { digit(it) }) || (point && (fraction.len == 0 || !(all(fraction) { it == '0' }))) { return -1; }
    let n, ok = parse_int(integer);
    return if ok { n } else { -1 };
}
fn range_error(fields: GemField[:], game_id: i64) -> u8[>..] {
    for stem in ["physical_damage", "armour", "evasion", "energy_shield", "ward"] {
        let low = str(stem, "_min"); let high = str(stem, "_max");
        if !(any(fields) { it.key == low || it.key == high }) { continue; }
        let a = range_bound(gem_value(fields, low)); let b = range_bound(gem_value(fields, high));
        if a < 0 || b < a || (game_id == 2 && stem != "physical_damage" && a != b) { return str("Review ", stem, " range before replacing it"); }
    }
    return str("");
}
