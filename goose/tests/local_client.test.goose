// Exercise the real CLI against independent, tiny loose game files.
import std;
import binary;
import json;
import os;
import fixtures_dat from "./fixtures_dat";
// Legacy helper module: this pre-existing suite uses load/has/lacks/absent/entries.
import runner from "./runner";
import testing;
import process;
import client_test from "./client_test";
import .local_client_helpers;
fn lookup(t: Test&) {
    var s = Client { test: t };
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
        {
            if err.len > 0 { abort(err); }
            has(page, str("|name = ", gem, "\n")); lacks(page, "|gem_level_count");
            has(page, if i == 0 { "|description = Grants a level # gem.\n|help_text = Choose a skill.\n" } else { "|description = Confère une gemme de niveau #.\n|help_text = Choisissez une compétence.\n" });
        }
    }
    let dest = str(s.folder(), "/uncut-only");
    s.failure(str("--offline|gem|export|--data-dir|", dir, "|--all|--output-dir|", dest), 1, "No named skill gems in this build");
    { absent(dest); }
    let config = str(s.folder(), "/user.conf");
    let saved = str("[Config]\npoe2_data_dir = \"", dir, "\"\nlanguage = French\n");
    s.install("user.conf", saved);
    s.exact(str("gem|find|--config|", config, "|--language|English"), "Uncut Skill Gem\n");
    s.exact(str("gem|find|--config|", config, "|--data-dir|", dir), "Gemme brute\n");
    if load(config) != saved { abort(config); }
}
fn reject_labels(t: Test&) {
    var s = Client { test: t };
    for bad, i in ["\nnext", "\r\nnext", "\r", "\n", "\r\n", "\x1b", "\xe2\x80\xae", "\xe2\x80\x8b", " ", " ", " ", "\xcd\x8f", "\xcc\x81 \xcd\x8f"] {
        let blank = i >= 8;
        let dir = str(s.folder(), "/", build);
        s.client(build, if blank { bad } else { "Relique" }, if blank { bad } else { "Gemme" }, str(if blank { "" } else { "Hidden" }, bad));
        for kind in ["gem", "item"] {
            for query in ["", if kind == "gem" { "|Gemme" } else { "|Relique" }] {
                if blank && query.len > 0 { continue; }
                let err = s.failure(str(kind, "|find|--data-dir|", dir, "|--language|French", query), 1, if blank { "blank" } else { "Check the selected game files" });
                { lacks(err, if blank { "drop level" } else { "Hidden" }); }
            }
        }
    }
}
fn unicode_cases(t: Test&) {
    var s = Client { test: t };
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
            { has(out, name); if reordered != out || note != err { abort(name); } }
        }
        let text, msg = s.run(str("gem|inspect", options, "|", gem));
        { if msg.len > 0 { abort(msg); } inspect_name(text, gem); }
    }
}
fn loose_tables(t: Test&) {
    var s = Client { test: t };
    for pair in ["French| frEnCh ", "Japanese|japanese", "french|french", "Custom|Custom"] {
        let folder, option, ok = split_once(pair, '|');
        let cmd = str("table|export|ClientStrings|--objects|--data-dir|", s.folder(), "/", build);
        s.strings("", "base"); s.strings(str(folder, "/"), "localized");
        let localized, err = s.run(str(cmd, "|--language|", option));
        let normal, info = s.run(cmd);
        { client_text(localized, "localized"); client_text(normal, "base"); }
    }
    for mode in ["replace", "strict"] {
        let text = "Maelström 雪 🌊";
        s.strings("", text);
        var f = Fake {}; fake_init(f, 0); s.put_table(build, "Stats", f);
        let out, err = s.run(str("table|export|ClientStrings", if mode == "strict" { "|Stats" } else { "" }, "|--objects|--data-dir|", build), 0, str("PYTHONIOENCODING=ascii:", mode));
        { client_text(out, text); }
    }
    let dir = str(s.folder(), "/loose");
    s.client("loose");
    s.exact(str("gem|find|--language|English|--data-dir|", dir), "Uncut Skill Gem\n");
    let cmd = "gem|inspect|Uncut Skill Gem|--language|English|--data-dir|";
    s.failure(str(cmd, dir), 1, "--patch");
    let out, err = s.run(str(cmd, dir, "|--patch|", build));
    {
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, problem = json::parse(out, doc, decoded);
        guard root else { abort(problem); }
        label(root, "patch", build);
    }
    s.client("loose", "Relique d'urne", "Gemme brute", "", false);
    s.failure(str(cmd, "loose|--patch|", build), 1, "_.index.bin");
}
fn exclusions(t: Test&) {
    var s = Client { test: t };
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
fn corrupted(t: Test&) {
    var s = Client { test: t };
    for bits, i in [0x7fc00000, 0x7f800000, 0xff800000] {
        let list = i == 1;
        let name = if list { "SurgeEffects" } else { "AttackSkillDamageScalingValues" };
        let field = if list { "Data0" } else { "Scaling" };
        let path = str("Data/Balance/", name, ".datc64");
        let cmd = str("table|export|", name, "|--data-dir|.|--patch|", build);
        s.install(path, float_data(list, 0xc0200000));
        let valid, msg = s.run(str(cmd, "|--objects"));
        {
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
            s.install(path, float_data(list, bits as u32)); s.install("previous.json", "previous export");
            let error = s.failure(str(cmd, opts), 1, str(name, ".dat: row 1, column ", field));

            has(error, "JSON"); has(error, "non-finite");
            if load(str(dir, "/previous.json")) != "previous export" { abort(dir); }
            absent(str(dir, "/candidate.json")); lacks(entries(dir), ".part");
        }
    }
    for opts in ["", "|--format|json|-o|out"] { truncated(s, opts); }
}
fn truncated_parquet(t: Test&) {
    var plugin: u8[>..] = [];
    if !env("PYPOE_TEST_PARQUET", plugin) || !file_exists(plugin) { t.omit(Omit.Skip, "no Arrow plugin"); }
    var s = Client { test: t };
    truncated(s, "|--format|parquet|--output-dir|out");
}
fn cache_versions(t: Test&) {
    var s = Client { test: t };
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) { abort("missing repo"); }
    let source = load(str(repo, "/tests/fixtures/minimal_data/Data/ItemClasses.datc64"));
    let path = ".cache/pypoe/3.30.0.6/Data/ItemClasses.datc64";
    let manifest = ".cache/pypoe/3.30.0.6/manifest.json";
    let options = "|--game|1|--patch|3.30.0.6";
    let cmd = str("table|export|ItemClasses.dat", options);
    s.install(path, source);
    let loose, note = s.run(cmd);
    s.install(path, source); s.install(manifest, "{\"patch\":\"3.30.0.6\",\"tables\":{},\"files\":{}}");
    let pinned, log = s.run(cmd);
    {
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
        s.install(path, source); s.install(manifest, invalid);
        s.failure(cmd, 1, "Invalid patch manifest");
    }
    for prefix in ["table|export|ItemClasses.dat", "item|export|Crude Bow"] {
        let dir = s.folder();
        s.install(path, source); s.install(manifest, "{\"patch\":\"3.30.0.5\",\"tables\":{},\"files\":{}}");
        s.install("existing", "previous export");
        s.failure(str(prefix, options, "|-o|existing"), 1, "Requested build 3.30.0.6, cache contains 3.30.0.5");
        if load(str(dir, "/existing")) != "previous export" { abort(dir); }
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
            {
                has(error, english); has(error, french);
                if load(str(dir, "/", target)) != "previous export" { abort(target); }
            }
        }
    }
}
fn tag_keys(t: Test&) {
    var s = Client { test: t };
    var tags = Fake {};
    fake_init(tags, 44);
    for key, i in ["default", "gem-tag"] {
        fake_row(tags); fake_text(tags, i, 0, key); fake_text(tags, i, 12, if i == 0 { "" } else { "L'éclat" });
    }
    s.put_table(build, "Tags", tags);
    let out, _ = s.run(str("module|export|tags|--data-dir|", build, "|--quiet"));
    if out != "local data = {\n\tdefault = {},\n\t['gem-tag'] = {\n\t\tname = 'L\\'éclat',\n\t},\n}\nreturn data\n" { abort(out); }
}
