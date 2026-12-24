import std;
import dictionary;
import regex;

let AREA2_SCENES = "NULL TN_WorldMap CharacterSelect G_login GallowsLoginFilming BlackTest Design Design_Lite Programming Programming_Lite CurrentTown G1_WorldMap G2_WorldMap G3_WorldMap G4_WorldMap G5_WorldMap G6_WorldMap";
let AREA2_UNRELEASED = "G1_10 G2_3s G2_8a G2_11 G3_15 G4_6 G4_9_ G4_12 G4_14";
let AREA1_SKIP = "NULL AncestralTrialTest AnyAfflictionEndgameArea AnyCorruptedSideArea AnyUberTabTrial BetrayalTest BlackTest CharacterSelect Delve_Empty Design DGRMulti GuildHideout__ HideoutTencentApocalypse HideoutYaochi InvasionBoss Kitavafilming PersonalHideout PetFlats Programming Programming_Lite TGRMulti VFXTest";

struct AreaSkip { label: const u8[:], reason: const u8[:] }
root struct AreaLog {
    text:    u8[>..]       = [],
    skipped: AreaSkip[>..] = [],
    skips:   i64           = 0,
}
root struct AreaFlavour {
    bytes:    u8[>..]                      = [],
    first:    dictionary<i64, const u8[:]> = dictionary<i64, const u8[:]> {},
    conflict: dictionary<i64, bool>        = dictionary<i64, bool> {},
}

fn area_log_text(log: AreaLog&, value: u8[:]) -> const u8[:] {
    let at = log.text.len;
    log.text.append(value);
    return log.text[at..];
}
fn area_flavour_text(f: AreaFlavour&, value: u8[:]) -> const u8[:] {
    let at = f.bytes.len;
    f.bytes.append(value);
    return f.bytes[at..];
}
fn area_words_has(list: u8[:], value: u8[:]) -> bool {
    var rest: const u8[:] = list;
    while rest.len > 0 {
        let word, after, more = split_once(rest, ' ');
        if word == value { return true; }
        if !more { break; }
        rest = after;
    }
    return false;
}
fn area_visible(name: u8[:]) -> bool {
    return name.len > 0 && !starts_with(name, "[DNT") && !starts_with(name, "[UNUSED");
}
fn area_add_issue(hold: u8[>..]&, reason: u8[:]) {
    if hold.len > 0 { hold.append(". "); }
    hold.append(reason);
}
fn area_repeat(out: u8[>..]&, c: u8, n: i64) {
    for i in max(0, n) { out.push(c); }
}

// Byte-wise page filename normalization matching page_filename().
fn area_filename(value: u8[:]) -> u8[>..] {
    var raw: u8[>..] = [];
    for c in value {
        if c < 32 || contains("<>:\"/\\|?*", c) { raw.push('_'); }
        else { raw.push(c); }
    }
    var start = 0;
    while start < raw.len && (raw[start] == ' ' || raw[start] == '.') { start++; }
    var end = raw.len;
    while end > start && (raw[end - 1] == ' ' || raw[end - 1] == '.') { end--; }
    var out: u8[>..] = [];
    if start < end { out.append(raw[start..end]); } else { out.append("draft"); }
    return out;
}

fn area_lua_quote(out: u8[>..]&, value: u8[:]) {
    out.push('"');
    for c in value {
        if c == '"' || c == '\\' || c < 32 || c == 127 {
            out.push('\\');
            if c < 10 { out.push('0'); }
            if c < 100 { out.push('0'); }
            format(out, c as i64);
        } else { out.push(c); }
    }
    out.push('"');
}
fn area_lua_field(out: u8[>..]&, key: u8[:], value: u8[:]) {
    out.append("    [");
    area_lua_quote(out, key);
    out.append("] = ");
    area_lua_quote(out, value);
    out.append(",\n");
}
fn area_emit(body: u8[>..]&, lua: bool, key: u8[:], value: u8[:]) {
    if lua { area_lua_field(body, key, value); return; }
    body.push('|');
    body.append(key);
    area_repeat(body, ' ', 33 - key.len);
    body.push('=');
    if !starts_with(value, "\n") { body.push(' '); }
    if find(value, "{{") < 0 && find(value, "[[") < 0 {
        for c in value {
            if c == '|' { body.append("{{!}}"); } else { body.push(c); }
        }
    } else { body.append(value); }
    body.push('\n');
}
fn area_body(lua: bool) -> u8[>..] { return if lua { str("return {\n") } else { str("{{Area\n") }; }
fn area_finish(body: u8[>..]&, lua: bool) { body.append(if lua { "}" } else { "}}" }); }

