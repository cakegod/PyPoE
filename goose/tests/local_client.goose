// Exercise the real CLI against independent, tiny loose game files.
import std;
import binary;
import json;
import os;
import fixtures_dat from "./fixtures_dat";
import runner from "./runner";

let build = "1.0.0.2.8";
fn put_table(s: Suite&, root: u8[:], name: u8[:], f: Fake&) {
    fake_finish(f);
    s.install(str(root, "/Data/Balance/", name, ".datc64"), f.data);
}
fn pair(f: Fake&, a: u8[:], b: u8[:]) {
    let i = f.count;
    fake_row(f); fake_text(f, i, 0, a); fake_text(f, i, 8, b);
    if f.width == 52 { for offset in [16, 24, 36, 44] { fake_text(f, i, offset, ""); } }
}
fn base(f: Fake&, key: u8[:], kind: i64, label: u8[:], level: i64 = 1) {
    let i = f.count;
    fake_row(f);
    fake_text(f, i, 0, str("Metadata/Items/Test/", key)); fake_ref(f, i, 8, kind);
    fake_int(f, i, 24, 1); fake_int(f, i, 28, if kind == 0 { 2 } else { 1 });
    fake_text(f, i, 32, label); fake_text(f, i, 40, "Metadata/Test"); fake_int(f, i, 48, level);
    for j in 8 { f.data[4 + i * f.width + 52 + j] = 0xfe; }
    fake_text(f, i, 160, "");
}
fn index_bytes() -> u8[>..] {
    var data: u8[>..] = [];
    put(data, 1); put(data, 4); data.append("test"); put(data, 12); put(data, 1);
    data.push_n(0, 16); put(data, 12); put(data, 1);
    binary::write_u64le(data, 0x07e47507b4a92e53);
    data.push_n(0, 12); bundle(data, "\0", false);
    var raw: u8[>..] = [];
    bundle(raw, data);
    return raw;
}
fn client(s: Suite&, path: u8[:], item: u8[:] = "Relique d'urne", gem: u8[:] = "Gemme brute", extra: u8[:] = "", indexed: bool = true) {
    if !s.emit { return; }
    var f = Fake {};
    fake_init(f, 150); pair(f, "Relic", "Relics"); pair(f, "UncutSkillGemStackable", "Uncut Skill Gems");
    s.put_table(path, "ItemClasses", f);
    fake_init(f, 0); s.put_table(path, "SkillGems", f);
    for i in 2 {
        let folder = if i == 0 { "" } else { "French/" };
        fake_init(f, 365);
        base(f, "Urn", 0, if i == 0 { "Urn Relic" } else { item });
        base(f, "Gem", 1, if i == 0 { "Uncut Skill Gem" } else { gem });
        if i == 1 && extra.len != 0 { base(f, "Urn2", 0, extra, 8); base(f, "Gem2", 1, extra); }
        s.put_table(path, str(folder, "BaseItemTypes"), f);
        fake_init(f, 52);
        pair(f, "SkillGemBlueText", if i == 0 { "Grants a level {0} gem." } else { "Confère une gemme de niveau {0}." });
        pair(f, "ItemDescriptionUncutSkillGem", if i == 0 { "Choose a skill." } else { "Choisissez une compétence." });
        s.put_table(path, str(folder, "ClientStrings"), f);
    }
    var it: u8[>..] = [255, 254];
    for c in "version 1\nextends \"nothing\"\n" { it.push(c); it.push(0); }
    s.install(str(path, "/Metadata/Test.it"), it);
    if indexed { s.install(str(path, "/Bundles2/_.index.bin"), index_bytes()); }
}
fn exact(s: Suite&, cmd: u8[:], expected: u8[:]) {
    let out, err = s.run(cmd);
    if !s.emit && (out != expected || err.len > 0) { abort(str(cmd, ": ", out, err)); }
}
fn lookup(s: Suite&) {
    let dir = str(s.folder(), "/", build);
    s.client(build);
    for lang, i in ["English", "French"] {
        let item = if i == 0 { "Urn Relic" } else { "Relique d'urne" };
        let gem = if i == 0 { "Uncut Skill Gem" } else { "Gemme brute" };
        let options = str("|--language|", lang, "|--data-dir|", dir);
        s.exact(str("--offline|item|find", options), str(item, "\n"));
        s.exact(str("--offline|gem|find", options), str(gem, "\n"));
        let cmd = str("--offline|--quiet|gem|export", options);
        let page, err = s.run(str(cmd, "|", gem));
        s.exact(str(cmd, "|--id|Metadata/Items/Test/Gem"), page);
        if !s.emit {
            if err.len > 0 { abort(err); }
            has(page, str("|name = ", gem, "\n")); lacks(page, "|gem_level_count");
            has(page, if i == 0 { "|description = Grants a level # gem.\n|help_text = Choose a skill.\n" } else { "|description = Confère une gemme de niveau #.\n|help_text = Choisissez une compétence.\n" });
        }
    }
    let dest = str(s.folder(), "/uncut-only");
    s.failure(str("--offline|gem|export|--data-dir|", dir, "|--all|--output-dir|", dest), 1, "No named skill gems in this build");
    if !s.emit { absent(dest); }
    let config = str(s.folder(), "/user.conf");
    let saved = str("[Config]\npoe2_data_dir = \"", dir, "\"\nlanguage = French\n");
    s.setup("user.conf", saved);
    s.exact(str("gem|find|--config|", config, "|--language|English"), "Uncut Skill Gem\n");
    s.exact(str("gem|find|--config|", config, "|--data-dir|", dir), "Gemme brute\n");
    if !s.emit && load(config) != saved { abort(config); }
}
fn reject_labels(s: Suite&) {
    for bad, i in ["\nnext", "\r\nnext", "\r", "\n", "\r\n", "\x1b", "\xe2\x80\xae", "\xe2\x80\x8b", " ", " ", " ", "\xcd\x8f", "\xcc\x81 \xcd\x8f"] {
        let blank = i >= 8;
        let dir = str(s.folder(), "/", build);
        s.client(build, if blank { bad } else { "Relique" }, if blank { bad } else { "Gemme" }, str(if blank { "" } else { "Hidden" }, bad));
        for kind in ["gem", "item"] {
            for query in ["", if kind == "gem" { "|Gemme" } else { "|Relique" }] {
                if blank && query.len > 0 { continue; }
                let err = s.failure(str(kind, "|find|--data-dir|", dir, "|--language|French", query), 1, if blank { "blank" } else { "Check the selected game files" });
                if !s.emit { lacks(err, if blank { "drop level" } else { "Hidden" }); }
            }
        }
    }
}
fn main() {
    var root: u8[>..] = [];
    if !env("PYPOE_TEST_ROOT", root) { abort("run with tools/ci/goose-cli-tests.sh"); }
    var s = Suite { root, args().len == 1 };
    lookup(s);
    reject_labels(s);
    unicode_cases(s);
    loose_tables(s);
    exclusions(s);
    corrupted(s);
    cache_versions(s);
    tag_keys(s);
}

