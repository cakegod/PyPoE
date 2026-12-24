import std;

fn module_integer(rows: Rows&, key: u8[:], table: game::Table&, i: i64, column: u8[:]) {
    raw_field(rows, key, str(integer_at(table, i, column)));
}

fn synthesis_module(t: game::Table[:], out: Drafts&) {
    for topic in 2 {
        let source = t[topic]; var list = rows(true);
        for i in source.count {
            begin_row(list);
            if topic == 0 { string_field(list, "id", text_at(source, i, "Id")); }
            else { string_field(list, "mod_id", text_at(t[2], reference(source, i, "ModsKey"), "Id")); }
            for key, j in ["MinLevel", "MaxLevel", "Weight"] {
                let names = ["min_level", "max_level", "weight"];
                module_integer(list, names[j], source, i, key);
            }
            if topic == 0 {
                string_field(list, "name", text_at(source, i, "Name"));
                module_integer(list, "size", source, i, "SynthesisAreaSizeKey");
            }
            end_row(list);
        }
        finish_rows(list, out, "Synthesis", if topic == 0 { "synthesis_areas" } else { "synthesis_global_mods" });
    }
}

fn blight_module(t: game::Table[:], out: Drafts&) {
    let source = t[0]; let types = t[2]; var recipes = rows(true); var items = rows(true); var towers = rows(true);
    for i in source.count {
        let id = text_at(source, i, "Id");
        begin_row(recipes); string_field(recipes, "id", id);
        let result = reference(source, i, "BlightCraftingResultsKey");
        if result >= 0 {
            let mod = reference(t[1], result, "Mod"); let passive = reference(t[1], result, "PassiveSkill");
            if mod >= 0 { string_field(recipes, "modifier_id", text_at(t[5], mod, "Id")); }
            if passive >= 0 { string_field(recipes, "passive_id", text_at(t[6], passive, "Id")); }
        }
        string_field(recipes, "type", text_at(types, reference(source, i, "BlightCraftingTypesKey"), "Id")); end_row(recipes);
        let oils = list_at(source, i, "BlightCraftingItemsKeys");
        for j in oils.count {
            begin_row(items); raw_field(items, "ordinal", str(j + 1)); string_field(items, "recipe_id", id);
            string_field(items, "item_id", text_at(t[4], reference(t[3], oils.integer(j), "Oil"), "Id")); end_row(items);
        }
    }
    let table = t[7]; var costs = game::Reader {}; costs.load(t[8]);
    let col = costs.physical("BlightTowersKey"); if col < 0 { fail("Missing BlightTowersKey."); }
    costs.build_index(col, true);
    for i in table.count {
        begin_row(towers);
        for key in ["Id", "Name", "Description", "Tier"] {
            let s = text_at(table, i, key); if key == "Tier" && s.len == 0 { continue; }
            string_field(towers, folded(key), s);
        }
        module_integer(towers, "radius", table, i, "Radius");
        let icon = text_at(table, i, "Icon");
        let prefix = "Art/2DArt/UIImages/InGame/Blight/Tower Icons";
        if starts_with(icon, prefix) {
            let stem = str(prefix, "/Icon");
            string_field(towers, "icon", str("File:", if starts_with(icon, stem) { icon[stem.len..] } else { icon[..] }, " tower icon.png"));
        }
        let matches = costs.lookup(i);
        if matches.count == 0 { fail(str("No level cost for Blight tower row ", i)); }
        module_integer(towers, "cost", t[8], matches.at(0).index, "Cost");
        end_row(towers);
    }
    finish_rows(recipes, out, "Blight", "blight_crafting_recipes");
    finish_rows(items, out, "Blight", "blight_crafting_recipes_items");
    finish_rows(towers, out, "Blight", "blight_towers");
}