fn area_add_page(out: Drafts&, id: u8[:], body: u8[>..]&, hold: u8[:], lua: bool, job: BatchPages? = null) {
    if job { add_batch_page(job, "Area:", id, body, hold, false); return; }
    let name = area_filename(id);
    var label: u8[>..] = [];
    format(label, "area_", name, if lua { ".lua" } else { ".txt" });
    if hold.len > 0 {
        var file: u8[>..] = [];
        format(file, "area_", name, ".txt");
        page_review(out, label, body, hold, file);
    } else { page(out, label, body); }
}

fn area_single_line(out: u8[>..]&, value: u8[:]) {
    for c in value {
        if c == '\n' { out.append("\\n"); }
        else if c == '\r' { out.append("\\r"); }
        else if c == '\t' { out.append("\\t"); }
        else if c < 32 || c == 127 {
            let hex = "0123456789abcdef";
            out.append("\\x"); out.push(hex[c / 16]); out.push(hex[c % 16]);
        } else { out.push(c); }
    }
}
fn area_count_text(out: u8[>..]&, n: i64) {
    let digits = str(n);
    for c, i in digits {
        if i > 0 && (digits.len - i) % 3 == 0 { out.push(','); }
        out.push(c);
    }
}
fn area_py_repr(out: u8[>..]&, value: u8[:]) {
    let single = find(value, "'") >= 0;
    let double = find(value, "\"") >= 0;
    let quote: u8 = if single && !double { '"' } else { '\'' };
    out.push(quote);
    for c in value {
        if c == quote || c == '\\' { out.push('\\'); out.push(c); }
        else if c == '\n' { out.append("\\n"); }
        else if c == '\r' { out.append("\\r"); }
        else if c == '\t' { out.append("\\t"); }
        else { out.push(c); }
    }
    out.push(quote);
}