fn label(node: json::Node?, key: u8[:], expected: u8[:]) {
    let value, ok = json::as_string(json::member(node, key));
    if !ok || value != expected { abort(str("expected ", key, " = ", expected, ", got ", value)); }
}
fn inspect_name(report: u8[:], name: u8[:]) {
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(report, doc, decoded);
    guard root else { abort(err); }
    label(root, "language", "French"); label(root, "patch", build);
    let tables = json::member(json::member(root, "source"), "tables");
    let rows = json::member(tables, "BaseItemTypes.dat64");
    guard rows else { abort("no inspected base items"); }
    label(json::member(rows.first, "fields"), "Name", name);
}
fn unicode_cases(s: Suite&) {
    for space in [" ", " "] {
        let item = str("Éclat", space, "d'urne");
        let gem = str("E\xcc\x81clat", space, "brut");
        let relative = str("Jeu", space, "local/", build);
        let options = str("|--data-dir|", s.folder(), "/", relative, "|--language|French");
        s.client(relative, item, gem);
        for kind in ["item", "gem"] {
            let name = if kind == "gem" { gem[..] } else { item[..] };
            s.exact(str(kind, "|find", options, "|", name), str(name, "\n"));
            let out, err = s.run(str(kind, "|export|", name, options));
            let reordered, note = s.run(str(kind, "|export", options, "|", name));
            if !s.emit { has(out, name); if reordered != out || note != err { abort(name); } }
        }
        let text, msg = s.run(str("gem|inspect", options, "|", gem));
        if !s.emit { if msg.len > 0 { abort(msg); } inspect_name(text, gem); }
    }
}
fn client_text(data: u8[:], wanted: u8[:]) {
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(data, doc, decoded);
    guard root else { abort(err); }
    let rows = json::member(root.first, "data");
    guard rows else { abort("missing ClientStrings"); }
    label(rows.first, "Text", wanted);
}
fn strings(s: Suite&, folder: u8[:], text: u8[:]) {
    var f = Fake {};
    fake_init(f, 52); pair(f, "Test", text);
    s.put_table(build, str(folder, "ClientStrings"), f);
}
fn loose_tables(s: Suite&) {
    for pair in ["French| frEnCh ", "Japanese|japanese", "french|french", "Custom|Custom"] {
        let folder, option, ok = split_once(pair, '|');
        let cmd = str("table|export|ClientStrings|--objects|--data-dir|", s.folder(), "/", build);
        s.strings("", "base"); s.strings(str(folder, "/"), "localized");
        let localized, err = s.run(str(cmd, "|--language|", option));
        let normal, info = s.run(cmd);
        if !s.emit { client_text(localized, "localized"); client_text(normal, "base"); }
    }
    for mode in ["replace", "strict"] {
        let text = "Maelström 雪 🌊";
        s.setup(".encoding", mode);
        s.strings("", text);
        var f = Fake {}; fake_init(f, 0); s.put_table(build, "Stats", f);
        let out, err = s.run(str("table|export|ClientStrings", if mode == "strict" { "|Stats" } else { "" }, "|--objects|--data-dir|", build));
        if !s.emit { client_text(out, text); }
    }
    let dir = str(s.folder(), "/loose");
    s.client("loose");
    s.exact(str("gem|find|--language|English|--data-dir|", dir), "Uncut Skill Gem\n");
    let cmd = "gem|inspect|Uncut Skill Gem|--language|English|--data-dir|";
    s.failure(str(cmd, dir), 1, "--patch");
    let out, err = s.run(str(cmd, dir, "|--patch|", build));
    if !s.emit {
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, problem = json::parse(out, doc, decoded);
        guard root else { abort(problem); }
        label(root, "patch", build);
    }
    s.client("loose", "Relique d'urne", "Gemme brute", "", false);
    s.failure(str(cmd, "loose|--patch|", build), 1, "_.index.bin");
}
fn exclusions(s: Suite&) {
    var f = Fake {};
    fake_init(f, 150); pair(f, "StackableCurrency", "Currency"); pair(f, "MapFragment", "Fragments");
    s.put_table(build, "ItemClasses", f);
    fake_init(f, 365);
    base(f, "CurrencyBreachShard", 0, "Shard"); base(f, "CurrencyBreachStone", 0, "Stone");
    base(f, "CurrencyBreachFragment", 0, "Hidden"); base(f, "ScarabsA", 1, "Hidden Fragment");
    base(f, "ScarabsB", 0, "Currency Scarab"); base(f, "CurrencyBreachRing", 0, "Hidden Ring");
    s.put_table(build, "BaseItemTypes", f);
    s.exact(str("--offline|item|find|--data-dir|", build), "Currency Scarab\nShard\nStone\n");
}

