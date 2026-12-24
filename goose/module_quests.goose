import std;

// Resolve a single level's scalar amounts before feeding the same native CSD
// translator as the modifier and passive exporters. Keep source stat order.
fn lua_stat_amount(values: game::Cells&, j: i64) -> i64 {
    if j >= values.count { fail("Missing Lua stat amount."); }
    if values.kind != game::Kind.Float { return values.integer(j); }
    let value, ok = values.number(j); if !ok { fail("Invalid float stat amount."); } return value as i64;
}
fn lua_stat_text(ctx: StatContext&, file: i64, pairs: game::Stat[:], english: bool) -> u8[>..] {
    var hits: i64[>..] = []; ctx.book.match_groups(file, pairs, false, hits);
    var result = str("");
    for hit in hits {
        let line = stat_line(ctx, hit, pairs, false, true); if line.len == 0 { continue; }
        if result.len > 0 { result.append("<br>"); }
        for c in line { if c == '\n' { result.append("<br>"); } else if c != '\r' { result.push(c); } }
    }
    if english { return ctx.links.english(result); }
    return result;
}
fn ref_id(rows: Rows&, label: u8[:], source: const game::Table&, i: i64, key: u8[:], target: const game::Table&, optional: bool = false, column: u8[:] = "Id") {
    let foreign = reference(source, i, key);
    if foreign < 0 && optional { return; }
    string_field(rows, label, text_at(target, foreign, column));
}
fn ref_ids(rows: Rows&, label: u8[:], source: const game::Table&, i: i64, key: u8[:], target: const game::Table&) {
    let refs = list_at(source, i, key);
    if refs.count > 0 { raw_field(rows, label, league_ids(target, refs)); }
}
fn heist_modules(t: const game::Table[:], ctx: StatContext&, file: i64, english: bool, out: Drafts&) {
    var areas = rows(true); var jobs = rows(true); var npcs = rows(true); var skills = rows(true); var stats = rows(true);
    for i in t[0].count {
        begin_row(areas); string_field(areas, "id", text_at(t[0], i, "Id"));
        ref_ids(areas, "area_ids", t[0], i, "WorldAreasKeys", t[1]); ref_ids(areas, "job_ids", t[0], i, "HeistJobsKeys", t[2]);
        ref_id(areas, "contract_id", t[0], i, "Contract_BaseItemTypesKey", t[3]);
        ref_id(areas, "blueprint_id", t[0], i, "Blueprint_BaseItemTypesKey", t[3]);
        ref_id(areas, "reward_text", t[0], i, "Reward", ctx.strings, false, "Text"); end_row(areas);
    }
    for i in t[2].count { begin_row(jobs); string_field(jobs, "id", text_at(t[2], i, "Id")); string_field(jobs, "name", text_at(t[2], i, "Name")); end_row(jobs); }
    let npc = t[4];
    for i in npc.count {
        let id = text_at(t[5], reference(npc, i, "MonsterVarietiesKey"), "Id");
        begin_row(npcs); string_field(npcs, "id", id); string_field(npcs, "name", text_at(npc, i, "Name"));
        ref_id(npcs, "job_id", npc, i, "HeistJobsKey", t[2], true);
        if reference(npc, i, "Inventory") >= 0 { raw_field(npcs, "can_equip", "true"); }
        let job_refs = list_at(npc, i, "SkillLevel_HeistJobsKeys"); let levels = list_at(npc, i, "SkillLevel_Values");
        if levels.count < job_refs.count { fail(str("Missing Heist skill level for ", id)); }
        for j in job_refs.count { begin_row(skills); string_field(skills, "npc_id", id); string_field(skills, "job_id", text_at(t[2], job_refs.integer(j), "Id")); raw_field(skills, "level", str(levels.integer(j))); end_row(skills); }
        let refs = list_at(npc, i, "HeistNPCStatsKeys"); let values = list_at(npc, i, "StatValues");
        if refs.count > 0 {
            var pool: u8[>..] = []; var pairs: game::Stat[>..] = [];
            for j in refs.count {
                let key = retain(pool, text_at(t[7], reference(t[6], refs.integer(j), "StatsKey"), "Id"));
                let n = lua_stat_amount(values, j); pairs.push(game::Stat { key, n, n });
                let amount, ok = values.number(j); if !ok { fail("Heist stat amounts must be floats."); }
                begin_row(stats); string_field(stats, "npc_id", id); string_field(stats, "stat_id", key); decimal_field(stats, "value", amount); end_row(stats);
            }
            string_field(npcs, "stat_text", lua_stat_text(ctx, file, pairs[..], english));
        }
        end_row(npcs);
    }
    finish_rows(areas, out, "Heist", "heist_areas"); finish_rows(jobs, out, "Heist", "heist_jobs");
    finish_rows(npcs, out, "Heist", "heist_npcs"); finish_rows(skills, out, "Heist", "heist_npc_skills"); finish_rows(stats, out, "Heist", "heist_npc_stats");
}
fn pantheon_modules(t: const game::Table[:], ctx: StatContext&, file: i64, english: bool, out: Drafts&) {
    var gods = rows(true); var souls = rows(true); var stats = rows(true);
    var targets = game::Reader {}; targets.load(t[1]);
    let key = targets.physical("PanelLayout"); if key < 0 { fail("Missing PantheonSouls.PanelLayout."); } targets.build_index(key, true);
    let source = t[0];
    for i in source.count {
        if integer_at(source, i, "IsDisabled") != 0 { continue; }
        let god = text_at(source, i, "Id");
        begin_row(gods); string_field(gods, "id", god);
        raw_field(gods, "is_major_god", if integer_at(source, i, "IsMajorGod") != 0 { "true" } else { "false" }); end_row(gods);
        let matches = targets.lookup(i);
        for slot in 4 {
            let effect = str("Effect", slot + 1);
            let refs = list_at(source, i, str(effect, "_StatsKeys")); if refs.count == 0 { continue; }
            let values = list_at(source, i, str(effect, "_Values")); if values.count != refs.count { fail(str("Mismatched Pantheon values for ", god)); }
            begin_row(souls);
            if slot > 0 {
                if slot > matches.count { fail(str("Missing Pantheon soul for ", god, " slot ", slot + 1)); }
                let s = matches.at(slot - 1).index; ref_id(souls, "target_area_id", t[1], s, "WorldArea", t[2]);
                let captured = list_at(t[1], s, "CapturedMonster"); if captured.count == 0 { fail(str("Missing Pantheon monster for ", god)); }
                string_field(souls, "target_monster_id", text_at(t[3], captured.integer(0), "Id"));
                ref_id(souls, "item_id", t[1], s, "CapturedVessel", t[4]);
            }
            string_field(souls, "id", god); raw_field(souls, "ordinal", str(slot + 1)); string_field(souls, "name", text_at(source, i, str("GodName", slot + 1)));
            var pool: u8[>..] = []; var pairs: game::Stat[>..] = [];
            for j in refs.count {
                let id = retain(pool, text_at(t[5], refs.integer(j), "Id")); let n = lua_stat_amount(values, j); pairs.push(game::Stat { id, n, n });
                begin_row(stats); string_field(stats, "pantheon_id", god); raw_field(stats, "pantheon_ordinal", str(slot + 1));
                raw_field(stats, "ordinal", str(j + 1)); string_field(stats, "stat", id); raw_field(stats, "value", str(n)); end_row(stats);
            }
            string_field(souls, "stat_text", lua_stat_text(ctx, file, pairs[..], english)); end_row(souls);
        }
    }
    finish_rows(gods, out, "Pantheon", "pantheon"); finish_rows(souls, out, "Pantheon", "pantheon_souls"); finish_rows(stats, out, "Pantheon", "pantheon_stats");
}