fn league_ids(target: game::Table&, links: game::Cells&, key: u8[:] = "Id") -> u8[>..] {
    var ids = str("{");
    for i in links.count { if i > 0 { ids.append(",\n"); } ids.append(first_quote(text_at(target, links.integer(i), key), true)); }
    ids.push('}'); return ids;
}
fn delve_module(t: game::Table[:], out: Drafts&) {
    var scaling = rows(true); var resources = rows(true); var upgrades = rows(true); var stats = rows(true); var fossils = rows(true); var weights = rows(true);
    let basenames = ["depth", "monster_level", "sulphite_cost", "darkness_resistance", "light_radius", "monster_life", "monster_damage"];
    for i in t[0].count {
        begin_row(scaling);
        for k, j in ["Depth", "MonsterLevel", "SulphiteCost", "DarknessResistance", "LightRadius", "MoreMonsterLife", "MoreMonsterDamage"] { module_integer(scaling, basenames[j], t[0], i, k); }
        end_row(scaling);
    }
    for i in t[1].count {
        begin_row(resources); module_integer(resources, "area_level", t[1], i, "AreaLevel"); module_integer(resources, "sulphite", t[1], i, "Sulphite"); end_row(resources);
    }
    let table = t[2];
    for i in table.count {
        let category = game::enum_label("DelveUpgradeType", integer_at(table, i, "DelveUpgradeTypeKey"));
        if category.len == 0 { fail(str("Unknown Delve upgrade type at row ", i)); }
        let level = str(integer_at(table, i, "UpgradeLevel"));
        begin_row(upgrades); string_field(upgrades, "type", category); raw_field(upgrades, "level", level);
        module_integer(upgrades, "cost", table, i, "Cost"); end_row(upgrades);
        let ids = list_at(table, i, "StatsKeys"); let amounts = list_at(table, i, "StatValues");
        if ids.count != amounts.count {
            if ids.count != 1 || amounts.count != 2 || text_at(t[4], ids.integer(0), "Id") != "delve_dynamite_radius_+%" { fail(str("Mismatched Delve upgrade stat values at row ", i)); }
        }
        for j in ids.count {
            begin_row(stats); string_field(stats, "type", category); raw_field(stats, "level", level);
            string_field(stats, "id", text_at(t[4], ids.integer(j), "Id")); raw_field(stats, "value", str(amounts.integer(j))); end_row(stats);
        }
    }
    let mods = t[3];
    for i in mods.count {
        let id = text_at(t[5], reference(mods, i, "BaseItemTypesKey"), "Id"); if find(id, "RandomFossilOutcome") >= 0 { continue; }
        begin_row(fossils); string_field(fossils, "base_item_id", id);
        let labels = ["added_modifier_ids", "forced_modifier_ids", "sell_price_modifier_ids"];
        for k, j in ["AddedModsKeys", "ForcedAddModsKeys", "SellPrice_ModsKeys"] { let refs = list_at(mods, i, k); raw_field(fossils, labels[j], league_ids(t[6], refs)); }
        for k, j in ["ForbiddenDelveCraftingTagsKeys", "AllowedDelveCraftingTagsKeys"] {
            let refs = list_at(mods, i, k); var vals = str("{");
            for n in refs.count { if n > 0 { vals.append(",\n"); } vals.append(first_quote(text_at(t[8], reference(t[7], refs.integer(n), "TagsKey"), "Id"))); }
            vals.push('}'); raw_field(fossils, if j == 0 { "forbidden_tags" } else { "allowed_tags" }, vals);
        }
        module_integer(fossils, "corrupted_essence_chance", mods, i, "CorruptedEssenceChance");
        let bools = ["can_mirror", "can_quality", "can_roll_white_sockets", "is_lucky"];
        for k, j in ["CanMirrorItem", "CanImproveQuality", "CanRollWhiteSockets", "HasLuckyRolls"] { raw_field(fossils, bools[j], if integer_at(mods, i, k) == 1 { "true" } else { "false" }); }
        end_row(fossils);
        for kind, j in ["NegativeWeight", "Weight"] {
            let tags = list_at(mods, i, str(kind, "_TagsKeys")); let vals = list_at(mods, i, str(kind, "_Values"));
            if tags.count != vals.count { fail(str("Mismatched fossil weights for ", id)); }
            for n in tags.count {
                begin_row(weights); string_field(weights, "base_item_id", id); string_field(weights, "type", if j == 0 { "override" } else { "added" });
                raw_field(weights, "ordinal", str(n)); string_field(weights, "tag", text_at(t[8], tags.integer(n), "Id"));
                raw_field(weights, "weight", str(vals.integer(n))); end_row(weights);
            }
        }
    }
    finish_rows(scaling, out, "Delve", "delve_level_scaling"); finish_rows(resources, out, "Delve", "delve_resources_per_level");
    finish_rows(upgrades, out, "Delve", "delve_upgrades"); finish_rows(stats, out, "Delve", "delve_upgrade_stats");
    finish_rows(fossils, out, "Delve", "fossils"); finish_rows(weights, out, "Delve", "fossil_weights");
}
