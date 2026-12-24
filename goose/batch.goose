import std;
import json;
import os;
import dictionary;
import release from "./release";

extern fn batch_create(path: const u8[:], body: const u8[:]) -> i32;

root struct BatchPages {
    directory:   const u8[:], offset: i64,
    pages:       i64                            = 0, skipped: i64 = 0, held: i64 = 0, local: i64 = 0,
    manifest:    u8[>..]                        = [], stream: u8[>..] = [],
    game:        i64                            = 2, blocked: i64 = 0, created: i64 = 0, updated: i64 = 0, failures: i64 = 0,
    manifest_fd: i32                            = -1, stream_fd: i32 = -1, capture: bool = true,
    titles:      dictionary<const u8[:], bool>? = null,
}

// Keep underscores distinct from spaces without creating wiki signatures.
fn batch_title(prefix: u8[:], id: u8[:]) -> u8[>..] {
    var title = str(prefix);
    var i = 0;
    while i < id.len {
        let c = id[i]; i++;
        if c != '_' {
            if c == '-' || c == '~' { title.push('-'); }
            title.push(c); continue;
        }
        let start = i - 1;
        while i < id.len && id[i] == '_' { i++; }
        if i - start > 2 { format(title, "~-", i - start, "~"); }
        else { title.append(if i - start == 2 { "~~" } else { "~" }); }
    }
    return title;
}

fn batch_filename(n: i64, title: u8[:]) -> u8[>..] {
    var safe = str(""); var replaced = false;
    for c in title {
        let allowed = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || contains("._ -", c);
        if safe.len == 0 && (c == '.' || c == ' ') { continue; }
        if allowed { safe.push(c); } else if !replaced { safe.push('_'); }
        replaced = !allowed;
    }
    var end = safe.len;
    while end > 0 && contains(" .", safe[end - 1]) { end--; }
    let digits = str(n); var file = str("");
    for i in max(0, 5 - digits.len) { file.push('0'); }
    format(file, digits, "_", if end == 0 { "page" } else { safe[..min(end, 150)] }, ".wiki");
    return file;
}

fn batch_frame(out: u8[>..]&, value: u8[:]) {
    if value.len > 4294967295 { fail("Batch field too large."); }
    for i in 4 { out.push(((value.len >> (8 * i)) & 255) as u8); }
    out.append(value);
}

fn add_batch_page(job: BatchPages&, prefix: u8[:], id: u8[:], body: u8[:], hold: u8[:], local: bool) {
    if body.len == 0 { job.skipped++; return; }
    job.add_batch_entry(batch_title(prefix, id), body, hold, local);
}

// Projections supply the wiki title (not a filename or DAT label); an existing
// draft may have a zero-byte body. Local-only drafts deliberately frame no title.
fn add_batch_entry(job: BatchPages&, title: u8[:], body: u8[:], hold: u8[:], local: bool) {
    if title.len == 0 { job.skipped++; return; }
    job.pages++;
    let titles = job.titles;
    if local { job.local++; }
    else if job.game == 2 && (starts_with(title, "Skill:") || starts_with(title, "Monster:")) { job.blocked++; }
    else if titles {
        if titles.contains(batch_key(title, job.game)) { job.updated++; } else { job.created++; }
    }
    if hold.len > 0 { job.held++; }
    if job.directory.len > 0 {
        let file = batch_filename(job.offset + job.pages, title);
        if batch_create(terminated(str(job.directory, "/", file)), body) == 0 { fail(str("Cannot write ", file)); }
        var line = str("{\"title\": ");
        if local { line.append("null"); } else { json::format_string(line, title); }
        format(line, ", \"file\": \"", file, "\", \"text_bytes\": ", body.len);
        if local { line.append(", \"draft_name\": "); json::format_string(line, title); }
        if hold.len > 0 { line.append(", \"review\": "); json::format_string(line, hold); }
        line.append("}\n");
        if job.manifest_fd >= 0 {
            if batch_write(job.manifest_fd, line) == 0 { fail("Cannot write batch manifest."); }
        } else if job.capture { job.manifest.append(line); }
    }
    if job.stream_fd >= 0 || job.capture {
        var frame: u8[>..] = [];
        batch_frame(frame, if local { "" } else { title }); batch_frame(frame, body);
        if job.stream_fd >= 0 {
            if batch_write(job.stream_fd, frame) == 0 { fail("Cannot write batch stream."); }
        } else { job.stream.append(frame); }
    }
}

