import std;
import os;

extern fn destination_state(path: const u8[:], source: const u8[:]) -> i32;
extern fn stage_folder(path: u8[:]) -> i32;
extern fn publish_new(from: const u8[:], to: const u8[:]) -> i32;

fn terminated(path: u8[:]) -> u8[>..] {
    var z: u8[>..] = [];
    z.append(path);
    z.push(0);
    return z;
}

fn local_path(value: u8[:]) -> u8[>..] {
    var path: u8[>..] = [];
    if value == "~" || starts_with(value, "~/") {
        if !env("HOME", path) { fail("Cannot determine home folder."); }
        path.append(value[1..]);
    } else { path.append(value); }
    var clean: u8[>..] = [];
    if starts_with(path, "/") { clean.push('/'); }
    for part in split(path, '/') {
        if part.len == 0 || part == "." { continue; }
        if clean.len > 0 && clean[clean.len - 1] != '/' { clean.push('/'); }
        clean.append(part);
    }
    if clean.len == 0 { clean.push('.'); }
    return clean;
}

fn check_output(path: u8[:]) {
    let state = destination_state(terminated(path), terminated(""));
    if state == 1 { fail(str(path, " already exists. Choose a new destination.")); }
    if state < 0 { fail("A parent is not a folder. Choose a different path."); }
}

fn filename(name: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    for c in name {
        if c < 32 || contains("<>:\"/\\|?*", c) { out.push('_'); }
        else { out.push(c); }
    }
    return out;
}

fn lua_field(out: u8[>..]&, key: u8[:], value: u8[:]) {
    format(out, "    [\"", key, "\"] = \"");
    for c in value {
        if c == '"' || c == '\\' || c < 32 {
            out.append("\\0");
            if c < 10 { out.push('0'); }
            format(out, c as i64);
        } else { out.push(c); }
    }
    out.append("\",\n");
}

fn render(row: json::Node&, lua: bool) -> u8[>..] {
    var out: u8[>..] = [];
    fn put(key: u8[:], value: u8[:]) {
        if lua {
            lua_field(out, key, value);
        } else { format(out, "|", key, " = ", value, "\n"); }
    }
    fn mods() {
        for kind in ["implicit", "explicit"] {
            let list = json::member(row, str(kind, "_mods"));
            if list {
                var index = 0;
                json::each(list) { item =>
                    index++;
                    let value, ok = json::as_string(item);
                    var clean: u8[>..] = [];
                    format_replaced(clean, value, "—", "-");
                    put(str(kind, index, "_text"), clean);
                };
            }
        }
    }
    fn drop() {
        let info = field(row, "drop_info");
        if info == "Drop disabled" { put("drop_enabled", "false"); }
        else if info.len > 0 { put("drop_text", info); }
    }
    if lua { out.append("return {\n"); put("rarity_id", "unique"); }
    else { out.append("{{Item\n"); }
    put("name", field(row, "name"));
    put("class_id", field(row, "class_id"));
    if !lua { put("rarity_id", "unique"); }
    put("base_item", field(row, "base_item"));
    if lua { mods(); } else { drop(); }
    let corrupted, valid = json::as_bool(json::member(row, "is_corrupted"));
    if corrupted { put("is_corrupted", "true"); }
    let limit, present = json::as_i64(json::member(row, "jewel_limit"));
    if present { put("jewel_limit", str(limit)); }
    if !lua { mods(); }
    let flavour = field(row, "flavour_text");
    if flavour.len > 0 {
        var clean: u8[>..] = [];
        format_replaced(clean, flavour, "\n", "<br>");
        put("flavour_text", clean);
    }
    if lua { drop(); out.push('}'); } else { out.append("}}"); }
    return out;
}

// Aliases are lookup keys; the batch emits one article per canonical source row.
fn batch_uniques(job: BatchPages&, snapshot: u8[:] = "") {
    with_uniques(if snapshot.len == 0 { "embedded uniques" } else { snapshot }, snapshot.len > 0) { root, records, choices, lookup =>
        for row in records {
            add_batch_entry(job, field(row, "name"), render(row, false), trim(field(row, "review_note")), false);
        }
    };
}

fn review(name: u8[:], note: u8[:]) {
    var line = str("Review unique_", filename(name), ".txt · ");
    for c in note {
        if c == '\n' { line.append("\\n"); }
        else if c == '\r' { line.append("\\r"); }
        else if c < 32 || c == 127 {
            let hex = "0123456789abcdef";
            line.append("\\x"); line.push(hex[c / 16]); line.push(hex[c % 16]);
        } else { line.push(c); }
    }
    line.push('\n');
    write_stderr(line);
}

fn save(rows: json::Node&[:], target: u8[:], folder: bool, lua: bool, quiet: bool) {
    if lua && !folder && rows.len > 1 { fail("This export produces multiple Lua modules. Use --output-dir DIR."); }
    publish(rows, target, folder, quiet) { row, label, draft =>
        let name = field(row, "name");
        let note = trim(field(row, "review_note"));
        if note.len > 0 { review(name, note); }
        format(label, "unique_", filename(name), if note.len > 0 { " - review" } else { "" }, if lua { ".lua" } else { ".txt" });
        draft.append(render(row, lua));
    };
}

fn publish<F>(rows, target: u8[:], folder: bool, quiet: bool) {
    let stdout = !folder && target == "-";
    var parent = 0;
    for c, i in target {
        if c == '/' { parent = i + 1; }
    }
    var staging = terminated(str(target[..parent], ".pypoe-XXXXXX"));
    let dir = staging[..staging.len - 1];
    if !stdout {
        for c, i in target[..parent] {
            if c == '/' && i > 0 && !make_dir(target[..i]) { fail("A parent is not a folder. Choose a different path."); }
        }
        if stage_folder(staging) == 0 { fail(str("Cannot create a temporary folder for ", target)); }
    }
    var combined: u8[>..]   = [];
    var files:    u8[][>..] = [];
    var failed = false;
    for row, i in rows {
        var label: u8[>..] = []; var draft: u8[>..] = []; F(row, label, draft);
        if folder {
            let file = str(dir, "/", label);
            files.push(copy(file));
            if file_exists(file) || !write_file(file, draft) { failed = true; break; }
        } else {
            if i > 0 { combined.push('\n'); }
            combined.append(draft);
            combined.push('\n');
        }
    }
    if stdout { write_stdout(combined); return; }
    let file = str(dir, "/draft");
    if !folder { files.push(copy(file)); failed = !write_file(file, combined); }
    var status: i32 = -1;
    if !failed { status = publish_new(terminated(if folder { dir } else { file }), terminated(target)); }
    if status != 0 { for f in files { delete_file(f); } }
    if !folder || status != 0 { delete_dir(dir); }
    if status == 1 { fail(str(target, " already exists. Choose a new destination.")); }
    if status != 0 { fail(str("Export incomplete: ", target)); }
    if quiet { return; }
    if folder { write_stderr(str("Saved ", rows.len, if rows.len == 1 { " file in " } else { " files in " }, target, "\n")); }
    else { write_stderr(str("Saved to ", target, "\n")); }
}
