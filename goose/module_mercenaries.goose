import std;

// The same skill/support can appear in many builds; an icon is emitted once
// and only when its explicit destination was requested.
fn merc_icon(root: u8[:], art: Drafts&, images: bool, rows: Rows&, path: u8[:], kind: u8[:]) {
    if path.len == 0 { return; }
    var cleaned = str(""); format_replaced(cleaned, path, ".dds", "");
    let parts = split(cleaned, '/'); let name = parts[parts.len - 1]; string_field(rows, "icon", name);
    if !images { return; }
    let file = str(name, " mercenary ", kind, " icon.dds");
    for p in art.pages { if p.label == file { return; } }
    page(art, file, dds(root, path));
}

fn merc_row_ids(rows: Rows&, key: u8[:], refs: game::Cells&, target: const game::Table&) {
    if refs.count == 0 { return; }
    var list = str("{");
    for j in refs.count { let id = refs.integer(j);
        if id < 0 || id >= target.count { fail(str("Invalid mercenary skill reference: ", id)); }
        if j > 0 { list.append(",\n"); } list.append(str(id));
    }
    list.push('}'); raw_field(rows, key, list);
}

fn mercenary_modules(root: u8[:], t: const game::Table[:], ctx: StatContext&, file: i64, english: bool, out: Drafts&, imgs: Drafts&, images: bool) {
    var classes = rows(true); var builds = rows(true); var extra = rows(true); var skills = rows(true); var supports = rows(true); var values = rows(true);
    for i in t[0].count {
        begin_row(classes); string_field(classes, "id", text_at(t[0], i, "Id")); string_field(classes, "house", text_at(t[0], i, "HouseName"));
        ref_id(classes, "attribute", t[0], i, "Attribute", t[1]); end_row(classes);
    }
    let source = t[2];
    for i in source.count {
        begin_row(builds); string_field(builds, "id", text_at(source, i, "Id")); ref_id(builds, "class_id", source, i, "Class", t[0]);
        for n in 3 {
            let key = str("Skills", n + 1);
            if n > 0 {
                let count = integer_at(source, i, str(key, "Count"));
                if count > 0 { raw_field(builds, if n == 1 { "secondary_skill_count" } else { "tertiary_skill_count" }, str(count)); }
            }
            let labels = ["primary_skill_ids", "secondary_skill_ids", "tertiary_skill_ids"];
            let ids = list_at(source, i, key); merc_row_ids(builds, labels[n], ids, t[3]);
        }
        ref_ids(builds, "tags", source, i, "Tags", t[4]); string_field(builds, "name", text_at(source, i, "Name"));
        if integer_at(source, i, "IsInfamous") != 0 { raw_field(builds, "is_infamous", "true"); }
        let weapon = list_at(source, i, "WieldableTypes");
        if weapon.count > 0 {
            var list = str("{");
            for j in weapon.count { if j > 0 { list.append(",\n"); } list.append(first_quote(text_at(t[6], reference(t[5], weapon.integer(j), "ItemClass"), "Id"), true)); }
            list.push('}'); raw_field(builds, "weapon_class_ids", list);
        }
        ref_ids(builds, "build_stat_ids", source, i, "ExtraStats", t[7]); end_row(builds);
    }
    for i in t[7].count {
        begin_row(extra); string_field(extra, "id", text_at(t[7], i, "Id")); ref_id(extra, "stat_id", t[7], i, "Stat", t[8]);
        for col, j in ["Level24", "Level68", "Level84"] { module_integer(extra, str("value", j + 1), t[7], i, col); }
        ref_id(extra, "category", t[7], i, "Category", t[9]); end_row(extra);
    }
    for i in t[3].count {
        begin_row(skills); ref_id(skills, "skill_id", t[3], i, "GrantedEffect", t[10]); ref_id(skills, "support_count", t[3], i, "SupportCount", t[11]);
        ref_ids(skills, "support_ids", t[3], i, "PossibleSupports", t[12]); string_field(skills, "name", text_at(t[3], i, "Name"));
        string_field(skills, "description", text_at(t[3], i, "Description")); ref_id(skills, "family", t[3], i, "SkillFamily", t[13], true);
        merc_icon(root, imgs, images, skills, text_at(t[3], i, "HouseIcon"), "skill"); raw_field(skills, "id", str(i)); end_row(skills);
    }
    for i in t[12].count {
        let src = t[12]; let id = text_at(src, i, "Id"); begin_row(supports);
        string_field(supports, "id", id); string_field(supports, "name", text_at(src, i, "Name")); ref_id(supports, "family", src, i, "SupportFamily", t[14], true);
        merc_icon(root, imgs, images, supports, text_at(src, i, "GemIcon"), "support"); module_integer(supports, "tier", src, i, "Tier");
        let refs = list_at(src, i, "Stats"); let amounts = list_at(src, i, "StatValues");
        if refs.count > 0 {
            var pool: u8[>..] = []; var pairs: game::Stat[>..] = [];
            for j in refs.count {
                let key = retain(pool, text_at(t[8], refs.integer(j), "Id")); let n = lua_stat_amount(amounts, j); pairs.push(game::Stat { key, n, n });
                begin_row(values); string_field(values, "support_id", id); string_field(values, "stat_id", key); raw_field(values, "value", str(n)); end_row(values);
            }
            string_field(supports, "stat_text", lua_stat_text(ctx, file, pairs[..], english));
        }
        end_row(supports);
    }
    finish_rows(classes, out, "Mercenaries", "classes", "mercenaries_"); finish_rows(builds, out, "Mercenaries", "builds", "mercenaries_");
    finish_rows(extra, out, "Mercenaries", "build_stats", "mercenaries_"); finish_rows(skills, out, "Mercenaries", "skills", "mercenaries_");
    finish_rows(supports, out, "Mercenaries", "supports", "mercenaries_"); finish_rows(values, out, "Mercenaries", "support_stats", "mercenaries_");
}