// A non-finite numeric value must fail even though "NaN" is a valid text ID.
fn float_data(list: bool, last: u32) -> u8[>..] {
    var data: u8[>..] = [];
    put(data, 2);
    if list {
        for offset in [18, 22] {
            binary::write_u64le(data, 8); data.push_n(0, 16);
            binary::write_u64le(data, 1); binary::write_u64le(data, offset as u64); data.push_n(0, 32);
        }
        data.push_n(0xbb, 8);
        data.append("N\0a\0N\0\0\0\0\0");
        binary::write_f32le(data, 1.25); binary::write_u32le(data, last);
    } else {
        data.push_n(0, 16); put(data, 1); binary::write_f32le(data, 1.25);
        data.push_n(0, 16); put(data, 2); binary::write_u32le(data, last);
        data.push_n(0xbb, 8);
    }
    return data;
}
fn corrupted(s: Suite&) {
    for bits, i in [0x7fc00000, 0x7f800000, 0xff800000] {
        let list = i == 1;
        let name = if list { "SurgeEffects" } else { "AttackSkillDamageScalingValues" };
        let field = if list { "Data0" } else { "Scaling" };
        let path = str("Data/Balance/", name, ".datc64");
        let cmd = str("table|export|", name, "|--data-dir|.|--patch|", build);
        s.install(path, float_data(list, 0xc0200000));
        let valid, msg = s.run(str(cmd, "|--objects"));
        if !s.emit {
            var doc:     json::Node[>..] = [];
            var decoded: u8[>..]         = [];
            let root, err = json::parse(valid, doc, decoded);
            guard root else { abort(err); }
            let rows = json::member(root.first, "data");
            guard rows else { abort(name); }
            let first = rows.first;
            guard first else { abort(name); }
            let row = first.next;
            let cell = json::member(row, field);
            guard cell else { abort(field); }
            if list {
                label(row, "Id", "NaN");
                match cell.val { Arr a => { if a.count != 1 { abort(name); } }, _ => { abort(field); } }
            }
            let value, ok = json::as_f64(if list { cell.first } else { json::member(row, field) });
            if !ok || value != -2.5 { abort(name); }
        }
        for opts in ["", "|--objects|--compact|-o|candidate.json"] {
            let dir = s.folder();
            s.install(path, float_data(list, bits as u32)); s.setup("previous.json", "previous export");
            let error = s.failure(str(cmd, opts), 1, str(name, ".dat: row 1, column ", field));
            if s.emit { continue; }
            has(error, "JSON"); has(error, "non-finite");
            if load(str(dir, "/previous.json")) != "previous export" { abort(dir); }
            absent(str(dir, "/candidate.json")); lacks(entries(dir), ".part");
        }
    }
    for opts in ["", "|--format|json|-o|out", "|--format|parquet|--output-dir|out"] {
        var plugin: u8[>..] = [];
        if starts_with(opts, "|--format|parquet") && (!env("PYPOE_TEST_PARQUET", plugin) || !file_exists(plugin)) {
            if !s.emit { print("Skipped truncated Parquet list (no Arrow plugin)"); }
            continue;
        }
        let dir = s.folder();
        let data = float_data(true, 0x40200000);
        s.install("Data/Balance/SurgeEffects.datc64", data[..data.len - 1]);
        let err = s.failure(str("table|export|SurgeEffects|--data-dir|.|--patch|", build, opts), 1, "Cannot decode");
        if s.emit { continue; }
        has(err, "SurgeEffects"); absent(str(dir, "/out")); lacks(entries(dir), ".part"); lacks(entries(dir), ".pypoe-");
    }
}
fn cache_versions(s: Suite&) {
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) { abort("missing repo"); }
    let source = load(str(repo, "/tests/fixtures/minimal_data/Data/ItemClasses.datc64"));
    let path = ".cache/pypoe/3.30.0.6/Data/ItemClasses.datc64";
    let manifest = ".cache/pypoe/3.30.0.6/manifest.json";
    let options = "|--game|1|--patch|3.30.0.6";
    let cmd = str("table|export|ItemClasses.dat", options);
    s.install(path, source);
    let loose, note = s.run(cmd);
    s.install(path, source); s.setup(manifest, "{\"patch\":\"3.30.0.6\",\"tables\":{},\"files\":{}}");
    let pinned, log = s.run(cmd);
    if !s.emit {
        if pinned != loose { abort("manifest changed export"); }
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(loose, doc, decoded);
        guard root else { abort(err); }
        let rows = json::member(root.first, "data");
        guard rows else { abort("missing data"); }
        match rows.val { Arr a => { if a.count != 105 { abort("incomplete export"); } }, _ => { abort("expected rows"); } }
    }
    for invalid in ["{", "{\"tables\":{},\"files\":{}}"] {
        s.install(path, source); s.setup(manifest, invalid);
        s.failure(cmd, 1, "Invalid patch manifest");
    }
    for prefix in ["table|export|ItemClasses.dat", "item|export|Crude Bow"] {
        let dir = s.folder();
        s.install(path, source); s.setup(manifest, "{\"patch\":\"3.30.0.5\",\"tables\":{},\"files\":{}}");
        s.setup("existing", "previous export");
        s.failure(str(prefix, options, "|-o|existing"), 1, "Requested build 3.30.0.6, cache contains 3.30.0.5");
        if !s.emit && load(str(dir, "/existing")) != "previous export" { abort(dir); }
    }
    let english = "Data/ItemClasses.datc64";
    let french = "Data/French/ItemClasses.datc64";
    for fmt in ["json", "parquet"] {
        for reverse in 2 {
            let dir = s.folder();
            s.install(path, source); s.install(str(".cache/pypoe/3.30.0.6/", french), "\0\0\0\0\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb");
            let target = if fmt == "json" { "items.json" } else { "tables/ItemClasses.parquet" };
            s.install(target, "previous export");
            let error = s.failure(str("table|export|", if reverse == 0 { english } else { french }, "|ItemClasses.dat|", if reverse == 0 { french } else { english }, options, "|--format|", fmt, if fmt == "json" { "|-o|items.json" } else { "|--output-dir|tables" }), 1, "separately");
            if !s.emit {
                has(error, english); has(error, french);
                if load(str(dir, "/", target)) != "previous export" { abort(target); }
            }
        }
    }
}
fn tag_keys(s: Suite&) {
    var tags = Fake {};
    fake_init(tags, 44);
    for key, i in ["default", "gem-tag"] {
        fake_row(tags); fake_text(tags, i, 0, key); fake_text(tags, i, 12, if i == 0 { "" } else { "L'éclat" });
    }
    s.put_table(build, "Tags", tags);
    let out, _ = s.run(str("module|export|tags|--data-dir|", build, "|--quiet"));
    if !s.emit && out != "local data = {\n\tdefault = {},\n\t['gem-tag'] = {\n\t\tname = 'L\\'éclat',\n\t},\n}\nreturn data\n" { abort(out); }
}