extern fn batch_write(fd: i32, body: const u8[:]) -> i32;
extern fn batch_spawn() -> i32;
extern fn batch_done(values: const i64[:]);
extern fn batch_wait(pid: i32, values: i64[:]) -> i32;
extern fn batch_open(path: const u8[:]) -> i32;
extern fn batch_position(fd: i32) -> i64;
extern fn batch_rewind(fd: i32, size: i64) -> i32;
extern fn batch_close(fd: i32) -> i32;
// Only this worker's new private directory is traversed. Existing output
// files are never removed or replaced, even on an unexpected collision.
fn finish_batch_files(stage: u8[:], target: u8[:], keep: bool) -> bool {
    var listing: u8[>..] = [];
    if !list_dir(stage, listing) { return false; }
    for name in split(listing, '\n') {
        if name.len == 0 { continue; }
        let src = str(stage, "/", name);
        if keep {
            if publish_new(terminated(src), terminated(str(target, "/", name))) != 0 { return false; }
        } else if !delete_file(src) { return false; }
    }
    return delete_dir(stage);
}

extern fn title_upper_point(cp: i32, out: i32[:]) -> i64;
extern fn title_space(cp: i32) -> i32;

fn batch_key(raw: u8[:], game_id: i64) -> u8[>..] {
    var key = str(""); var space = false; var at_start = true; var colons = true;
    each_utf8(raw) { cp =>
        let white = cp == 95 || title_space(cp as i32) != 0;
        if !(at_start && white) {
            at_start = false;
            if !(colons && cp == 58) {
                colons = false;
                if white { space = key.len > 0; }
                else {
                    if space { key.push(' '); space = false; }
                    key.push_utf8(cp);
                }
            }
        }
    };
    let prefix, word, named = split_once(key, ':');
    var out = str(""); var local: const u8[:] = key[..];
    if named {
        let project = if game_id == 2 { "Path of Exile 2 Wiki" } else { "Path of Exile Wiki" };
        let extra = if game_id == 2 { "Buff" } else { "Mastery" };
        let names = ["Template", "Module", "Passive Skill", "Modifier", "Monster", "Stat", "Skill", "Area", "Guide", "Map", "Category", "Help", "MediaWiki", "Widget", "File", project, extra];
        let match_ns = folded(prefix);
        for ns in names {
            if folded(ns) == match_ns { format(out, ns, ":"); local = trim(word); break; }
        }
    }
    var first = true;
    each_utf8(local) { cp =>
        if first {
            first = false;
            var points: i32[16] = [0; 16];
            let count = title_upper_point(cp as i32, points[..]);
            if count < 0 { fail("Unicode title normalization failed."); }
            for i in count { out.push_utf8(points[i]); }
        } else { out.push_utf8(cp); }
    };
    return out;
}

fn batch_families(game_id: i64) -> const u8[:][>..] {
    if game_id == 2 { return ["items", "uniques", "mods", "passive", "alternate passive", "area", "lua ot", "lua minimap", "lua monster", "lua packs", "lua keywords", "lua tags", "lua gemtags", "ascendancy"]; }
    return ["items", "skills", "mods", "passives", "alt-passives", "areas", "monsters", "masteries", "incursion", "maps", "map-series", "atlas-nodes", "lua-ot", "lua-minimap", "lua-monster", "lua-packs", "lua-bestiary", "lua-blight", "lua-crafting-bench", "lua-delve", "lua-harvest", "lua-heist", "lua-pantheon", "lua-synthesis", "lua-mercenaries"];
}

