namespace profiling;
import game from "../game";
import dictionary;
import std;

// Native numbered item, mod, gem and passive export streams.
root struct ItemDrafts {
    ids:   const u8[:][>..]                     = [],
    keys:  u8[>..]                              = [],
    pages: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
}

root struct DraftFields {
    names:  const u8[:][>..]                     = [],
    values: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
}

fn parse_fields(fields: DraftFields&, page: u8[:]) -> bool {
    if !ends_with(page, "\n}}") { return false; }
    let prefix, remaining, separator = split_once(page[..page.len - 3], "\n|");
    var tail = remaining; var more = separator;
    while more {
        let part, next, has = split_once(tail, "\n|"); tail = next; more = has;
        let raw, text, ok = split_once(part, '=');
        let key = trim(raw);
        if !ok || key.len == 0 || !fields.values.insert(key, trim(text)) { return false; }
        fields.names.push(key);
    }
    return fields.names.len > 0;
}

// A callback sees each validated page once. Keep the fields scoped to its
// iteration; consumers that only need the records needn't retain pages.
fn visit_drafts<F>(text: u8[:], topic: u8[:]) -> bool {
    let header = if topic == "mod" { "{{Mod\n" } else if topic == "passive" { "{{Passive skill\n" } else { "{{Item\n" };
    let boundary = str("\n\n", header);
    let metadata = topic == "gem" || topic == "item";
    var start = 0;
    var count = 0; var fields = DraftFields {};
    while start < text.len {
        let tail = text[start..];
        if !starts_with(tail, header) { return false; }
        let next = find(tail, boundary);
        let end = if next >= 0 { next } else if ends_with(tail, "\n") { tail.len - 1 } else { tail.len };
        let page = tail[..end];
        fields.names.clear(); fields.values.clear();
        if !fields.parse_fields(page) { return false; }
        let primary = fields.values.get(if metadata { "metadata_id" } else { "id" });
        let alias = fields.values.get("base_item_id");
        if topic == "gem" && primary && alias { return false; }
        let id = if topic == "gem" && !primary { alias } else { primary };
        guard id else { return false; }
        if id.len == 0 || contains(id, '\n') || (metadata && !starts_with(id, "Metadata/Items/") && !(topic == "gem" && starts_with(id, "Metadata/items/"))) { return false; }
        if topic == "gem" {
            let variant = fields.values.get("gem_effect_id");
            if contains(id, '#') || (variant && (variant.len == 0 || contains(variant, '#') || contains(variant, '\n'))) { return false; }
        }
        if !F(id[..], page, fields) { return false; }
        count++; start += end + 2;
    }
    return count > 0;
}
fn index_items(d: ItemDrafts&, text: u8[:], topic: u8[:] = "item") -> bool {
    if text.len == 0 { return d.ids.len > 0; }
    return visit_drafts(text, topic) { id, page, fields =>
        if topic == "gem" {
            let variant = fields.values.get("gem_effect_id");
            let offset = d.keys.len;
            d.keys.append(id);
            if variant { d.keys.push('#'); d.keys.append(variant); }
            d.ids.push(d.keys[offset..]);
        } else { d.ids.push(id); }
        d.pages.insert(d.ids[d.ids.len - 1], page)
    };
}

// These streams have one record per identity rather than gem variants.
fn each_record<F>(text: u8[:], topic: u8[:]) -> bool {
    if topic == "gem" { abort(topic); }
    var seen = dictionary<const u8[:], bool> {};
    return visit_drafts(text, topic) { id, page, fields =>
        seen.insert(id, true) && F(id, page, fields)
    };
}

// Integer components consumed by equipment.goose in PoE 2, by owner.
fn component_fields(table: u8[:]) -> const u8[:] {
    if table == "AttributeRequirements.dat" { return "ReqStr ReqDex ReqInt"; }
    if table == "WeaponTypes.dat" { return "DamageMin DamageMax RangeMax Speed CritChance ReloadTime"; }
    if table == "ArmourTypes.dat" { return "Armour Evasion EnergyShield Ward IncreasedMovementSpeed"; }
    if table == "ShieldTypes.dat" { return "Block"; }
    if table == "Flasks.dat" { return "LifePerUse ManaPerUse RecoveryTime"; }
    return "";
}

struct ComponentEdit { owner: i32, before: i32, after: i32, field: i32 }

