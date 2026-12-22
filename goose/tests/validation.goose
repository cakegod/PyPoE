import json;
import std;
import os;
import runner from "./runner";

fn main() {
    var root: u8[>..] = [];
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_ROOT", root) || !env("PYPOE_TEST_REPO", repo) { abort("run with tools/ci/goose-cli-tests.sh"); }
    var s = Suite { root, args().len == 1 };
    schemas(s);
    options(s, repo);
    profiles(s);
    persistence(s, repo);
    local_paths(s, repo);
    uniques(s);
    unique_files(s);
    protect_files(s, repo);
}

fn column(name: u8[:], kind: u8[:], interval: bool = false) -> u8[>..] {
    return str("{\"name\":\"", name, "\",\"type\":\"", kind, "\",\"interval\":", interval, ",\"array\":false,\"references\":null,\"unique\":false,\"file\":null,\"files\":[],\"description\":null}");
}
fn schemas(s: Suite&) {
    let col = column("Power", "i32");
    for vector in ["\"interval\":false|\"interval\":\"false\"", "\"array\":false|\"array\":1", "\"unique\":false|\"unique\":\"false\"", "\"type\":\"i32\"|\"type\":\"futuretype\"", "\"references\":null|\"references\":{\"table\":\"\"}", "\"files\":[]|\"files\":\".dds\"", "\"name\":\"Power\"|\"name\":9"] {
        let old, change, ok = split_once(vector, '|');
        let before, after, found = split_once(col, old);
        if !found || !ok { abort(vector); }
        let dir = s.folder();
        s.setup("input.json", str("{\"tables\":[{\"name\":\"Sample\",\"validFor\":1,\"columns\":[", before, change, after, "]}]}"));
        let err = s.failure("schema|generate|input.json|--game|1|-o|candidate.py", 1, "Sample.dat");
        if !s.emit { has(err, "column 1"); has(err, split(old, '"')[1]); absent(str(dir, "/candidate.py")); }
    }
    for mask in ["true", "1.0", "\"2\"", "0", "4", "1,\"validFor\":2"] {
        let dir = s.folder();
        s.setup("schema.json", str("{\"tables\":[{\"name\":\"Sample\",\"columns\":[],\"validFor\":", mask, "}]}"));
        let cmd = if starts_with(mask, "1,") { "schema|generate|schema.json|--game|1" } else { "schema|generate|schema.json|--game|2|-o|candidate.py" };
        s.failure(cmd, 1, "validFor");
        if !s.emit { absent(str(dir, "/candidate.py")); }
    }
    let table = "{\"name\":\"Sample\",\"validFor\":3,\"columns\":[";
    for reason in ["WeightMin", "Id", "duplicate table"] {
        var columns: u8[>..] = [];
        if reason == "WeightMin" { format(columns, column("WeightValue", "i32", true), ",", column("WeightMin", "i32")); }
        else if reason == "Id" { format(columns, column("Id", "i32"), ",", column("Id", "u32")); }
        else { format(columns, column("Old", "i32"), "]},", table, column("New", "u32")); }
        for dest in ["candidate.py", "-"] {
            let dir = s.folder();
            s.setup("schema.json", str("{\"tables\":[", table, columns, "]}]}"));
            s.setup("candidate.py", "previous candidate");
            let err = s.failure(str("--quiet|schema|generate|schema.json|--game|2|-o|", dest), 1, "Sample.dat");
            if !s.emit { has(err, reason); if load(str(dir, "/candidate.py")) != "previous candidate" { abort(dir); } }
        }
    }
    let original = "{\"tables\":[]}";
    let piped_dir = s.folder();
    s.setup("schema.json", original);
    let piped, stderr = s.run("schema|generate|schema.json|-o|-");
    s.setup("schema.json", original);
    let default_out, default_err = s.run("schema|generate|schema.json");
    let folder = s.folder();
    s.setup("schema.json", original);
    let written, msg = s.run("schema|generate|schema.json|-o|nested/schema.py");
    let conflict = s.folder();
    s.setup("schema.json", original);
    s.failure("schema|generate|schema.json|-o|schema.json", 1, "separate from the schema source");
    if !s.emit {
        has(piped, "Specification(");
        absent(str(piped_dir, "/-"));
        if piped != default_out || stderr != default_err || written.len > 0 || load(str(folder, "/nested/schema.py")) != piped || load(str(conflict, "/schema.json")) != original { abort("schema output"); }
    }
}
fn options(s: Suite&, repo: u8[:]) {
    for flag in ["--domain", "--generation-type", "--game-mode"] {
        for value in ["", "   "] { s.failure(str("mod|export|--all|", flag, "|", value), 2, flag); }
    }
    for option in ["--all", "--all|--output-dir|folder|--effect|Prism", "--output-dir|folder|Prism", "--all|-o|file", "--all|--output-dir|folder|Prism"] {
        s.run(str("gem|export|", option), 2);
    }
    for action in ["export", "package"] {
        let option = if action == "package" { "--output-dir" } else { "-o" };
        for empty in ["", " \t"] {
            let dir = s.folder();
            let err = s.failure(str("gem|", action, "|Prism|--data-dir|.|--patch|", trim(embed_file("../data/default-build")), "|--effect|", empty, "|", option, "|draft"), 2, "--effect");
            if !s.emit { has(err, "non-blank"); absent(str(dir, "/draft")); }
        }
    }
    for flag in ["--objects", "--compact", "--virtual-fields", "--record-length", "--ascii"] {
        let dir = s.folder();
        s.failure(str("table|export|ItemClasses.dat|--game|1|--data-dir|", repo, "/tests/fixtures/minimal_data|--format|parquet|", flag, "|--output-dir|tables"), 2, "JSON output options cannot be used with Parquet");
        if !s.emit { absent(str(dir, "/tables")); }
    }
    for selection, i in ["--series-id|Unknown", "--series|Mirage", "--series-id|", "--all-series", "Beach Map", "--all"] {
        let dir = s.folder();
        s.setup("map_series.lua", "existing draft");
        s.failure(str("map|export|--kind|series|--patch|", trim(embed_file("../data/default-build")), "|--quiet|", selection, "|-o|map_series.lua"), 2, if i < 4 { "--kind series" } else { "map items" });
        if !s.emit && load(str(dir, "/map_series.lua")) != "existing draft" { abort(selection); }
    }
}
fn profiles(s: Suite&) {
    for command in ["help", "help|tui", "help|tui|table", "help|build", "help|build|download", "help|gem", "help|wiki", "help|wiki|compare"] {
        s.setup(".narrow", "");
        let out, err = s.run(command);
        if !s.emit && err.len != 0 { abort(err); }
    }
    let home = s.folder();
    let version, msg = s.run("--version");
    if !s.emit && (version != str("PyPoE ", trim(embed_file("../data/pypoe-version")), "\n") || msg.len != 0 || entries(home).len != 0) { abort(version); }
    s.failure("config|show|--config|.", 1, "Could not read config");
    s.failure("config|get|langauge", 2, "Did you mean 'language'?");
    let broken = "[Config\nbroken";
    for path, i in ["", "config", "wiki|publish", "table|export"] {
        let usage = ["Usage: pypoe", "Usage: pypoe config", "Usage: pypoe wiki publish", "Usage: pypoe table export"];
        for corrupt in 2 {
            var expected: u8[>..] = [];
            for flag in 2 {
                let dir = s.folder();
                let profile = str(dir, "/.PyPoE");
                let config = str(profile, "/exporter.conf");
                if s.emit && corrupt == 1 {
                    if !make_dir(dir) || !make_dir(profile) { abort(profile); }
                    save(config, broken);
                }
                var cmd = str(path);
                if path.len == 0 { format(cmd, if flag == 1 { "--help" } else { "help" }); }
                else if flag == 1 { cmd.append("|--help"); }
                else { cmd = str("help|", path); }
                let out, err = s.run(cmd);
                if s.emit { continue; }
                if !starts_with(out, usage[i]) || err.len > 0 { abort(cmd); }
                if flag == 0 { expected.append(out); } else if out != expected { abort(cmd); }
                if corrupt == 0 { if entries(dir).len != 0 { abort(dir); } }
                else if load(config) != broken || trim(entries(profile)) != "exporter.conf" { abort(config); }
            }
        }
    }
    {
        let config = str(s.folder(), "/bad.conf");
        s.setup("bad.conf", broken);
        let out, err = s.run(str("--config|", config, "|table|export|--help"));
        let error = s.failure(str("--config|", config, "|config|show"), 1, "Could not read config");
        if !s.emit {
            if !starts_with(out, "Usage: pypoe table export") || err.len != 0 || load(config) != broken { abort(config); }
            has(error, config); has(error, "--config PATH");
        }
    }
    for cmd in ["item|find|Bow", "gem|find|Ice", "item|export|Crude Bow", "gem|export|Ice Nova", "gem|inspect|Ice Nova", "gem|check", "gem|package|--output-dir|package|Ice Nova"] {
        let dir = s.folder();
        s.setup(".missing-client", "");
        s.failure(cmd, 1, str(dir, "/configured-missing"));
        if !s.emit { absent(str(dir, "/package")); }
    }
    for cmd, i in ["table|export|ItemClasses|-o|.", "unique|export|--all|--unique-snapshot|missing.json|--output-dir|existing", "gem|package|Ice Nova|--output-dir|existing", "wiki|compare|--live|--page|Short Bow|--state-dir|existing", "site|export|--output-dir|-", "batch|export|--output-dir|-"] {
        let hints = ["output file", "expected a directory, found a file", "expected a directory", "expected a directory", "not stdout", "not stdout"];
        let dir = s.folder();
        s.setup(".missing-client", ""); s.setup("existing", "unchanged");
        s.failure(cmd, if i == 0 { 1 } else { 2 }, hints[i]);
        if !s.emit {
            if load(str(dir, "/existing")) != "unchanged" { abort(cmd); }
            absent(str(dir, "/-"));
        }
    }
}
fn uniques(s: Suite&) {
    for vector in ["explicit_mods|\"wrong\"", "implicit_mods|[123]", "flavour_text|[]", "drop_info|{}", "is_corrupted|\"false\"", "jewel_limit|true", "jewel_limit|0", "jewel_limit|null", "review_note|[]"] {
        let key, value, ok = split_once(vector, '|');
        let dir = s.folder();
        s.setup("custom.json", str("{\"uniques\":[{\"name\":\"Widowhail\",\"base_item\":\"Crude Bow\",\"class_id\":\"Bow\",\"", key, "\":", value, "}]}"));
        s.failure("unique|export|Widowhail|--unique-snapshot|custom.json|-o|draft.txt", 1, key);
        if !s.emit { absent(str(dir, "/draft.txt")); }
    }
    s.setup("bad.conf", "[Config");
    let found, warnings = s.run("--config|bad.conf|unique|find|hail");
    let printed, messages = s.run("unique|export|Widowhail");
    let piped, stderr = s.run("unique|export|-o|-|Widowhail");
    let path = str(s.folder(), "/my drafts/Widowhail.wiki");
    let written, note = s.run(str("unique|export|Widowhail|-o|", path));
    let quiet, log = s.run("unique|export|Widowhail|-o|quiet.wiki|--quiet");
    s.failure(str("unique|export|No Such Unique|-o|", path, "|--quiet"), 1, "No matching export");
    if !s.emit {
        if found != "Spinehail\nWidowhail\n" || warnings.len != 0 || messages.len != 0 { abort(found); }
        if !starts_with(printed, "{{Item\n") || piped != printed || written.len != 0 || load(path) != printed || quiet.len > 0 || log.len > 0 { abort(path); }
        has(note, path); has(printed, "Widowhail"); has(printed, "|base_item = Crude Bow");
    }
    {
        let out, err = s.run("unique|find|no-such-item-999");
        if !s.emit && (out.len != 0 || err.len != 0) { abort(out); }
        s.failure("unique|find|hail|--unique-snapshot|missing.json", 1, "missing.json");
        s.failure("unique|export|Vow|of|Naoma", 1, "pypoe unique find");
        s.failure("unique|export|Widowhail|Widwhail", 1, "Widwhail");
    }
    {
        s.setup("bad.conf", "[Config");
        let out, err = s.run("unique|find|WiDoWh|--config|bad.conf");
        let dir = s.folder();
        s.setup("old.wiki", "unchanged");
        let hint = s.failure("unique|export|Andvarius|widwhail|-o|old.wiki|--quiet", 1, "Did you mean Widowhail?");
        if !s.emit {
            if err.len > 0 || load(str(dir, "/old.wiki")) != "unchanged" { abort(dir); }
            has(out, "Widowhail\n"); has(hint, "pypoe unique find");
        }
    }
    {
        let names, err = s.run("unique|find|agnar");
        let page, ignored = s.run("unique|export|Agnar");
        if !s.emit {
            var count = 0;
            for line in split(names, '\n') { if line == "Agnar" { count++; } }
            if count != 1 { abort(names); }
            var normal: u8[>..] = [];
            for word in words(page) { format(normal, word, " "); }
            for part in ["|name = Agnar", "|base_item = Vampiric Longsword", "|class_id = Two Hand Sword", "Fangs of Agnar", "|explicit6_text ="] { has(normal, part); }
        }
    }
}

