import std;
import game from "../game";
import storage from "../storage";

fn support_item_level(d: GemData&, tier: i64) -> i64 {
    if tier <= 1 { return 0; }
    let ladder = gem_table(d, "UncutGemTiers");
    let classes = gem_table(d, "ItemClasses");
    let base = gem_table(d, "BaseItemTypes");
    for i in ladder.count {
        if gem_int(ladder, i, "Tier") != tier { continue; }
        if gem_text(classes, gem_ref(ladder, i, "ItemClass"), "Id") != "UncutSupportGemStackable" { continue; }
        let level = gem_int(base, gem_ref(ladder, i, "BaseItemTypes"), "DropLevel");
        if level > 0 { return level; }
    }
    return 0;
}

fn skill_string(s: SkillData&, key: u8[:]) -> u8[>..] {
    var value: u8[>..] = [];
    let _ = gem_client_string(s.client, key, value);
    return value;
}

fn skill_equipment(page: SkillPage&, s: SkillData&, active: i64, links: game::Links&) {
    let ref = gem_ref(s.active, active, "WeaponRequirements");
    if ref < 0 { return; }
    let requirements = gem_table(s.client, "ActiveSkillWeaponRequirement");
    let wieldable = gem_table(s.client, "WieldableClasses");
    let classes = gem_table(s.client, "ItemClasses");
    let categories = gem_table(s.client, "ItemClassCategories");
    let items, ok = gem_list(requirements, ref, "WieldableClasses");
    if !ok { page.error.append("Invalid weapon requirements."); return; }
    var order: i64[>..] = [];
    var ids:   u8[>..]  = [];
    for i in items.count {
        let row = gem_ref(wieldable, items.integer(i), "ItemClass");
        if row < 0 || row >= classes.count { page.error.append("Invalid wieldable class."); return; }
        order.push(row);
        gem_comma(ids, gem_text(classes, row, "Id"));
    }
    page.field("item_class_id_restriction", ids);
    let label = gem_ref(requirements, ref, "String");
    var text: u8[>..] = [];
    if label >= 0 {
        let strings = gem_table(s.client, "ClientStrings");
        text.append(gem_text(strings, label, "Text"));
    } else {
        sort(order) { a, b => a < b };
        for row in order {
            let category = gem_text(categories, gem_ref(classes, row, "ItemClassCategory"), "Text");
            let name = gem_text(classes, row, "Name");
            if name.len > 0 {
                if category.len > 2 && category[0] == '[' && ends_with(category, "]") && !contains(category, '|') && !contains(category[..category.len - 1], ']') {
                    gem_comma(text, str(category[..category.len - 1], "|", name, "]"));
                } else { gem_comma(text, name); }
            } else if category.len > 0 { gem_comma(text, category); }
            else if s.client.lang == "English" { gem_comma(text, gem_text(classes, row, "Id")); }
        }
    }
    page.field("equipment_requirement", links.keywords(text, false));
}

fn support_fields(page: SkillPage&, s: SkillData&, pick: GemChoice, levels: GemLevels&, tier: i64) {
    page.field("is_support", "True");
    let level = support_item_level(s.client, tier);
    if level > 0 { page.field("support_item_level", level); }
    let multiplier = gem_int(s.timing, levels.timing.get(1), "ReservationMultiplier");
    if multiplier != 0 && multiplier != 100 { page.field("reservation_multiplier", multiplier); }
    let required = gem_int(s.skills, pick.gem, "MinLevelReq");
    // A support item's base level remains until a SupportGems row supplies
    // its lineage or tier rules. Placeholder effects have no such row.
    var show_level = gem_value(page.fields, "class_id") == "Support Skill Gem";
    var level_override = false;
    s.index.supports.rows(pick.gem) { row =>
        let family = gem_table(s.client, "SupportGemFamily");
        let ids, ok = gem_list(s.supports, row, "Family");
        if !ok { page.error.append("Invalid support family."); return; }
        var names: u8[>..] = [];
        for i in ids.count { gem_comma(names, gem_text(family, ids.integer(i), "Text")); }
        page.field("support_gem_category", names);
        let flavour = gem_ref(s.supports, row, "FlavourText");
        if flavour >= 0 {
            let flavours = gem_table(s.client, "FlavourText");
            page.field("flavour_text", game::flavour_text(gem_text(flavours, flavour, "Text")));
        }
        level_override = true;
        show_level = gem_int(s.supports, row, "IsLineage") != 0 || (tier == 0 && required > 1);
    };
    if show_level {
        let base = gem_table(s.client, "BaseItemTypes");
        let drop = gem_int(base, pick.base, "DropLevel");
        page.field("drop_level", drop);
        page.field("required_level", if level_override { required } else { drop });
    }
}

// These literal header inputs are also used by captured-source review.
const gem_header_tier_column = "CraftingLevel";
const gem_header_cast_column = "CastTime";
fn gem_header_tier(t: game::Table&, row: i64) -> i64 { return gem_int(t, row, gem_header_tier_column); }
fn gem_header_cast_time(t: game::Table&, row: i64) -> u8[>..] { return str(gem_int(t, row, gem_header_cast_column) / 1000.0); }