fn translated_modules(root: u8[:], build: u8[:], lang: u8[:], topic: u8[:], names: const u8[:][:], out: Drafts&, art: Drafts&, images: bool) {
    let csd = csd_path(true, if topic == "mercenaries" { "mercenary_support_stat_descriptions.csd" } else { "stat_descriptions.csd" });
    var paths: const u8[:][>..] = []; var keys: u8[>..] = []; paths.push(csd);
    for name in names { paths.push(retain(keys, item_path(1, lang, name))); }
    var index = storage::Index {}; var lookups = Quantifiers { root, build, lang, 1, index };
    lookups.register(paths);
    let preferred = paths.len;
    if lang != "English" { for name in names { paths.push(retain(keys, item_path(1, "English", name))); } }
    if !storage::index_data(root, paths[..], index, preferred) { fail("Cannot read Lua module translation index."); }
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var tables: game::Table[>..] = [];
    wiki_tables_from_index(root, build, lang, 1, names, names.len, index, data, fields, tables);
    var book = game::Descriptions {}; let file = load_csd(book, root, csd, lang, index); custom_descriptions(book, true, lang);
    var links = game::Links {}; if lang == "English" { links.init_links(true); }
    var clients = game::RowIndex {}; var issue: u8[>..] = []; let strings = lookups.table("ClientStrings", issue); if issue.len > 0 { fail(issue); }
    let ctx = StatContext { true, book, links, strings, clients, lookups };
    if topic == "heist" { heist_modules(tables[..], ctx, file, lang == "English", out); }
    else if topic == "pantheon" { pantheon_modules(tables[..], ctx, file, lang == "English", out); }
    else { mercenary_modules(root, tables[..], ctx, file, lang == "English", out, art, images); }
}