fn area_report_skips(log: AreaLog&, quiet: bool, debug: bool) {
    if quiet || log.skips == 0 { return; }
    var line: u8[>..] = [];
    line.append("Skipped ");
    area_count_text(line, log.skips);
    line.append(" unsupported records.\n");
    write_stderr(line);
    for note, i in log.skipped {
        if !debug && i >= 5 { break; }
        var clean: u8[>..] = [];
        area_single_line(clean, str("  ", note.label, " · ", note.reason));
        write_stderr(str(clean, "\n"));
    }
    if !debug && log.skipped.len > 5 { write_stderr("Use --debug for the complete list.\n"); }
}
fn area_text_opt(t: game::Table&, row: i64, name: u8[:]) -> u8[>..], bool {
    let col = t.column(name);
    if col.size <= 0 { return str(""), false; }
    let c = t.cells(row, col);
    if c.count == 0 || c.missing(0) { return str(""), false; }
    let text, ok = t.text(row, col);
    if !ok { fail(str("Invalid ", name, " text in row ", row, ".")); }
    return text, true;
}
fn area_int(t: game::Table&, row: i64, name: u8[:]) -> i64, bool {
    let col = t.column(name);
    if col.size <= 0 { return 0, false; }
    let c = t.cells(row, col);
    if c.count == 0 || c.missing(0) { return 0, false; }
    return c.integer(0), true;
}
fn area_flag(t: game::Table&, row: i64, name: u8[:]) -> bool {
    let value, present = area_int(t, row, name);
    return present && value != 0;
}
fn area_ref(t: game::Table&, row: i64, name: u8[:]) -> i64 {
    let col = t.column(name);
    if col.size <= 0 { return -1; }
    let c = t.cells(row, col);
    if c.count == 0 || c.missing(0) { return -1; }
    return c.integer(0);
}
fn area_list_ids(t: game::Table&, row: i64, name: u8[:], target: game::Table&, distinct: bool, out: u8[>..]&) -> bool {
    let col = t.column(name);
    if col.size <= 0 { return false; }
    let refs, ok = t.list(row, col);
    if !ok || refs.count == 0 { return false; }
    var seen_bytes: u8[>..]          = [];
    var seen:       const u8[:][>..] = [];
    let id_col = target.column("Id");
    for j in refs.count {
        if refs.missing(j) { continue; }
        let idx = refs.integer(j);
        if idx < 0 || idx >= target.count { continue; }
        let id, present = area_text_opt(target, idx, id_col.name);
        if !present { continue; }
        if distinct {
            var already = false;
            for old in seen { if old == id { already = true; break; } }
            if already { continue; }
            let at = seen_bytes.len;
            seen_bytes.append(id);
            seen.push(seen_bytes[at..]);
        }
        if out.len > 0 { out.append(", "); }
        out.append(id);
    }
    return true;
}
fn area_ref_id(t: game::Table&, row: i64, name: u8[:], target: game::Table&) -> u8[>..], bool {
    let idx = area_ref(t, row, name);
    if idx < 0 || idx >= target.count { return str(""), false; }
    let id, present = area_text_opt(target, idx, "Id");
    if !present { return str(""), false; }
    return id, true;
}
fn area_strip_loading(value: u8[:]) -> u8[>..] {
    var first: u8[>..]     = [];
    var rest:  const u8[:] = value;
    let prefix = "Art/Textures/Interface/LoadingImages/";
    loop {
        let at = find(rest, prefix);
        if at < 0 { first.append(rest); break; }
        first.append(rest[..at]);
        rest = rest[at + prefix.len..];
    }
    var out: u8[>..] = [];
    let copy = first[..];
    var tail: const u8[:] = copy;
    loop {
        let at = find(tail, ".dds");
        if at < 0 { out.append(tail); break; }
        out.append(tail[..at]);
        tail = tail[at + 4..];
    }
    return out;
}
fn area_loading(t: game::Table&, row: i64) -> u8[>..], bool {
    let col = t.column("LoadingScreens");
    if col.size <= 0 { return str(""), false; }
    let values, ok = t.list(row, col);
    if !ok || values.count == 0 { return str(""), false; }
    if values.kind != game::Kind.Text { return str(""), true; }
    let text, valid = game::string_at(t, values.integer(0));
    if !valid { fail(str("Invalid loading screen text in area row ", row, ".")); }
    return area_strip_loading(text), true;
}
fn area_format_lines(text: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    for c in text {
        if c == '\r' { continue; }
        if c == '\n' { out.append("<br>"); continue; }
        out.push(c);
    }
    return out;
}
fn area2_status(areas: game::Table&, playable: bool[:], row: i64, label: u8[>..]&, reason: u8[>..]&) -> i64 {
    let key, has_key = area_text_opt(areas, row, "Id");
    let name, has_name = area_text_opt(areas, row, "Name");
    if area_words_has(AREA2_SCENES, key) { return 2; }
    if key.len == 0 || name.len == 0 {
        if key.len > 0 { label.append(key); }
        else if name.len > 0 { label.append(name); }
        else { label.append("?"); }
        reason.append("Missing area ID or name");
        return 1;
    }
    if playable[row] { return 0; }
    if area_visible(name) {
        label.append(key);
        reason.append("Unverified or disabled area");
        return 1;
    }
    return 2;
}
fn area2_never_flag(areas: game::Table&, flags: game::Table&, row: i64) -> bool {
    let col = areas.column("RequiredFlags");
    if col.size <= 0 { return false; }
    let refs, ok = areas.list(row, col);
    if !ok { return false; }
    let id_col = flags.column("Id");
    for j in refs.count {
        if refs.missing(j) { continue; }
        let idx = refs.integer(j);
        if idx < 0 || idx >= flags.count { continue; }
        let id, present = area_text_opt(flags, idx, id_col.name);
        if present && id == "NEVER_SET" { return true; }
    }
    return false;
}
fn area2_playable(areas: game::Table&, flags: game::Table&, row: i64) -> bool {
    let key, _ = area_text_opt(areas, row, "Id");
    let name, _ = area_text_opt(areas, row, "Name");
    if area_words_has(AREA2_SCENES, key) || area_words_has(AREA2_UNRELEASED, key) { return false; }
    if !area_visible(name) { return false; }
    return !area2_never_flag(areas, flags, row);
}
fn area2_add_flavour(f: AreaFlavour&, area_row: i64, text: u8[:]) {
    if text.len == 0 { return; }
    let first = f.first.get(area_row);
    if !first {
        f.first.insert(area_row, area_flavour_text(f, text));
    } else if first != text {
        f.conflict.insert(area_row, true);
    }
}
fn area2_flavour(areas: game::Table&, pins: game::Table&, endgame: game::Table&, f: AreaFlavour&) {
    let pin_col = pins.column("WorldAreasKeys");
    for row in pins.count {
        let flavour, has = area_text_opt(pins, row, "FlavourText");
        if !has || flavour.len == 0 || pin_col.size <= 0 { continue; }
        let refs, ok = pins.list(row, pin_col);
        if !ok { continue; }
        for j in refs.count {
            if refs.missing(j) { continue; }
            let idx = refs.integer(j);
            if idx < 0 || idx >= areas.count { continue; }
            area2_add_flavour(f, idx, flavour);
        }
    }
    for row in endgame.count {
        let idx = area_ref(endgame, row, "WorldArea");
        if idx < 0 || idx >= areas.count { continue; }
        let flavour, has = area_text_opt(endgame, row, "FlavourText");
        if has { area2_add_flavour(f, idx, flavour); }
    }
}

