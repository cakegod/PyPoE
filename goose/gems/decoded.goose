// Read back the actual Item text before publishing. Report cells by semantic
// address so padding and stat-slot changes do not become changes to game data.
import std;
import dictionary;

fn normalized_gem_value(store: u8[>..]&, key: u8[:], value: u8[:]) -> const u8[:] {
    let source = trim(value);
    let section = starts_with(key, "skill_section") && ends_with(key, "_text");
    let stat = key == "stat_text" || ends_with(key, "_stat_text");
    if find(source, "{{!}}") < 0 && (!(section || stat) || !contains(source, '\n')) { return source; }
    var raw: u8[>..] = [];
    format_replaced(raw, source, "{{!}}", "|");
    let start = store.len;
    if section {
        for line, i in split(raw, '\n') {
            if i > 0 { store.push('\n'); }
            store.append(trim(line));
        }
    } else if stat {
        let lines = split(raw, '\n');
        for raw_line, i in lines {
            let line = if i + 1 < lines.len && ends_with(raw_line, "<br>\r") { raw_line[..raw_line.len - 1] } else { raw_line };
            if i == 0 { store.append(line); }
            else if ends_with(store[start..], "<br>") { store.append(trim_start(line)); }
            else { store.push('\n'); store.append(line); }
        }
    } else { store.append(raw); }
    return store[start..];
}

fn cell_field(fields: GemField[>..]&, store: u8[>..]&, key: u8[:], value: u8[:]) {
    fields.push(GemField { gem_keep(store, key), gem_keep(store, value) });
}

fn decoded_cells(p: GemProgression&, fields: GemField[>..]&, bytes: u8[>..]&) {
    var levels: GemRow[>..] = [];
    for row in p.rows {
        if row.table == "gem_levels" { levels.push(row); continue; }
        if row.table == "gem_static" { cell_field(fields, bytes, str("gem_static[", row.key, "]"), row.value); }
        else if row.table == "gem_level_text" { cell_field(fields, bytes, str("gem_level_text[", row.group, "]"), row.value); }
        else { cell_field(fields, bytes, str(row.table, "[", row.group, "].", row.key), row.value); }
    }
    var i = 0;
    for offset in p.count {
        let n = if p.fixed > 0 { p.fixed } else { offset + 1 };
        let prefix = str("gem_levels[", n, "]");
        cell_field(fields, bytes, prefix, "True");
        while i < levels.len && levels[i].group == n {
            cell_field(fields, bytes, str(prefix, ".", levels[i].key), levels[i].value);
            i++;
        }
    }
}

fn rendered(a: GemAudit&, page: SkillPage&, text: u8[:], fields: GemField[>..]&, bytes: u8[>..]&, collect: bool = true) -> bool {
    if !starts_with(text, "{{Item\n|") || !ends_with(text, "\n}}") {
        page.error.append("Expected an Item infobox"); return false;
    }
    var arguments: GemField[>..]    = [];
    var buffer:    u8[>..]          = [];
    var changed:   const u8[:][>..] = [];
    var positions = dictionary<const u8[:], i64> {};
    positions.reserve(page.fields.len);
    fn note(key: u8[:]) { if !contains(changed, key) { changed.push(key); } }
    for part in split(text[8..text.len - 3], "\n|") {
        let key, raw, ok = split_once(part, " =");
        if !ok || key.len == 0 || !positions.insert(key, arguments.len) {
            page.error.append("Invalid Item arguments"); return false;
        }
        let value = normalized_gem_value(buffer, key, raw);
        arguments.push(GemField { key, value });
        if gem_table_field(key) { continue; }
        if collect && key != "gem_level_count" { cell_field(fields, bytes, key, value); }
    }
    var matched = 0;
    for field in page.fields {
        let at = positions.get(field.key);
        if !at { note(field.key); continue; }
        matched++;
        let value = arguments[at].value;
        if !gem_table_field(field.key) && value != field.value && value != normalized_gem_value(buffer, field.key, field.value) { note(field.key); }
    }
    if matched != arguments.len {
        for f in arguments { if !(any(page.fields) { it.key == f.key }) { note(f.key); } }
    }
    var decoded = GemProgression {};
    let invalid = decode_gem(arguments, decoded);
    if invalid.len > 0 { format(page.error, "Invalid ", invalid, " in gem progression."); return false; }
    let source = page.progression.rows[..];
    for row, i in decoded.rows {
        if i >= source.len { note(row.table); continue; }
        let before = source[i];
        if row.table != before.table || row.group != before.group || row.key != before.key || row.slot != before.slot
            || (row.value != before.value && row.value != normalized_gem_value(buffer, row.table, before.value)) {
            note(row.table);
        }
    }
    for i in decoded.rows.len..source.len { note(source[i].table); }
    if changed.len > 0 {
        sort_names(changed);
        a.finding("wikitext_round_trip", "", true);
        a.detail("fields", changed);
    }
    if collect { decoded_cells(decoded, fields, bytes); }
    return true;
}