fn rows(text: u8[:]) {
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    guard root else { abort(err); }
    let filename, named = json::as_string(json::member(root.first, "filename"));
    if !named || filename != "ItemClasses.dat" { abort("wrong table"); }
    match root.val { Arr tables => { if tables.count != 1 { abort("expected only ItemClasses"); } }, _ => { abort("not a table list"); }, }
    let data = json::member(root.first, "data");
    guard data else { abort("missing table data"); }
    match data.val {
        Arr a => { if a.count != 105 { abort("expected 105 item classes"); } },
        _ => { abort("expected array"); },
    }
}
fn protect_files(s: Suite&, repo: u8[:]) {
    let bundled = "pypoe/resources/poe2/poe2db_uniques.json";
    let original = load(str(repo, "/", bundled));
    for source in [bundled, "source.json"] {
        for alias in ["same", "soft", "hard"] {
            let dir = s.folder();
            s.install(source, original);
            if alias != "same" { s.setup(".link", str(alias, ":", source, "\n")); }
            let target = if alias == "same" { source } else { "alias" };
            let custom = if source == bundled { "" } else { "|--unique-snapshot|source.json" };
            s.failure(str("unique|export|Widowhail", custom, "|-o|", target), 1, "separate from the unique snapshot");
            if !s.emit && load(str(dir, "/", source)) != original { abort(source); }
        }
    }
    {
        let dir = s.folder();
        s.setup("snapshot.json", original);
        s.failure("unique|export|Unknown|--unique-snapshot|snapshot.json|-o|snapshot.json", 1, "separate from the unique snapshot");
        if !s.emit && load(str(dir, "/snapshot.json")) != original { abort(dir); }
    }
    let path = "client/Data/ItemClasses.datc64";
    let table = load(str(repo, "/tests/fixtures/minimal_data/Data/ItemClasses.datc64"));
    let export_cmd = "table|export|ItemClasses.dat|--game|1|--data-dir|client";
    for source in [path, "client/manifest.json"] {
        let content = if source == path { table[..] } else { "{\"patch\":\"3.30.0.6\",\"files\":{},\"tables\":{}}" };
        for alias in ["same", "soft", "hard"] {
            let dir = s.folder();
            s.install(path, table);
            if source != path { s.setup(source, content); }
            if alias != "same" { s.setup(".link", str(alias, ":", source, "\n")); }
            let target = if alias == "same" { source } else { "alias" };
            s.failure(str(export_cmd, "|--language|English|-o|", target), 1, "already exists");
            if !s.emit && load(str(dir, "/", source)) != content { abort(source); }
        }
    }
    for version in ["STABLE", "BETA", "ALPHA", "POE2", "1"] {
        let dir = s.folder();
        let config = str("[Config]\nversion = ", version, "\n");
        s.setup("old.conf", config); s.install(path, table);
        let out, err = s.run(str("--config|old.conf|", export_cmd));
        if !s.emit { rows(out); if load(str(dir, "/old.conf")) != config { abort(version); } }
    }
    for lang in ["Frnech", ""] {
        let dir = s.folder();
        s.setup("items.json", "previous export"); s.install(path, table);
        s.failure(str(export_cmd, "|--language|", lang, "|--quiet|-o|items.json"), 1, "Invalid language");
        if !s.emit && load(str(dir, "/items.json")) != "previous export" { abort(dir); }
    }
    for extra in ["", "|-o|candidate.json"] {
        let dir = s.folder();
        s.install("Data/Balance/ItemClasses.datc64", "\0\0\0\0\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb");
        s.setup("existing.json", "previous export");
        s.failure(str("table|export|ItemClasses|Stats|--data-dir|.", extra), 1, "Stats");
        if !s.emit {
            if load(str(dir, "/existing.json")) != "previous export" { abort(dir); }
            absent(str(dir, "/candidate.json")); lacks(entries(dir), ".part");
        }
    }
    let client = str(s.folder(), "/client");
    s.install(path, table);
    let french = str("table|export|ItemClasses|--game|1|--data-dir|", client, "|--language|French");
    let before, messages = s.run(french);
    if !s.emit { rows(before); }
    for relative in ["Data/French/ItemClasses.dat", "Data/French/ItemClasses.dat64", "Data/French/ItemClasses.datc64", "Data/French/ItemClasses.dat/nested.json", "Data/French", "manifest.json", "Content.ggpk", "Bundles2/_.index.bin"] {
        let dir = s.folder();
        s.install(path, table);
        s.setup(".link", "soft:client\n");
        s.failure(str(export_cmd, "|--language|French|-o|alias/Data/../", relative), 1, "shadow game data");
        let folder = str(dir, "/client");
        let after, err = s.run(str("table|export|ItemClasses|--game|1|--data-dir|", folder, "|--language|French"));
        if !s.emit {
            absent(str(folder, "/", relative)); absent(str(folder, "/Data/French"));
            if before != after { abort(relative); }
        }
    }
    let saved, log = s.run(str(french, "|-o|", client, "/Data/French/ItemClasses.json"));
    let again, info = s.run(french);
    if !s.emit && (saved.len != 0 || before != again || load(str(client, "/Data/French/ItemClasses.json")) != again) { abort(client); }
    {
        let found, note = s.run("table|find|ItemClasses|--game|1");
        let compact = str("table|export|ItemClasses.dat|--game|1|--data-dir|", client, "|--language|English|--compact");
        let printed, msg = s.run(compact);
        let dest = str(s.folder(), "/fresh table.json");
        let out, err = s.run(str(compact, "|-o|", dest));
        if !s.emit {
            has(found, "ItemClasses.dat\n"); rows(printed);
            if out.len > 0 || load(dest) != printed { abort(dest); }
        }
    }
}