fn area2_page(areas: game::Table&, tags: game::Table&, mods: game::Table&, monsters: game::Table&,
               playable: bool[:], flavour: AreaFlavour&, row: i64, lua: bool, out: Drafts&, job: BatchPages?) {
    var body = area_body(lua);
    var hold: u8[>..] = [];
    var id:   u8[>..] = [];
    let key, _ = area_text_opt(areas, row, "Id");
    id.append(key);
    area_emit(body, lua, "id", key);
    let name, has_name = area_text_opt(areas, row, "Name");
    if has_name && name.len > 0 { area_emit(body, lua, "name", name); }
    let act, has_act = area_int(areas, row, "Act");
    if has_act { area_emit(body, lua, "act", str(act)); }
    let level, has_level = area_int(areas, row, "AreaLevel");
    if has_level && level > 0 { area_emit(body, lua, "area_level", str(level)); }
    let max_level, has_max = area_int(areas, row, "MaxLevel");
    if has_max && max_level < 100 { area_emit(body, lua, "level_restriction_max", str(max_level)); }
    var value: u8[>..] = [];
    if area_list_ids(areas, row, "Tags", tags, false, value) { area_emit(body, lua, "tags", value); }
    value.clear();
    let loading, has_loading = area_loading(areas, row);
    if has_loading { area_emit(body, lua, "loading_screen", loading); }
    let parent, has_parent = area_ref_id(areas, row, "ParentTown", areas);
    if has_parent { area_emit(body, lua, "parent_area_id", parent); }
    value.clear();
    if area_list_ids(areas, row, "AreaMods", mods, false, value) { area_emit(body, lua, "modifier_ids", value); }
    value.clear();
    if area_list_ids(areas, row, "Bosses_MonsterVarietiesKeys", monsters, true, value) { area_emit(body, lua, "boss_monster_ids", value); }
    if area_flag(areas, row, "IsMapArea") { area_emit(body, lua, "is_map_area", "True"); }
    if area_flag(areas, row, "IsUniqueMapArea") { area_emit(body, lua, "is_unique_map_area", "True"); }
    if area_flag(areas, row, "IsTown") { area_emit(body, lua, "is_town_area", "True"); }
    if area_flag(areas, row, "IsHideout") { area_emit(body, lua, "is_hideout_area", "True"); }
    if area_flag(areas, row, "HasWaypoint") { area_emit(body, lua, "has_waypoint", "True"); }

    // Annotations: connections, then flavour text.
    var links:    u8[>..] = [];
    var excluded: u8[>..] = [];
    let refs, has_refs = areas.list(row, areas.column("Connections"));
    if has_refs {
        for j in refs.count {
            if refs.missing(j) { continue; }
            let idx = refs.integer(j);
            if idx < 0 || idx >= areas.count { continue; }
            let target, present = area_text_opt(areas, idx, "Id");
            if !present { continue; }
            var seen = false;
            if playable[idx] {
                for old in split(links, ", ") { if old == target && target.len > 0 { seen = true; break; } }
                if seen { continue; }
                if links.len > 0 { links.append(", "); }
                links.append(target);
            } else {
                for old in split(excluded, ", ") { if old == target && target.len > 0 { seen = true; break; } }
                if seen { continue; }
                if excluded.len > 0 { excluded.append(", "); }
                excluded.append(target);
            }
        }
    }
    if links.len > 0 { area_emit(body, lua, "connection_ids", links); }
    if excluded.len > 0 {
        area_add_issue(hold, str("Omitted connections to excluded areas: ", excluded));
    }
    if flavour.conflict.contains(row) {
        area_add_issue(hold, "Conflicting area flavour text in map pins or endgame maps");
    } else {
        let text = flavour.first.get(row);
        if text {
            if !area_visible(text) {
                area_add_issue(hold, "The client marks the area flavour text as unfinished");
            } else {
                let formatted = area_format_lines(text);
                area_emit(body, lua, "flavour_text", formatted);
            }
        }
    }
    area_finish(body, lua);
    area_add_page(out, id, body, hold, lua, job);
}

