import std;

// RecipeIds is keyed by the integer RecipeId, NOT by the physical record
// number. Resolve all locations from the same source build before rendering.
fn bench_modules(t: game::Table[:], out: Drafts&) {
    let source = t[0]; var options = rows(true); var costs = rows(true);
    var unlocks = game::Reader {}; unlocks.load(t[6]);
    let key = unlocks.physical("RecipeId"); if key < 0 { fail("Missing RecipeUnlockDisplay.RecipeId."); }
    unlocks.build_index(key);
    for i in source.count {
        var master = -1;
        let hideout = reference(source, i, "HideoutNPCsKey");
        if hideout >= 0 {
            let npc = reference(t[1], hideout, "Hideout_NPCsKey");
            if npc >= 0 { master = reference(t[2], npc, "NPCMasterKey"); }
        }
        begin_row(options); if master < 0 { string_field(options, "npc", "None"); } else { string_field(options, "npc", text_at(t[3], master, "Id")); }
        module_integer(options, "ordinal", source, i, "Order");
        var mod = reference(source, i, "AddMod"); if mod < 0 { mod = reference(source, i, "AddEnchantment"); }
        if mod >= 0 { string_field(options, "mod_id", text_at(t[4], mod, "Id")); }
        fn positive(field: u8[:], label: u8[:]) {
            let n = integer_at(source, i, field); if n > 0 { raw_field(options, label, str(n)); }
        }
        fn optional(field: u8[:], label: u8[:]) {
            let s = text_at(source, i, field); if s.len > 0 { string_field(options, label, s); }
        }
        positive("RequiredLevel", "required_level"); optional("Name", "name");
        let classes = list_at(source, i, "ItemClasses");
        if classes.count > 0 {
            raw_field(options, "item_classes", league_ids(t[5], classes, "Name"));
            raw_field(options, "item_classes_ids", league_ids(t[5], classes));
        }
        positive("Links", "links"); optional("SocketColours", "socket_colours"); positive("Sockets", "sockets"); optional("Description", "description");
        let recipes = list_at(source, i, "RecipeIds");
        if recipes.count > 0 {
            var names = str("");
            for j in recipes.count {
                let found = unlocks.lookup(recipes.integer(j)).only();
                if !found.valid { fail(str("Unknown or ambiguous unlock recipe ID ", recipes.integer(j))); }
                var location = text_at(t[6], found.index, "UnlockDescription");
                if location.len == 0 { let area = reference(t[6], found.index, "UnlockArea"); if area >= 0 { location = text_at(t[7], area, "Name"); } }
                if j > 0 { names.append(", "); } names.append(location);
            }
            string_field(options, "recipe_unlock_location", names);
        }
        module_integer(options, "rank", source, i, "Tier");
        let categories = list_at(source, i, "CraftingItemClassCategories");
        if categories.count > 0 { raw_field(options, "item_class_categories", league_ids(t[8], categories, "Text")); }
        string_field(options, "affix_type", text_at(t[9], reference(source, i, "SortCategory"), "Id"));
        raw_field(options, "id", str(i)); end_row(options);
        let currencies = list_at(source, i, "Cost_BaseItemTypes"); let values = list_at(source, i, "Cost_Values");
        if currencies.count != values.count { fail(str("Mismatched crafting bench costs at row ", i)); }
        for j in values.count {
            begin_row(costs); raw_field(costs, "option_id", str(i));
            string_field(costs, "name", text_at(t[10], currencies.integer(j), "Name"));
            raw_field(costs, "amount", str(values.integer(j))); end_row(costs);
        }
    }
    finish_rows(options, out, "Crafting bench", "crafting_bench_options");
    finish_rows(costs, out, "Crafting bench", "crafting_bench_options_costs");
}