fn batch_project(root: u8[:], build: u8[:], lang: u8[:], name: u8[:], job: BatchPages&) {
    let first = job.game == 1;
    var none: const u8[:][>..] = [];
    var r = WikiRequest { name, job.game, none[..], none[..], none[..], none[..], "", true };
    var out = Drafts { [], [] };
    var rows = RowOptions {};
    if !first && name == "items" { item_batch(root, build, lang, job); return; }
    if first && (name == "passives" || name == "alt-passives") {
        passive1_batch(root, build, lang, name == "alt-passives", job); return;
    }
    if name == "maps" { map_item_batch(root, build, lang, job); return; }
    if name == "uniques" { batch_uniques(job); return; }
    if name == "area" || name == "areas" { area_batch(root, build, lang, job.game, job); return; }
    if name == "mods" { mod_export(root, build, lang, r, rows, false, out, true, job); return; }
    if !first && (name == "passive" || name == "alternate passive") {
        // Standalone --all includes both tables. Batch owns two separate jobs.
        r.every = false; rows.alternate = name == "alternate passive";
        passive_export(root, build, lang, r, rows, false, out, true, job); return;
    }
    if starts_with(name, "lua ") || starts_with(name, "lua-") { module_batch(root, build, lang, job.game, name[4..], job); return; }
    if name == "ascendancy" {
        var data: u8[>..] = []; var fields: game::Column[>..] = []; var tables: game::Table[>..] = [];
        wiki_tables(root, build, lang, 2, ["Ascendancy"], 1, data, fields, tables);
        ascendancies(tables[0], r, build, false, out, job); return;
    }
    if name == "monsters" { monster_batch(root, build, lang, job.game, job); return; }
    if name == "masteries" { mastery_batch(root, build, lang, job); return; }
    if name == "map-series" || name == "atlas-nodes" { map_metadata_batch(root, build, lang, name, job); return; }
    if name == "incursion" { incursion_batch(root, build, lang, job); return; }
    fail(str("No verified native batch projection for ", name, " in PoE ", job.game, "."));
}

fn batch_snapshot(path: u8[:], game_id: i64, data: u8[>..]&, keys: dictionary<const u8[:], bool>&) {
    var raw: u8[>..] = []; var nodes: json::Node[>..] = []; var decoded: u8[>..] = [];
    if !read_file(local_path(path), raw) { fail(str("Cannot read --wiki-titles ", path)); }
    let root, error = json::parse(raw, nodes, decoded);
    guard root else { fail(str("Invalid --wiki-titles: ", error)); return; }
    fn add(n: json::Node&) {
        let v, ok = json::as_string(n);
        if !ok { fail("Expected a text title in --wiki-titles."); }
        let from = data.len;
        data.append(batch_key(v, game_id));
        keys.insert(data[from..], true);
    }
    match root.val {
        Arr => { json::each(root) { n => add(n); }; },
        Obj => { json::each(root) { n =>
            match n.val { Str => { add(n); }, Arr => { json::each(n) { v => add(v); }; }, _ => {}, }
        }; },
        _ => { fail("--wiki-titles must contain a JSON object or list"); },
    }
}

// Render one native family in a bounded scope. Existing DAT/asset readers
// fail closed via exit; isolate them until they expose recoverable typed errors.
// There is no executable or record protocol between projection and page sink.
fn batch_family(root: u8[:], build: u8[:], lang: u8[:], game_id: i64, name: u8[:], target: u8[:], offset: i64, manifest: i32, stream: i32, snapshot: dictionary<const u8[:], bool>?, counts: i64[:]) -> bool {
    var staging = terminated(str(target, "/.job-XXXXXX"));
    let stage = if target.len > 0 { staging[..staging.len - 1] } else { target };
    var m: i64 = 0; var s: i64 = 0;
    if target.len > 0 {
        m = batch_position(manifest); s = batch_position(stream);
        if m < 0 || s < 0 || stage_folder(staging) == 0 { fail("Cannot stage native batch family."); }
    }
    let pid = batch_spawn();
    if pid < 0 { fail("Cannot start native batch family."); }
    if pid == 0 {
        var job = BatchPages { directory: stage, offset: offset, game: game_id, manifest_fd: manifest, stream_fd: stream, capture: false, titles: snapshot };
        batch_project(root, build, lang, name, job);
        let done = [job.pages, job.created, job.updated, job.blocked, job.failures, job.local, job.held, job.skipped];
        batch_done(done); return false;
    }
    let status = batch_wait(pid, counts);
    if target.len > 0 {
        if status != 1 && (batch_rewind(manifest, m) == 0 || batch_rewind(stream, s) == 0) { fail("Cannot roll back incomplete batch output."); }
        if !finish_batch_files(stage, target, status == 1) { fail("Cannot finalize native batch files."); }
    }
    if status < 0 { fail("Native batch interrupted; no report was published."); }
    return status == 1;
}