fn area_export_poe2(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, log: AreaLog&, quiet: bool, debug: bool, job: BatchPages?) {
    let names = ["WorldAreas", "MapPins", "EndgameMaps", "Tags", "Mods", "MonsterVarieties", "QuestFlags"];
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var loaded: game::Table[>..] = [];
    wiki_tables(root, build, lang, 2, names[..], 3, data, fields, loaded);
    let areas = loaded[0]; let pins = loaded[1]; let endgame = loaded[2];
    let tags = loaded[3]; let mods = loaded[4]; let monsters = loaded[5]; let flags = loaded[6];
    var playable: bool[>..] = [];
    for row in areas.count { playable.push(area2_playable(areas, flags, row)); }
    var flavour = AreaFlavour {};
    area2_flavour(areas, pins, endgame, flavour);

    let terms = if r.ids.len > 0 { r.ids } else { r.names };
    if terms.len > 0 {
        var missing_text: u8[>..]          = [];
        var missing:      const u8[:][>..] = [];
        fn add_missing(term: u8[:], reason: u8[:]) {
            var raw: u8[>..] = [];
            area_py_repr(raw, term);
            raw.append(": ");
            raw.append(reason);
            var clean: u8[>..] = [];
            area_single_line(clean, raw);
            let at = missing_text.len;
            missing_text.append(clean);
            missing.push(missing_text[at..]);
        }
        for term in terms {
            var matched: i64[>..] = [];
            let by_id = r.ids.len > 0;
            for row in areas.count {
                let value, present = area_text_opt(areas, row, if by_id { "Id" } else { "Name" });
                if present && value == term {
                    matched.push(row);
                    if by_id { break; }
                }
            }
            if matched.len == 0 {
                if !quiet { write_stderr(str("Warning: No match for ", term, ".\n")); }
                add_missing(term, "No matching exportable record");
                continue;
            }
            var reason: u8[>..] = [];
            var produced = 0;
            for row in matched {
                var label: u8[>..] = [];
                var why:   u8[>..] = [];
                let status = area2_status(areas, playable[..], row, label, why);
                if status == 1 && reason.len == 0 { reason.append(why); }
                if status == 0 { produced++; }
            }
            if reason.len > 0 { add_missing(term, reason); continue; }
            if produced == 0 { add_missing(term, "No matching exportable record"); continue; }
            for row in matched {
                var label: u8[>..] = []; var why: u8[>..] = [];
                if area2_status(areas, playable[..], row, label, why) == 0 {
                    area2_page(areas, tags, mods, monsters, playable[..], flavour, row, lua, out, job);
                }
            }
        }
        if missing.len > 0 {
            var message = str("Cannot export ");
            for entry, i in missing { if i > 0 { message.append("; "); } message.append(entry); }
            fail(message);
        }
        return;
    }

    let filtered = r.filter.len > 0;
    let anchored = filtered && starts_with(r.filter, "^");
    let suffix = filtered && ends_with(r.filter, "$") && !ends_with(r.filter, "\\$");
    let start_at = if anchored { 1 } else { 0 };
    let end_at = if suffix { r.filter.len - 1 } else { r.filter.len };
    var error: u8[>..] = [];
    let pattern = regex::compile(if filtered { r.filter[start_at..end_at] } else { "" }, error);
    if filtered && error.len > 0 { usage("area export", str("argument --filter-id: invalid regular expression: ", error)); }
    let last = if rows.stop == 0 { areas.count } else { min(rows.stop, areas.count) };
    for row in rows.start..last {
        if filtered {
            let key, present = area_text_opt(areas, row, "Id");
            if !present { continue; }
            let a, b = regex::find(pattern, key);
            if a != 0 || (suffix && b != key.len) { continue; }
        }
        var label: u8[>..] = []; var why: u8[>..] = [];
        let status = area2_status(areas, playable[..], row, label, why);
        if status == 1 {
            if job { job.skipped++; continue; }
            log.skips++;
            let title = area_log_text(log, label);
            let reason = area_log_text(log, why);
            log.skipped.push(AreaSkip { title, reason });
        } else if status == 0 {
            area2_page(areas, tags, mods, monsters, playable[..], flavour, row, lua, out, job);
        }
    }
    area_report_skips(log, quiet, debug);
    if !job && out.pages.len == 0 { fail("No matching export. Check the in-game or snapshot spelling and your filters."); }
}