fn unique_files(s: Suite&) {
    for other in ["Agnar", "Andvarius"] {
        let cmd = str("unique|export|--format|lua|Widowhail|", other);
        s.failure(cmd, 1, "--output-dir DIR");
        let dest = str(s.folder(), "/modules");
        let out, err = s.run(str(cmd, "|--output-dir|", dest));
        s.run(str(cmd, "|--output-dir|", dest), 1);
        if !s.emit {
            let names = entries(dest);
            let files = words(names);
            if out.len > 0 || files.len != 2 || files[0] != str("unique_", other, ".lua") || files[1] != "unique_Widowhail.lua" { abort(dest); }
            if !starts_with(load(str(dest, "/unique_Widowhail.lua")), "return {\n    [\"rarity_id\"]") { abort(dest); }
        }
    }
    for name in ["--help", "-o", "-"] {
        let source = str(s.folder(), "/data.json");
        s.setup("data.json", snapshot(name));
        let found, err = s.run(str("unique|find|--unique-snapshot|", source, "|--|", name));
        let out, msg = s.run(str("unique|export|--unique-snapshot|", source, "|--|", name));
        if !s.emit {
            if found != str(name, "\n") { abort(found); }
            has(out, str("|name = ", name, "\n"));
        }
    }
    {
        let source = str(s.folder(), "/snapshot.json");
        s.setup("snapshot.json", snapshot("Current", "{\"Former\":\"Current\"}"));
        let option = str("|--unique-snapshot|", source);
        let found, err = s.run(str("unique|find|FORM", option));
        let page, msg = s.run(str("unique|export|former|Current|CURRENT", option));
        let all, ignored = s.run(str("unique|export|--all", option));
        if !s.emit {
            if found != "Current\n" || page != all || split(page, "{{Item").len != 2 { abort(page); }
            has(page, "|name = Current"); lacks(page, "Former");
        }
    }
    {
        let source = str(s.folder(), "/source.json");
        s.setup("source.json", """{"uniques":[{"name":"Test","base_item":"Bow","class_id":"Bow","review_note":"Épreuve\nReview B\r\u001b[2J"},{"name":"Other","base_item":"Bow","class_id":"Bow"}]}""");
        let options = str("|--unique-snapshot|", source, "|--quiet");
        let out, err = s.run(str("unique|export|--all", options));
        let dest = str(s.folder(), "/drafts");
        let saved, note = s.run(str("unique|export|Test|--output-dir|drafts", options));
        if !s.emit {
            if split(out, "{{Item").len != 3 || split(trim(err), '\n').len != 1 { abort(err); }
            lacks(out, "Épreuve"); has(err, "Test"); has(err, "Épreuve\\nReview B\\r\\x1b[2J");
            has(note, "Épreuve");
            let files = entries(dest);
            let name = trim(files);
            if find(name, "\n") >= 0 || !ends_with(name, " - review.txt") { abort(name); }
            lacks(load(str(dest, "/", name)), "Épreuve");
        }
    }
    {
        let source = str(s.folder(), "/snapshot.json");
        s.setup("snapshot.json", snapshot("Custom Bow"));
        let option = str("|--unique-snapshot|", source);
        let found, note = s.run(str("unique|find", option));
        let exported, err = s.run(str("unique|export|Custom Bow", option));
        if !s.emit { if found != "Custom Bow\n" { abort(found); } has(exported, "Custom Bow"); }
    }
}