// Compare this component without promoting its key into the generic graph.
fn component_owners(table: u8[:], old: game::Table&, now: game::Table&, base: Anchor&, owners: i32[>..]&, edits: ComponentEdit[>..]? = null) -> bool {
    let key = "BaseItemType";
    let fields = words(component_fields(table));
    if fields.len == 0 { return false; }
    var left: game::Column[>..] = []; var right: game::Column[>..] = [];
    for name in fields {
        let a = old.column(name); let b = now.column(name);
        if a.encoding != "int" || b.encoding != "int" { return false; }
        left.push(a); right.push(b);
    }
    var map: i32[>..] = [];
    if !align(old, now, map, key, base).valid { return false; }
    var retained: bool[>..] = []; retained.resize(now.count, false);
    let previous = old.column(key); let current = now.column(key);
    for hit, row in map {
        let source = old.cells(row, previous);
        let owner = base.map[source.integer(0)];
        if owner < 0 { continue; }
        if hit < 0 { owners.push(owner); continue; }
        retained[hit] = true;
        var changed = false;
        for a, i in left {
            if compare_cell(old, row, a, now, hit, right[i], null) != Delta.Same {
                changed = true;
                if edits { edits.push(ComponentEdit { owner, row as i32, hit, i as i32 }); }
            }
        }
        if changed { owners.push(owner); }
    }
    for found, row in retained {
        if !found { let dest = now.cells(row, current); owners.push(dest.integer(0) as i32); }
    }
    return true;
}

// Only link a field when the renderer reads a known column. In particular,
// derived stat text and passive tree connections need independent evidence.
fn source_column(topic: u8[:], field: u8[:]) -> u8[>..] {
    if topic == "gem" {
        if field == "cast_time" { return str("CastTime"); }
        if field == "gem_tags" { return str("GemTags"); }
        if field == "gem_description" { return str("SupportText"); }
        if field == "additional_skill_ids" { return str("AdditionalGrantedEffects"); }
        return [];
    }
    if field == "name" { return str("Name"); }
    if topic == "item" {
        let fields = ["required_strength", "required_dexterity", "required_intelligence", "physical_damage_min", "physical_damage_max", "attack_speed", "critical_strike_chance", "reload_time", "weapon_range", "block", "movement_speed"];
        let columns = ["ReqStr", "ReqDex", "ReqInt", "DamageMin", "DamageMax", "Speed", "CritChance", "ReloadTime", "RangeMax", "Block", "IncreasedMovementSpeed"];
        for key, i in fields { if key == field { return str(columns[i]); } }
        return [];
    }
    if topic == "mod" {
        if field == "tags" { return str("ImplicitTags"); }
        if field == "mod_groups" { return str("Families"); }
    } else {
        if field == "is_keystone" { return str("IsKeystone"); }
        if field == "is_notable" { return str("IsNotable"); }
    }
    if starts_with(field, "stat") && field.len > 6 && field[4] >= '1' && field[4] <= '8' {
        let suffix = field[5..];
        if topic == "mod" {
            if suffix == "_min" { return str("Stat", field[4..5], "Min"); }
            if suffix == "_max" { return str("Stat", field[4..5], "Max"); }
            if suffix == "_id" { return str("Stat", field[4..5]); }
        } else {
            if suffix == "_value" { return str("Stat", field[4..5], "Value"); }
            if suffix == "_id" { return str("Stats"); }
        }
    }
    return [];
}

// A changed public stat slot is supporting evidence for changed prose, not
// proof that the renderer selected a particular rule or used every slot.
fn stat_text_input(old: DraftFields&, now: DraftFields&, slot: u8[:]) -> bool {
    if !starts_with(slot, "stat") || slot.len < 8 || slot[4] < '1' || slot[4] > '8' { return false; }
    let suffix = slot[5..];
    if suffix != "_min" && suffix != "_max" && suffix != "_id" && suffix != "_value" { return false; }
    let x = old.values.get(slot); let y = now.values.get(slot);
    if (!x && !y) || (x && y && x == y) { return false; }
    let a = old.values.get("stat_text"); let b = now.values.get("stat_text");
    return (a || b) && !(a && b && a == b);
}

fn tree_field(name: u8[:]) -> bool {
    if name == "connections" { return true; }
    if !starts_with(name, "tree") { return false; }
    var i = 4;
    while i < name.len && name[i] >= '0' && name[i] <= '9' { i++; }
    return i > 4 && (name[i..] == "_connections" || name[i..] == "_id");
}