fn area1_status(areas: game::Table&, row: i64) -> i64 {
    let key, _ = area_text_opt(areas, row, "Id");
    let name, _ = area_text_opt(areas, row, "Name");
    if area_words_has(AREA1_SKIP, key) { return 2; }
    if name.len == 0 || !area_visible(name) { return 2; }
    return 0;
}
fn area1_connections(areas: game::Table&, row: i64, out: u8[>..]&) -> bool {
    let col = areas.column("Connections_WorldAreasKeys");
    if col.size <= 0 { return false; }
    let refs, ok = areas.list(row, col);
    if !ok || refs.count == 0 { return false; }
    var seen_bytes: u8[>..]          = [];
    var seen:       const u8[:][>..] = [];
    for j in refs.count {
        if refs.missing(j) { continue; }
        let idx = refs.integer(j);
        if idx < 0 || idx >= areas.count { continue; }
        let id, present = area_text_opt(areas, idx, "Id");
        if !present || area_words_has(AREA1_SKIP, id) { continue; }
        var already = false;
        for old in seen { if old == id { already = true; break; } }
        if already { continue; }
        let at = seen_bytes.len;
        seen_bytes.append(id);
        seen.push(seen_bytes[at..]);
        if out.len > 0 { out.append(", "); }
        out.append(id);
    }
    return true;
}
fn area1_page(areas: game::Table&, atlas: game::Table&, pins: game::Table&, flavours: game::Table&,
              tags: game::Table&, mods: game::Table&, monsters: game::Table&, npcs: game::Table&, audio: game::Table&,
              row: i64, lua: bool, out: Drafts&, job: BatchPages?) {
    var body = area_body(lua);
    let key, _ = area_text_opt(areas, row, "Id");
    area_emit(body, lua, "id", key);
    let name, has_name = area_text_opt(areas, row, "Name");
    if has_name && name.len > 0 { area_emit(body, lua, "name", name); }
    let act, has_act = area_int(areas, row, "Act");
    if has_act { area_emit(body, lua, "act", str(act)); }
    let level, has_level = area_int(areas, row, "AreaLevel");
    if has_level && level > 0 { area_emit(body, lua, "area_level", str(level)); }
    let max_level, has_max = area_int(areas, row, "MaxLevel");
    if has_max && max_level < 100 { area_emit(body, lua, "level_restriction_max", str(max_level)); }
    var value: u8[>..] = [];
    if area_list_ids(areas, row, "AreaTypeTags", tags, false, value) { area_emit(body, lua, "area_type_tags", value); }
    value.clear();
    if area_list_ids(areas, row, "Tags", tags, false, value) { area_emit(body, lua, "tags", value); }
    let loading, has_loading = area_loading(areas, row);
    if has_loading { area_emit(body, lua, "loading_screen", loading); }
    value.clear();
    if area1_connections(areas, row, value) { area_emit(body, lua, "connection_ids", value); }
    let parent, has_parent = area_ref_id(areas, row, "ParentTown_WorldAreasKey", areas);
    if has_parent { area_emit(body, lua, "parent_area_id", parent); }
    value.clear();
    if area_list_ids(areas, row, "ModsKeys", mods, false, value) { area_emit(body, lua, "modifier_ids", value); }
    value.clear();
    if area_list_ids(areas, row, "Bosses_MonsterVarietiesKeys", monsters, false, value) { area_emit(body, lua, "boss_monster_ids", value); }
    value.clear();
    if area_list_ids(areas, row, "Monsters_MonsterVarietiesKeys", monsters, false, value) { area_emit(body, lua, "monster_ids", value); }
    let audio_idx = area_ref(areas, row, "FirstEntry_NPCTextAudioKey");
    if audio_idx >= 0 && audio_idx < audio.count {
        let text, present = area_text_opt(audio, audio_idx, "Text");
        if present { area_emit(body, lua, "entry_text", text); }
    }
    let npc_key, has_npc_key = area_text_opt(areas, row, "FirstEntry_NPCsKey");
    if has_npc_key {
        let id_col = npcs.column("Id");
        for i in npcs.count {
            let npc_id, present = area_text_opt(npcs, i, id_col.name);
            if present && npc_id == npc_key {
                let npc_name, has_name = area_text_opt(npcs, i, "Name");
                if has_name { area_emit(body, lua, "entry_npc", npc_name); }
                break;
            }
        }
    }
    value.clear();
    if area_list_ids(areas, row, "VaalArea", areas, false, value) { area_emit(body, lua, "vaal_area_ids", value); }
    if area_flag(areas, row, "IsMapArea") { area_emit(body, lua, "is_map_area", "True"); }
    if area_flag(areas, row, "IsUniqueMapArea") { area_emit(body, lua, "is_unique_map_area", "True"); }
    if area_flag(areas, row, "IsTown") { area_emit(body, lua, "is_town_area", "True"); }
    if area_flag(areas, row, "IsHideout") { area_emit(body, lua, "is_hideout_area", "True"); }
    if area_flag(areas, row, "IsVaalArea") { area_emit(body, lua, "is_vaal_area", "True"); }
    if area_flag(areas, row, "IsLabyrinthArea") { area_emit(body, lua, "is_labyrinth_area", "True"); }
    if area_flag(areas, row, "IsLabyrinthAirlock") { area_emit(body, lua, "is_labyrinth_airlock_area", "True"); }
    if area_flag(areas, row, "IsLabyrinthBossArea") { area_emit(body, lua, "is_labyrinth_boss_area", "True"); }
    if area_flag(areas, row, "HasWaypoint") { area_emit(body, lua, "has_waypoint", "True"); }

    // Spawn weights, then map pin or Atlas flavour text.
    var tag_ids:   const u8[:][>..] = [];
    var tag_bytes: u8[>..]          = [];
    let tag_refs, has_tag_refs = areas.list(row, areas.column("SpawnWeight_TagsKeys"));
    if has_tag_refs {
        for j in tag_refs.count {
            if tag_refs.missing(j) { continue; }
            let idx = tag_refs.integer(j);
            if idx < 0 || idx >= tags.count { tag_ids.push(""); continue; }
            let id, present = area_text_opt(tags, idx, "Id");
            let at = tag_bytes.len;
            if present { tag_bytes.append(id); }
            tag_ids.push(tag_bytes[at..]);
        }
    }
    var weights: i64[>..] = [];
    let weight_cells, has_weights = areas.list(row, areas.column("SpawnWeight_Values"));
    if has_weights {
        for j in weight_cells.count {
            if weight_cells.missing(j) { continue; }
            weights.push(weight_cells.integer(j));
        }
    }
    let pairs = min(tag_ids.len, weights.len);
    for slot in pairs {
        let kind = str("spawn_weight", slot + 1);
        area_emit(body, lua, str(kind, "_tag"), tag_ids[slot]);
        area_emit(body, lua, str(kind, "_value"), str(weights[slot]));
    }
    var flavour: u8[>..] = [];
    var has_flavour = false;
    var found_atlas = false;
    let area2_col = atlas.column("Area2");
    var atlas_row = -1;
    if area2_col.size > 0 {
        for i in atlas.count {
            if area_ref(atlas, i, "Area2") == row { atlas_row = i; found_atlas = true; break; }
        }
    }
    if found_atlas {
        let flav_idx = area_ref(atlas, atlas_row, "FlavourText");
        if flav_idx >= 0 && flav_idx < flavours.count {
            let text, present = area_text_opt(flavours, flav_idx, "Text");
            if present && text.len > 0 { flavour.append(text); has_flavour = true; }
        }
    } else {
        let pin_col = pins.column("WorldAreasKeys");
        for i in pins.count {
            var contains_area = false;
            if pin_col.size > 0 {
                let refs, ok = pins.list(i, pin_col);
                if ok {
                    for j in refs.count {
                        if refs.missing(j) { continue; }
                        if refs.integer(j) == row { contains_area = true; break; }
                    }
                }
            }
            if contains_area {
                let text, present = area_text_opt(pins, i, "FlavourText");
                if present && text.len > 0 { flavour.append(text); has_flavour = true; }
                break;
            }
        }
    }
    if has_flavour { area_emit(body, lua, "flavour_text", area_format_lines(flavour)); }
    area_finish(body, lua);
    let hold: u8[>..] = [];
    area_add_page(out, key, body, hold, lua, job);
}