fn persistence(s: Suite&, repo: u8[:]) {
    s.failure("config|show|--config|.", 1, "Could not read config");
    s.failure("config|get|langauge", 2, "Did you mean 'language'?");
    let _, reason = s.run("mastery|export|--rows|0|1|--images-dir|images|--data-dir|absent", 1);
    if !s.emit { lacks(reason, "unrecognized arguments"); }
    // Use one absolute profile in several processes, each with a fresh HOME.
    let base = s.folder();
    let profile = str(base, "/profiles/local.conf");
    let first = s.index;
    for i in 5 {
        let home = str(s.root, "/", first + i, ".dir/home");
        if s.emit { if !make_dir(str(s.root, "/", first + i, ".dir")) || !make_dir(home) { abort(home); } } else if entries(home).len != 0 { abort("explicit profile modified home"); }
    }
    let config = str("--config|", profile, "|config|");
    s.install(".observe", profile);
    let shown, _ = s.run(str(config, "show"));
    let after_set = s.folder();
    s.install(".observe", profile);
    s.run(str(config, "set|language|French"));
    let after_get = s.folder();
    s.install(".observe", profile);
    let lang, _ = s.run(str(config, "get|language"));
    s.run(str(config, "unset|language"));
    let restored, err = s.run(str(config, "get|language"));
    if !s.emit {
        absent(str(base, "/.parent"));
        if load(str(after_set, "/.snapshot")) != load(str(after_get, "/.snapshot")) { abort("config get changed the saved profile"); }
        has(shown, "English [default]");
        if lang != "French\n" || restored != "English\n" || err.len != 0 { abort("profile was not restored"); }
    }
    let original = "# local profile\n[Config]\nother = keep me\n[Another]\nuser = editor\n";
    let folder = s.folder();
    let path = str(folder, "/Path of Exile, 100% #2");
    let cmd = str("--config|", folder, "/profile.conf|config|");
    s.install("profile.conf", original);
    if s.emit && !make_dir(path) { abort(path); }
    s.run(str(cmd, "set|poe2_data_dir|", path));
    let snapshot = s.folder();
    s.install(".observe", str(folder, "/profile.conf"));
    let current, _ = s.run(str(cmd, "get|poe2_data_dir"));
    s.run(str(cmd, "unset|poe2_data_dir"));
    if !s.emit {
        if trim(current) != path { abort(current); }
        if load(str(folder, "/profile.conf")) != original { abort("unset did not preserve unrelated settings"); }
        let saved = load(str(snapshot, "/.snapshot"));
        for expected in ["# local profile", "other = keep me", "[Another]\nuser = editor"] { has(saved, expected); }
    }
    let location = str(s.folder(), "/itemclasses.json");
    let prefix = str("--config|", s.folder(), "/table.conf|");
    let fixture = str(repo, "/tests/fixtures/minimal_data");
    s.run(str(prefix, "config|set|ggpk_path|", fixture));
    s.run(str(prefix, "table|export|ItemClasses.dat|--game|1|-o|", location));
    if !s.emit { rows(load(location)); }
    let opts = str("table|export|ItemClasses.dat|--game|1|--objects|--data-dir|", fixture);
    let normal, _ = s.run(opts);
    let compact, _ = s.run(str(opts, "|--compact"));
    if !s.emit {
        rows(normal); rows(compact);
        if !ends_with(compact, "\n") || find(compact, "\n") != compact.len - 1 || condensed(normal) != condensed(compact) { abort("compact JSON changed values or line count"); }
    }
}