fn skill_header(page: SkillPage&, s: SkillData&, pick: GemChoice, levels: GemLevels&, files: storage::Index&, links: game::Links&, expected: u8[>..]&) -> bool {
    let base = gem_table(s.client, "BaseItemTypes");
    let classes = gem_table(s.client, "ItemClasses");
    let tags = gem_table(s.client, "GemTags");
    let cls = gem_ref(base, pick.base, "ItemClass");
    if cls < 0 || cls >= classes.count { page.error.append("Missing item class for gem."); return false; }
    let name = gem_text(s.variants, pick.variant, "Name");
    let id = gem_text(s.effects, pick.effect, "Id");
    let base_name = gem_text(base, pick.base, "Name");
    let display_name = gem_name(if name.len > 0 { name } else { base_name });
    // Item arguments lose surrounding whitespace. Stripping the placeholder
    // from a localized name such as "Compagnon : {0}" leaves a trailing space.
    if trim(display_name) != display_name || trim(id) != id {
        format(page.error, "Wrong granted effect or name for ", gem_text(s.variants, pick.variant, "Id"));
        return false;
    }
    page.field("name", display_name);
    if contains(display_name, ':') {
        var icon: u8[>..] = [];
        format_replaced(icon, display_name, ":", "");
        page.field("inventory_icon", icon);
    }
    if gem_int(s.skills, pick.gem, "IsVaalVariant") != 0 { page.field("is_vaal_skill_gem", "True"); }
    let vaal = gem_ref(s.skills, pick.gem, "VaalVariant_BaseItemType");
    if vaal >= 0 { page.field("vaal_variant_id", gem_text(base, vaal, "Id")); }
    page.field("class_id", gem_text(classes, cls, "Id"));
    page.field("rarity_id", "normal");
    page.field(if name.len > 0 { "base_item_id" } else { "metadata_id" }, gem_text(base, pick.base, "Id"));
    page.field("gem_effect_id", gem_text(s.variants, pick.variant, "Id"));
    page.field("skill_id", id);
    let extra, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects");
    let refs, good = gem_list(s.variants, pick.variant, "GemTags");
    if !ok || !good { page.error.append("Invalid gem effects or tags."); return false; }
    if extra.count > 0 {
        var ids: u8[>..] = [];
        for i in extra.count { gem_comma(ids, gem_text(s.effects, extra.integer(i), "Id")); }
        page.field("additional_skill_ids", ids);
    }
    page.field("size_x", gem_int(base, pick.base, "Width"));
    page.field("size_y", gem_int(base, pick.base, "Height"));
    var item_tags: u8[>..] = [];
    var help:      u8[>..] = [];
    if !gem_tags(s.client, files, pick.base, item_tags, help, page.error) { return false; }
    page.field("tags", item_tags);
    if help.len > 0 { page.field("help_text", skill_string(s, help)); }
    var names: u8[>..] = [];
    for i in refs.count { gem_comma(names, gem_text(tags, refs.integer(i), "Name")); }
    page.field("gem_tags", links.keywords(names, false, true));
    let tier = gem_header_tier(s.skills, pick.gem);
    page.field("gem_tier", tier);
    if levels.first > 1 { page.field("gem_min_level", levels.first); }
    let weights = [gem_int(s.skills, pick.gem, "StrengthRequirementPercent"), gem_int(s.skills, pick.gem, "DexterityRequirementPercent"), gem_int(s.skills, pick.gem, "IntelligenceRequirementPercent")];
    let total = weights[0] + weights[1] + weights[2];
    for key, i in ["strength_percent", "dexterity_percent", "intelligence_percent"] {
        let percent = if total > 0 { weights[i] * 100 / total } else { weights[i] };
        if percent > 0 { page.field(key, percent); }
    }
    let active = gem_ref(s.effects, pick.effect, "ActiveSkill");
    if levels.support { support_fields(page, s, pick, levels, tier); }
    else {
        if gem_value(page.fields, "class_id") == "Support Skill Gem" {
            let drop = gem_int(base, pick.base, "DropLevel");
            page.field("drop_level", drop);
            page.field("required_level", drop);
        }
        page.field("cast_time", gem_header_cast_time(s.effects, pick.effect));
    }
    let speed = s.index.projectiles.get(id);
    if speed { if speed != 0 { page.field("projectile_speed", scaled_gem_number(speed, 100)); } }
    let target = command_target(s, pick.effect);
    let display = if target >= 0 { gem_ref(s.effects, target, "ActiveSkill") } else { active };
    let displayed = gem_text(s.active, display, "DisplayedName");
    if displayed.len > 0 { page.field("active_skill_name", gem_name(displayed)); }
    var description = gem_text(s.active, display, "Description");
    if ends_with(description, "\n") { description.pop(); }
    if ends_with(description, "\r") { description.pop(); }
    if description.len == 0 && levels.support { description.append(gem_text(s.variants, pick.variant, "SupportText")); }
    if description.len > 0 {
        expected = links.keywords(description, false);
        page.field("gem_description", expected);
    }
    skill_equipment(page, s, active, links);
    return page.error.len == 0;
}