fn area_export_poe1(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, log: AreaLog&, quiet: bool, debug: bool, job: BatchPages?) {
    let names = ["WorldAreas", "AtlasNode", "MapPins", "FlavourText", "Tags", "Mods", "MonsterVarieties", "NPCs", "NPCTextAudio"];
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var loaded: game::Table[>..] = [];
    wiki_tables(root, build, lang, 1, names[..], 3, data, fields, loaded);
    let areas = loaded[0]; let atlas = loaded[1]; let pins = loaded[2]; let flavours = loaded[3];
    let tags = loaded[4]; let mods = loaded[5]; let monsters = loaded[6]; let npcs = loaded[7]; let audio = loaded[8];

    var selected: i64[>..] = [];
    let terms = if r.ids.len > 0 { r.ids } else { r.names };
    let by_id = r.ids.len > 0;
    if terms.len > 0 {
        var missing_text: u8[>..]          = [];
        var missing:      const u8[:][>..] = [];
        fn add_missing(term: u8[:]) {
            let at = missing_text.len;
            missing_text.append(term);
            missing.push(missing_text[at..]);
        }
        for term in terms {
            let before = selected.len;
            for row in areas.count {
                let value, present = area_text_opt(areas, row, if by_id { "Id" } else { "Name" });
                if present && value == term {
                    selected.push(row);
                    if by_id { break; }
                }
            }
            if selected.len == before { add_missing(term); }
        }
        if missing.len > 0 {
            if selected.len > 0 {
                var raw: u8[>..] = [];
                for term, i in missing { if i > 0 { raw.append(", "); } area_py_repr(raw, term); }
                fail(str("No match for ", raw, ". Refusing a partial export."));
            }
            if !quiet {
                var raw: u8[>..] = [];
                for term, i in missing { if i > 0 { raw.append(", "); } raw.append(term); }
                write_stderr(str("Warning: No match for ", raw, ".\n"));
            }
        }
    } else {
        let filtered = r.filter.len > 0;
        let anchored = filtered && starts_with(r.filter, "^");
        let suffix = filtered && ends_with(r.filter, "$") && !ends_with(r.filter, "\\$");
        let start_at = if anchored { 1 } else { 0 };
        let end_at = if suffix { r.filter.len - 1 } else { r.filter.len };
        var error: u8[>..] = [];
        let pattern = regex::compile(if filtered { r.filter[start_at..end_at] } else { "" }, error);
        if filtered && error.len > 0 { usage("area export", str("argument --filter-id: invalid regular expression: ", error)); }
        let last = if rows.stop == 0 { areas.count } else { min(rows.stop, areas.count) };
        for row in rows.start..last {
            if filtered {
                let key, present = area_text_opt(areas, row, "Id");
                if !present { continue; }
                let a, b = regex::find(pattern, key);
                if a != 0 || (suffix && b != key.len) { continue; }
            }
            selected.push(row);
        }
    }
    for row in selected {
        if area1_status(areas, row) == 0 {
            area1_page(areas, atlas, pins, flavours, tags, mods, monsters, npcs, audio, row, lua, out, job);
        }
    }
    area_report_skips(log, quiet, debug);
    if !job && out.pages.len == 0 { fail("No matching export. Check the in-game or snapshot spelling and your filters."); }
}

fn area_export(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, quiet: bool = false, debug: bool = false, job: BatchPages? = null) {
    validate_selection(r, rows, r.filter.len > 0, r.filter.len > 0);
    var log = AreaLog {};
    if r.game_id == 1 {
        area_export_poe1(root, build, lang, r, rows, lua, out, log, quiet, debug, job);
    } else {
        area_export_poe2(root, build, lang, r, rows, lua, out, log, quiet, debug, job);
    }
}


fn area_batch(root: u8[:], build: u8[:], lang: u8[:], game_id: i64, job: BatchPages&) {
    var none: const u8[:][>..] = [];
    var r = WikiRequest { "area", game_id, none[..], none[..], none[..], none[..], "", true };
    var out = Drafts { [], [] };
    var rows = RowOptions {};
    area_export(root, build, lang, r, rows, false, out, true, false, job);
}