// Compare JSON tokens without deleting spaces inside quoted field values.
fn condensed(text: u8[:]) -> u8[>..] {
    var result: u8[>..] = [];
    var quoted = false;
    var escaped = false;
    for c in text {
        if !quoted && (c == ' ' || c == '\n' || c == '\t' || c == '\r') { continue; }
        result.push(c);
        if escaped { escaped = false; }
        else if c == '\\' { escaped = true; }
        else if c == '"' { quoted = !quoted; }
    }
    return result;
}

fn local_paths(s: Suite&, repo: u8[:]) {
    let page, _ = s.run("unique|export|Widowhail");
    if !s.emit { has(page, "|name"); has(page, "Widowhail"); }
    s.install("custom.json", "{\"uniques\":[{\"name\":\"Widowhail\",\"base_item\":\"Crude Bow\",\"class_id\":\"Bow\",\"explicit_mods\":[]}]}");
    let plain, _ = s.run("unique|export|Widowhail|--unique-snapshot|custom.json");
    if !s.emit { has(plain, "|name = Widowhail"); lacks(plain, "|explicit"); lacks(plain, "|implicit"); }
    let help, err = s.run("table|export|--help");
    if !s.emit {
        var line: u8[>..] = [];
        join(line, words(help), " ");
        has(line, "Parquet requires --output-dir DIR");
        if err.len > 0 { abort(err); }
    }
    s.install(".ambient-client", "");
    s.failure("tui|table|--data-dir|missing", 1, "missing");
    for sub in ["images", "blocker/images"] {
        let dir = s.folder();
        if sub == "images" { s.install("images/.keep", ""); } else { s.install("blocker", "not a folder"); }
        let _, msg = s.run(str("item|export|Crude Bow|--game|2|--data-dir|", repo, "/tests/fixtures/minimal_data|--offline|--quiet|--images-dir|", sub), 1);
        if !s.emit {
            has(msg, "BaseItemTypes.dat64"); lacks(msg, "already exists"); lacks(msg, "A parent is not a folder");
            if sub != "images" {
                if load(str(dir, "/blocker")) != "not a folder" { abort(dir); }
                absent(str(dir, "/", sub));
            }
        }
    }
    for topic, i in ["item", "map"] {
        let flag = if i == 0 { "--class" } else { "--series" };
        s.failure(str(topic, "|export|", flag, "|A|", flag, "-id=B"), 2, str("argument ", flag, "-id: not allowed with argument ", flag));
    }
}
