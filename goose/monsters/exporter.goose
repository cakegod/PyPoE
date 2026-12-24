import std;

// The client uses integers. Dividing by 100 or 1,000 produces a Python float,
// including a trailing .0 for whole numbers in both template and Lua output.
fn monster_number(body: u8[>..]&, lua: bool, key: u8[:], v: i64, scale: i64, omit_zero: bool) {
    if v == 0 && omit_zero { return; }
    if scale == 1 { area_emit(body, lua, key, str(v)); return; }
    var buf: u8[64] = [0; 64];
    let len = decimal(v as f64 / scale, buf);
    if len == 0 { fail("Invalid monster multiplier."); }
    if contains(buf[..len], '.') || contains(buf[..len], 'e') { area_emit(body, lua, key, buf[..len]); }
    else { area_emit(body, lua, key, str(buf[..len], ".0")); }
}

fn monster_page(t: game::Table[:], row: i64, first: bool, lua: bool, drafts: Drafts&, job: BatchPages?, stream: bool = false) {
    let source = t[0];
    let id, has_id = area_text_opt(source, row, "Id");
    if !has_id { fail(str("Missing MonsterVarieties.Id at row ", row)); }
    var body = if lua { str("return {\n") } else { str("{{Monster\n") };
    if !first || id.len > 0 { area_emit(body, lua, "metadata_id", id); }
    fn col(key: u8[:]) -> game::Column {
        let c = source.column(key);
        if first && c.size == 0 { fail(str("Missing MonsterVarieties.", key)); }
        return c;
    }
    fn ref(from: u8[:], to: u8[:], table: i64, field: u8[:], optional: bool) {
        let c = col(from);
        if c.size == 0 { return; }
        let raw = source.cells(row, c);
        if optional && raw.count > 0 && raw.missing(0) { return; }
        let idx = if raw.count > 0 { raw.integer(0) } else { -1 };
        let value, present = area_text_opt(t[table], idx, field);
        if !present { fail(str("Invalid MonsterVarieties.", from, " at row ", row)); }
        if !first || value.len > 0 { area_emit(body, lua, to, value); }
    }
    fn ids(from: u8[:], to: u8[:], table: i64) {
        let c = col(from);
        if c.size == 0 { return; }
        let refs, ok = source.list(row, c);
        if !ok { fail(str("Invalid MonsterVarieties.", from, " list at row ", row)); }
        if refs.count == 0 { return; }
        var values = str("");
        for i in refs.count {
            let value, present = area_text_opt(t[table], refs.integer(i), "Id");
            if !present || refs.missing(i) { fail(str("Invalid MonsterVarieties.", from, " relation at row ", row)); }
            if i > 0 { values.append(", "); }
            values.append(value);
        }
        if !first || values.len > 0 { area_emit(body, lua, to, values); }
    }
    fn number(from: u8[:], to: u8[:], scale: i64, positive: bool = false) {
        let c = col(from);
        if c.size == 0 { return; }
        let value, present = area_int(source, row, from);
        if !present {
            // Unformatted nulls disappear from both renderers. PoE 1's speed
            // conversion also passes null through; the other converters reject it.
            if (scale == 1 && !positive) || (first && from == "AttackSpeed") { return; }
            fail(str("Missing MonsterVarieties.", from, " at row ", row));
        }
        if !positive || value > 0 { monster_number(body, lua, to, value, scale, first); }
    }
    fn name() {
        let c = col("Name");
        if c.size <= 0 { return; }
        let value, present = area_text_opt(source, row, c.name);
        if present && value.len > 0 { area_emit(body, lua, "name", value); }
    }
    ref(if first { "MonsterTypesKey" } else { "MonsterType" }, "monster_type_id", 1, "Id", false);
    if first {
        ids("ModsKeys", "mod_ids", 4); ids("Part1_ModsKeys", "part1_mod_ids", 4);
        ids("Part2_ModsKeys", "part2_mod_ids", 4); ids("Endgame_ModsKeys", "endgame_mod_ids", 4);
    } else { name(); }
    ids(if first { "TagsKeys" } else { "Tags" }, "tags", 2);
    ids(if first { "GrantedEffectsKeys" } else { "GrantedEffects" }, "skill_ids", 3);
    if first { name(); } else { ref("MonsterCategory", "category", 4, "Name", true); }
    number("ObjectSize", "size", 1, !first);
    number("MinimumAttackDistance", "minimum_attack_distance", 1);
    number("MaximumAttackDistance", "maximum_attack_distance", 1);
    number("ModelSizeMultiplier", "model_size_multiplier", 100);
    number("ExperienceMultiplier", "experience_multiplier", 100);
    number("DamageMultiplier", "damage_multiplier", 100);
    number("LifeMultiplier", "health_multiplier", 100);
    number("AttackSpeed", "attack_speed", 1000, !first);
    area_finish(body, lua);
    if job { add_batch_page(job, "Monster:", id, body, "", false); }
    else if stream { draft_record(row, id, body, ""); }
    else { page(drafts, str("monster_", filename(id), if lua { ".lua" } else { ".txt" }), body); }
}

fn monster_export(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, job: BatchPages? = null, stream: bool = false, explicit_rows: const i64[:] = []) {
    let first = r.game_id == 1;
    let names = ["MonsterVarieties", "MonsterTypes", "Tags", "GrantedEffects", if first { "Mods" } else { "MonsterCategories" }];
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var t: game::Table[>..] = [];
    wiki_tables(root, build, lang, r.game_id, names[..], 1, data, fields, t);
    if explicit_rows.len > 0 {
        for row in explicit_rows { if row < 0 || row >= t[0].count { fail(str("Monster row out of range: ", row)); } }
        for row in explicit_rows { monster_page(t[..], row, first, lua, out, job, stream); }
    } else if r.every {
        for row in t[0].count { monster_page(t[..], row, first, lua, out, job); }
    } else {
        for row in select_rows(t[0], r, rows, build) { monster_page(t[..], row, first, lua, out, job); }
    }
}

fn monster_batch(root: u8[:], build: u8[:], lang: u8[:], game_id: i64, job: BatchPages&) {
    var none: const u8[:][>..] = [];
    var r = WikiRequest { "monster", game_id, none[..], none[..], none[..], none[..], "", true };
    var out = Drafts { [], [] }; var rows = RowOptions {};
    monster_export(root, build, lang, r, rows, false, out, job);
}