fn batch_export(root: u8[:], build: u8[:], lang: u8[:], game_id: i64, target: u8[:], titles: u8[:], fast: bool, quiet: bool) -> i32 {
    var keys:     u8[>..]                        = []; var known = dictionary<const u8[:], bool> {};
    var snapshot: dictionary<const u8[:], bool>? = null;
    if titles.len > 0 { batch_snapshot(titles, game_id, keys, known); snapshot .= known; }
    var manifest: i32 = -1; var stream: i32 = -1;
    if target.len > 0 {
        var listing: u8[>..] = [];
        if !release::ensure_directory(target) || !list_dir(target, listing) || listing.len > 0 { fail(str("Output directory is not empty or writable: ", target)); }
        manifest = batch_open(terminated(str(target, "/pages.jsonl"))); stream = batch_open(terminated(str(target, "/pages.stream")));
        if manifest < 0 || stream < 0 { fail("Cannot create native batch output."); }
    }
    var notes = str("");
    var total: i64[8] = [0; 8]; var results = str(""); var failed = false; var complete = game_id != 2;
    let labels = ["pages", "created", "updated", "blocked", "failures", "local_drafts", "held", "skipped"];
    write_stdout(str("PoE ", game_id, " builder summary\nBuilder  Pages  New  Update  Blocked  Failures\n"));
    let names = batch_families(game_id);
    for name, i in names {
        let stopped = fast && failed;
        var counts: i64[8] = [0; 8]; let started = clock_ns();
        if !stopped {
            if !quiet { write_stderr(str("[", i + 1, "/", names.len, "] Building ", name, "…\n")); }
            if !batch_family(root, build, lang, game_id, name, target, total[0], manifest, stream, snapshot, counts[..]) { counts[4] = 1; }
        }
        if counts[4] > 0 { failed = true; }
        for n, j in counts { total[j] += n; if j >= 3 && n > 0 { complete = false; } }
        if stopped { complete = false; format(notes, "Not run: ", name, " (stopped after failure)\n"); }
        if counts[5] + counts[6] + counts[7] > 0 { format(notes, name, ": ", counts[5], " local only, ", counts[6], " held, ", counts[7], " skipped\n"); }
        if i > 0 { results.append(","); }
        format(results, "{\"name\":"); json::format_string(results, name); results.append(",\"counts\":{");
        for label, j in labels { if j > 0 { results.append(","); } format(results, "\"", label, "\":", counts[j]); }
        format(results, "},\"elapsed\":", (clock_ns() - started) / 1000000000.0, ",\"not_run\":", if stopped { "\"stopped after failure\"" } else { "null" }, "}");
        write_stdout(str(name, "  ", counts[0], "  ", if snapshot { str(counts[1]) } else { str("-") }, "  ", if snapshot { str(counts[2]) } else { str("-") }, "  ", counts[3], "  ", counts[4], if stopped { "  (not run)" } else { "" }, "\n"));
    }
    write_stdout(str("TOTAL  ", total[0], " pages, ", total[4], " failures\n"));
    if notes.len > 0 { write_stdout(notes); }
    if game_id == 2 { write_stdout("For PoE 2 gems use pypoe gem export --all --output-dir gems.\n"); }
    if !snapshot { write_stdout("Created and updated are '-' because no --wiki-titles snapshot was supplied.\n"); }
    if !complete { write_stdout("Coverage incomplete. Check skipped, held, local-only and excluded records.\n"); }
    if target.len > 0 {
        let bytes = batch_position(stream); let finish_manifest = batch_close(manifest); let finish_stream = batch_close(stream);
        if bytes < 0 || finish_manifest == 0 || finish_stream == 0 { fail("Cannot finish native batch output."); }
        let report = str("{\"execution_complete\":", if failed { "false" } else { "true" }, ",\"coverage_complete\":", if complete { "true" } else { "false" }, ",\"excluded\":", if game_id == 2 { "[\"skill gems\"]" } else { "[]" }, ",\"jobs\":[", results, "]}\n");
        let digest = index_digest(str(target, "/pages.stream"));
        if !write_file_atomic(str(target, "/report.json"), report) { fail("Cannot publish native batch report."); }
        write_stdout(str(if failed { "INCOMPLETE" } else { "WROTE" }, " ", total[0], " pages STREAM_BYTES ", bytes, " SHA256 ", digest, " in ", target, "\n"));
    }
    return if failed { 1 } else { 0 };
}
