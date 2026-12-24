import json;
import std;
import os;
import testing from "../../tools/vendor/goose-test/testing";
import process from "../../tools/vendor/goose-test/process";

struct Suite { test: Test&, repo: const u8[:], index: i64 = 0 }

fn project_root<T>(t: T&) -> u8[>..] {
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.fail("PYPOE_TEST_REPO is not set; run tools/goose-test ..."); }
    return repo;
}

fn folder<S>(s: S&) -> u8[>..] { return str(s.test.temp_dir(), "/", s.index, ".dir"); }

fn load<T>(t: T&, path: u8[:]) -> u8[>..] {
    var data: u8[>..] = [];
    if !read_file(path, data) { t.fail(str("cannot read file: ", path)); }
    return data;
}

fn dir_entries<T>(t: T&, dir: u8[:]) -> u8[>..] {
    var names: u8[>..] = [];
    if !list_dir(dir, names) { t.fail(str("cannot list directory: ", dir)); }
    return names;
}

fn parent_path(path: u8[:]) -> const u8[:] {
    var i = path.len;
    while i > 0 {
        i--;
        if path[i] == '/' { return path[..i]; }
    }
    return "";
}

fn setup<S>(s: S&, path: u8[:], contents: u8[:]) {
    let dir = s.folder();
    if !make_dir(dir) { s.test.fail(dir); }
    s.test.write_fixture(dir, path, contents);
}

fn install<S>(s: S&, path: u8[:], contents: u8[:]) { setup(s, path, contents); }

fn run<S>(s: S&, command: u8[:], expected: i64 = 0, input: u8[:] = "") -> u8[>..], u8[>..] {
    let dir = folder(s);
    s.index++;
    if !make_dir(dir) { s.test.fail(dir); }
    let exe = str(s.repo, "/.cache/goose/pypoe");
    var argv: (const u8[:])[>..] = [];
    argv.push(exe[..]);
    if command.len > 0 {
        for part in split(command, '|') { argv.push(part); }
    }
    var home_env: u8[>..] = [];
    var user_env: u8[>..] = [];
    var data_env: u8[>..] = [];
    let home_path = str(dir, "/home");
    if is_dir(home_path) {
        format(home_env, "HOME=", home_path);
        format(user_env, "USERPROFILE=", home_path);
        format(data_env, "APPDATA=", home_path);
    } else {
        format(home_env, "HOME=", dir);
        format(user_env, "USERPROFILE=", dir);
        format(data_env, "APPDATA=", dir);
    }
    var environment: (const u8[:])[>..] = ["LANG=C.UTF-8", home_env[..], user_env[..], data_env[..]];
    let narrow_path = str(dir, "/.narrow");
    let narrow = file_exists(narrow_path);
    if narrow { environment.push("COLUMNS=50"); }
    let encoding_path = str(dir, "/.encoding");
    var encoding_env: u8[>..] = [];
    if file_exists(encoding_path) {
        let encoding = load(s.test, encoding_path);
        format(encoding_env, "PYTHONIOENCODING=ascii:", trim(encoding));
        environment.push(encoding_env[..]);
    }
    let ambient_path = str(dir, "/.ambient-client");
    var ambient_env: u8[>..] = [];
    if file_exists(ambient_path) {
        format(ambient_env, "PYPOE2_DATA_DIR=", dir);
        environment.push(ambient_env[..]);
    }
    let missing_path = str(dir, "/.missing-client");
    var missing_env: u8[>..] = [];
    if file_exists(missing_path) {
        format(missing_env, "PYPOE2_DATA_DIR=", dir, "/configured-missing");
        environment.push(missing_env[..]);
    }
    let link_path = str(dir, "/.link");
    let has_link = file_exists(link_path);
    var linked: u8[>..] = [];
    if has_link {
        let link = load(s.test, link_path);
        let kind, source, ok = split_once(trim(link), ':');
        if !ok || (kind != "soft" && kind != "hard") || source.len == 0 { s.test.fail(str("invalid link fixture: ", link)); }
        format(linked, dir, "/", source);
        let alias_path = str(dir, "/alias");
        var ln_argv: (const u8[:])[>..] = ["/usr/bin/ln", if kind == "soft" { "-sT" } else { "-T" }, "--"];
        ln_argv.push(linked[..]);
        ln_argv.push(alias_path[..]);
        let _, _ = s.test.expect(ln_argv[..], ProcessOptions { cwd: dir }, 0);
    }
    let out, err = s.test.expect(argv[..], ProcessOptions { input: input, cwd: dir, limit: 262144, environment: environment[..] }, expected);
    if has_link {
        let alias_path = str(dir, "/alias");
        let alias_stat, _ = s.test.expect(["/usr/bin/stat", "-Lc", "%d:%i", alias_path[..]], ProcessOptions { cwd: dir }, 0);
        let linked_stat, _ = s.test.expect(["/usr/bin/stat", "-Lc", "%d:%i", linked[..]], ProcessOptions { cwd: dir }, 0);
        s.test.equal(alias_stat, linked_stat);
    }
    let observe_path = str(dir, "/.observe");
    if file_exists(observe_path) {
        let observe_data = load(s.test, observe_path);
        let profile = trim(observe_data);
        let root = s.test.temp_dir();
        if !starts_with(profile, str(root, "/")) || find(profile, "..") >= 0 { s.test.fail(str("invalid observe path: ", profile)); }
        if file_exists(profile) {
            let snapshot = load(s.test, profile);
            let snapshot_path = str(dir, "/.snapshot");
            if !write_file(snapshot_path, snapshot) { s.test.fail(str("cannot save observe snapshot: ", snapshot_path)); }
        }
        let parent = parent_path(profile);
        if parent.len > 0 && is_dir(parent) {
            let marker = str(dir, "/.parent");
            if !write_file(marker, "") { s.test.fail(str("cannot write parent marker: ", marker)); }
        }
    }
    if narrow && expected == 0 {
        let args_exe = str(s.repo, "/.cache/goose/arguments");
        var examples_argv: (const u8[:])[>..] = [];
        examples_argv.push(args_exe[..]);
        examples_argv.push("--examples");
        let _, _ = s.test.expect(examples_argv[..], ProcessOptions { input: out, cwd: s.repo, limit: 262144 }, 0);
    }
    return out, err;
}

fn failure<S>(s: S&, command: u8[:], expected: i64, reason: u8[:]) -> u8[>..] {
    let out, err = s.run(command, expected);
    if out.len != 0 { s.test.fail(str(command, ": unexpected stdout: ", out)); }
    s.test.empty(out);
    if find(err, reason) < 0 { s.test.fail(str(command, ": expected ", reason, ", got ", err)); }
    s.test.contains(err, reason);
    s.test.excludes(err, "Traceback");
    return err;
}

fn schemas<S>(s: S&) {
    let col = column("Power", "i32");
    for vector in ["\"interval\":false|\"interval\":\"false\"", "\"array\":false|\"array\":1", "\"unique\":false|\"unique\":\"false\"", "\"type\":\"i32\"|\"type\":\"futuretype\"", "\"references\":null|\"references\":{\"table\":\"\"}", "\"files\":[]|\"files\":\".dds\"", "\"name\":\"Power\"|\"name\":9"] {
        let old, change, ok = split_once(vector, '|');
        let before, after, found = split_once(col, old);
        if !found || !ok { s.test.fail(vector); }
        s.test.truth(found && ok);
        let dir = s.folder();
        s.setup("input.json", str("{\"tables\":[{\"name\":\"Sample\",\"validFor\":1,\"columns\":[", before, change, after, "]}]}"));
        let err = s.failure("schema|generate|input.json|--game|1|-o|candidate.py", 1, "Sample.dat");
        s.test.contains(err, "column 1");
        s.test.contains(err, split(old, '"')[1]);
        s.test.absent(str(dir, "/candidate.py"));
    }
    for mask in ["true", "1.0", "\"2\"", "0", "4", "1,\"validFor\":2"] {
        let dir = s.folder();
        s.setup("schema.json", str("{\"tables\":[{\"name\":\"Sample\",\"columns\":[],\"validFor\":", mask, "}]}"));
        let cmd = if starts_with(mask, "1,") { "schema|generate|schema.json|--game|1" } else { "schema|generate|schema.json|--game|2|-o|candidate.py" };
        s.failure(cmd, 1, "validFor");
        s.test.absent(str(dir, "/candidate.py"));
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
            s.test.contains(err, reason);
            s.test.file_equal(str(dir, "/candidate.py"), "previous candidate");
        }
    }
    let original = "{\"tables\":[]}";
    let piped_dir = s.folder();
    s.setup("schema.json", original);
    let piped, stderr = s.run("schema|generate|schema.json|-o|-");
    s.setup("schema.json", original);
    let default_out, default_err = s.run("schema|generate|schema.json");
    let folder_s = s.folder();
    s.setup("schema.json", original);
    let written, msg = s.run("schema|generate|schema.json|-o|nested/schema.py");
    let conflict = s.folder();
    s.setup("schema.json", original);
    s.failure("schema|generate|schema.json|-o|schema.json", 1, "separate from the schema source");
    s.test.contains(piped, "Specification(");
    s.test.absent(str(piped_dir, "/-"));
    let nested = load(s.test, str(folder_s, "/nested/schema.py"));
    let conflict_data = load(s.test, str(conflict, "/schema.json"));
    let output_ok = piped == default_out && stderr == default_err && written.len == 0 && nested == piped && conflict_data == original;
    if !output_ok { s.test.fail("schema output"); }
    s.test.truth(output_ok);
}

fn column(name: u8[:], kind: u8[:], interval: bool = false) -> u8[>..] {
    return str("{\"name\":\"", name, "\",\"type\":\"", kind, "\",\"interval\":", interval, ",\"array\":false,\"references\":null,\"unique\":false,\"file\":null,\"files\":[],\"description\":null}");
}

fn options<S>(s: S&, repo: u8[:]) {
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
            s.test.contains(err, "non-blank");
            s.test.absent(str(dir, "/draft"));
        }
    }
    for flag in ["--objects", "--compact", "--virtual-fields", "--record-length", "--ascii"] {
        let dir = s.folder();
        s.failure(str("table|export|ItemClasses.dat|--game|1|--data-dir|", repo, "/tests/fixtures/minimal_data|--format|parquet|", flag, "|--output-dir|tables"), 2, "JSON output options cannot be used with Parquet");
        s.test.absent(str(dir, "/tables"));
    }
    for selection, i in ["--series-id|Unknown", "--series|Mirage", "--series-id|", "--all-series", "Beach Map", "--all"] {
        let dir = s.folder();
        s.setup("map_series.lua", "existing draft");
        s.failure(str("map|export|--kind|series|--patch|", trim(embed_file("../data/default-build")), "|--quiet|", selection, "|-o|map_series.lua"), 2, if i < 4 { "--kind series" } else { "map items" });
        s.test.file_equal(str(dir, "/map_series.lua"), "existing draft");
    }
}

fn profiles<S>(s: S&) {
    for command in ["help", "help|tui", "help|tui|table", "help|build", "help|build|download", "help|gem", "help|wiki", "help|wiki|compare"] {
        s.setup(".narrow", "");
        let out, err = s.run(command);
        if err.len != 0 { s.test.fail(str(command, ": ", err)); }
        s.test.empty(err);
    }
    let home = s.folder();
    let version, msg = s.run("--version");
    s.test.equal(version, str("PyPoE ", trim(embed_file("../data/pypoe-version")), "\n"));
    s.test.empty(msg);
    s.test.equal(dir_entries(s.test, home).len, 0);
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
                if corrupt == 1 { s.setup(".PyPoE/exporter.conf", broken); }
                var cmd = str(path);
                if path.len == 0 { format(cmd, if flag == 1 { "--help" } else { "help" }); }
                else if flag == 1 { cmd.append("|--help"); }
                else { cmd = str("help|", path); }
                let out, err = s.run(cmd);
                let valid = starts_with(out, usage[i]) && err.len == 0;
                if !valid { s.test.fail(cmd); }
                s.test.truth(valid);
                if flag == 0 { expected.append(out); }
                else { s.test.equal(out, expected); }
                if corrupt == 0 { s.test.equal(dir_entries(s.test, dir).len, 0); }
                else {
                    s.test.file_equal(config, broken);
                    s.test.equal(trim(dir_entries(s.test, profile)), "exporter.conf");
                }
            }
        }
    }
    {
        let config = str(s.folder(), "/bad.conf");
        s.setup("bad.conf", broken);
        let out, err = s.run(str("--config|", config, "|table|export|--help"));
        let error = s.failure(str("--config|", config, "|config|show"), 1, "Could not read config");
        let valid = starts_with(out, "Usage: pypoe table export") && err.len == 0;
        if !valid { s.test.fail(config); }
        s.test.truth(valid);
        s.test.file_equal(config, broken);
        s.test.contains(error, config);
        s.test.contains(error, "--config PATH");
    }
    for cmd in ["item|find|Bow", "gem|find|Ice", "item|export|Crude Bow", "gem|export|Ice Nova", "gem|inspect|Ice Nova", "gem|check", "gem|package|--output-dir|package|Ice Nova"] {
        let dir = s.folder();
        s.setup(".missing-client", "");
        s.failure(cmd, 1, str(dir, "/configured-missing"));
        s.test.absent(str(dir, "/package"));
    }
    for cmd, i in ["table|export|ItemClasses|-o|.", "unique|export|--all|--unique-snapshot|missing.json|--output-dir|existing", "gem|package|Ice Nova|--output-dir|existing", "wiki|compare|--live|--page|Short Bow|--state-dir|existing", "site|export|--output-dir|-", "batch|export|--output-dir|-"] {
        let hints = ["output file", "expected a directory, found a file", "expected a directory", "expected a directory", "not stdout", "not stdout"];
        let dir = s.folder();
        s.setup(".missing-client", "");
        s.setup("existing", "unchanged");
        s.failure(cmd, if i == 0 { 1 } else { 2 }, hints[i]);
        s.test.file_equal(str(dir, "/existing"), "unchanged");
        s.test.absent(str(dir, "/-"));
    }
}

fn uniques<S>(s: S&) {
    for vector in ["explicit_mods|\"wrong\"", "implicit_mods|[123]", "flavour_text|[]", "drop_info|{}", "is_corrupted|\"false\"", "jewel_limit|true", "jewel_limit|0", "jewel_limit|null", "review_note|[]"] {
        let key, value, ok = split_once(vector, '|');
        let dir = s.folder();
        s.setup("custom.json", str("{\"uniques\":[{\"name\":\"Widowhail\",\"base_item\":\"Crude Bow\",\"class_id\":\"Bow\",\"", key, "\":", value, "}]}"));
        s.failure("unique|export|Widowhail|--unique-snapshot|custom.json|-o|draft.txt", 1, key);
        s.test.absent(str(dir, "/draft.txt"));
    }
    s.setup("bad.conf", "[Config");
    let found, warnings = s.run("--config|bad.conf|unique|find|hail");
    let printed, messages = s.run("unique|export|Widowhail");
    let piped, stderr = s.run("unique|export|-o|-|Widowhail");
    let path = str(s.folder(), "/my drafts/Widowhail.wiki");
    let written, note = s.run(str("unique|export|Widowhail|-o|", path));
    let quiet, log = s.run("unique|export|Widowhail|-o|quiet.wiki|--quiet");
    s.failure(str("unique|export|No Such Unique|-o|", path, "|--quiet"), 1, "No matching export");
    s.test.equal(found, "Spinehail\nWidowhail\n");
    s.test.empty(warnings);
    s.test.empty(messages);
    s.test.starts_with(printed, "{{Item\n");
    s.test.equal(piped, printed);
    s.test.empty(written);
    s.test.file_equal(path, printed);
    s.test.empty(quiet);
    s.test.empty(log);
    s.test.contains(note, path);
    s.test.contains(printed, "Widowhail");
    s.test.contains(printed, "|base_item = Crude Bow");
    {
        let out, err = s.run("unique|find|no-such-item-999");
        s.test.empty(out);
        s.test.empty(err);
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
        s.test.empty(err);
        s.test.file_equal(str(dir, "/old.wiki"), "unchanged");
        s.test.contains(out, "Widowhail\n");
        s.test.contains(hint, "pypoe unique find");
    }
    {
        let names, err = s.run("unique|find|agnar");
        let page, ignored = s.run("unique|export|Agnar");
        var count = 0;
        for line in split(names, '\n') { if line == "Agnar" { count++; } }
        s.test.equal(count, 1);
        var normal: u8[>..] = [];
        for word in words(page) { format(normal, word, " "); }
        for part in ["|name = Agnar", "|base_item = Vampiric Longsword", "|class_id = Two Hand Sword", "Fangs of Agnar", "|explicit6_text ="] { s.test.contains(normal, part); }
    }
}

fn rows<T>(t: T&, text: u8[:]) {
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    guard root else { t.fail(err); return; }
    let filename, named = json::as_string(json::member(root.first, "filename"));
    t.truth(named, "missing table name");
    t.equal(filename, "ItemClasses.dat", "wrong table");
    match root.val { Arr tables => { t.equal(tables.count, 1, "expected only ItemClasses"); }, _ => { t.fail("not a table list"); }, }
    let data .= t.require_some(json::member(root.first, "data"), "missing table data");
    match data.val {
        Arr a => { t.equal(a.count, 105, "expected 105 item classes"); },
        _ => { t.fail("expected array"); },
    }
}

fn protect_files<S>(s: S&, repo: u8[:]) {
    let bundled = "pypoe/resources/poe2/poe2db_uniques.json";
    let original = load(s.test, str(repo, "/", bundled));
    for source in [bundled, "source.json"] {
        for alias in ["same", "soft", "hard"] {
            let dir = s.folder();
            s.install(source, original);
            if alias != "same" { s.setup(".link", str(alias, ":", source, "\n")); }
            let target = if alias == "same" { source } else { "alias" };
            let custom = if source == bundled { "" } else { "|--unique-snapshot|source.json" };
            s.failure(str("unique|export|Widowhail", custom, "|-o|", target), 1, "separate from the unique snapshot");
            s.test.file_equal(str(dir, "/", source), original);
        }
    }
    {
        let dir = s.folder();
        s.setup("snapshot.json", original);
        s.failure("unique|export|Unknown|--unique-snapshot|snapshot.json|-o|snapshot.json", 1, "separate from the unique snapshot");
        s.test.file_equal(str(dir, "/snapshot.json"), original);
    }
    let path = "client/Data/ItemClasses.datc64";
    let table = load(s.test, str(repo, "/tests/fixtures/minimal_data/Data/ItemClasses.datc64"));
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
            s.test.file_equal(str(dir, "/", source), content);
        }
    }
    for version in ["STABLE", "BETA", "ALPHA", "POE2", "1"] {
        let dir = s.folder();
        let config = str("[Config]\nversion = ", version, "\n");
        s.setup("old.conf", config);
        s.install(path, table);
        let out, err = s.run(str("--config|old.conf|", export_cmd));
        rows(s.test, out);
        s.test.file_equal(str(dir, "/old.conf"), config);
    }
    for lang in ["Frnech", ""] {
        let dir = s.folder();
        s.setup("items.json", "previous export");
        s.install(path, table);
        s.failure(str(export_cmd, "|--language|", lang, "|--quiet|-o|items.json"), 1, "Invalid language");
        s.test.file_equal(str(dir, "/items.json"), "previous export");
    }
    for extra in ["", "|-o|candidate.json"] {
        let dir = s.folder();
        s.install("Data/Balance/ItemClasses.datc64", "\0\0\0\0\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb");
        s.setup("existing.json", "previous export");
        s.failure(str("table|export|ItemClasses|Stats|--data-dir|.", extra), 1, "Stats");
        s.test.file_equal(str(dir, "/existing.json"), "previous export");
        s.test.absent(str(dir, "/candidate.json"));
        s.test.excludes(dir_entries(s.test, dir), ".part");
    }
    let client = str(s.folder(), "/client");
    s.install(path, table);
    let french = str("table|export|ItemClasses|--game|1|--data-dir|", client, "|--language|French");
    let before, messages = s.run(french);
    rows(s.test, before);
    for relative in ["Data/French/ItemClasses.dat", "Data/French/ItemClasses.dat64", "Data/French/ItemClasses.datc64", "Data/French/ItemClasses.dat/nested.json", "Data/French", "manifest.json", "Content.ggpk", "Bundles2/_.index.bin"] {
        let dir = s.folder();
        s.install(path, table);
        s.setup(".link", "soft:client\n");
        s.failure(str(export_cmd, "|--language|French|-o|alias/Data/../", relative), 1, "shadow game data");
        let folder_c = str(dir, "/client");
        let after, err = s.run(str("table|export|ItemClasses|--game|1|--data-dir|", folder_c, "|--language|French"));
        s.test.absent(str(folder_c, "/", relative));
        s.test.absent(str(folder_c, "/Data/French"));
        s.test.equal(after, before);
    }
    let saved, log = s.run(str(french, "|-o|", client, "/Data/French/ItemClasses.json"));
    let again, info = s.run(french);
    s.test.empty(saved);
    s.test.equal(again, before);
    s.test.file_equal(str(client, "/Data/French/ItemClasses.json"), again);
    {
        let found, note = s.run("table|find|ItemClasses|--game|1");
        let compact = str("table|export|ItemClasses.dat|--game|1|--data-dir|", client, "|--language|English|--compact");
        let printed, msg = s.run(compact);
        let dest = str(s.folder(), "/fresh table.json");
        let out, err = s.run(str(compact, "|-o|", dest));
        s.test.contains(found, "ItemClasses.dat\n");
        rows(s.test, printed);
        s.test.empty(out);
        s.test.file_equal(dest, printed);
    }
}

fn unique_files<S>(s: S&) {
    for other in ["Agnar", "Andvarius"] {
        let cmd = str("unique|export|--format|lua|Widowhail|", other);
        s.failure(cmd, 1, "--output-dir DIR");
        let dest = str(s.folder(), "/modules");
        let out, err = s.run(str(cmd, "|--output-dir|", dest));
        s.run(str(cmd, "|--output-dir|", dest), 1);
        let names = dir_entries(s.test, dest);
        let files = words(names);
        s.test.empty(out);
        s.test.equal(files.len, 2);
        s.test.equal(files[0], str("unique_", other, ".lua"));
        s.test.equal(files[1], "unique_Widowhail.lua");
        s.test.starts_with(load(s.test, str(dest, "/unique_Widowhail.lua")), "return {\n    [\"rarity_id\"]");
    }
    for name in ["--help", "-o", "-"] {
        let source = str(s.folder(), "/data.json");
        s.setup("data.json", snapshot(name));
        let found, err = s.run(str("unique|find|--unique-snapshot|", source, "|--|", name));
        let out, msg = s.run(str("unique|export|--unique-snapshot|", source, "|--|", name));
        s.test.equal(found, str(name, "\n"));
        s.test.contains(out, str("|name = ", name, "\n"));
    }
    {
        let source = str(s.folder(), "/snapshot.json");
        s.setup("snapshot.json", snapshot("Current", "{\"Former\":\"Current\"}"));
        let option = str("|--unique-snapshot|", source);
        let found, err = s.run(str("unique|find|FORM", option));
        let page, msg = s.run(str("unique|export|former|Current|CURRENT", option));
        let all, ignored = s.run(str("unique|export|--all", option));
        let shape = found == "Current\n" && page == all && split(page, "{{Item").len == 2;
        if !shape { s.test.fail(page); }
        s.test.truth(shape);
        s.test.contains(page, "|name = Current");
        s.test.excludes(page, "Former");
    }
    {
        let source = str(s.folder(), "/source.json");
        s.setup("source.json", "{\"uniques\":[{\"name\":\"Test\",\"base_item\":\"Bow\",\"class_id\":\"Bow\",\"review_note\":\"Épreuve\\nReview B\\r\\u001b[2J\"},{\"name\":\"Other\",\"base_item\":\"Bow\",\"class_id\":\"Bow\"}]}");
        let options = str("|--unique-snapshot|", source, "|--quiet");
        let out, err = s.run(str("unique|export|--all", options));
        let dest = str(s.folder(), "/drafts");
        let saved, note = s.run(str("unique|export|Test|--output-dir|drafts", options));
        let shape = split(out, "{{Item").len == 3 && split(trim(err), '\n').len == 1;
        if !shape { s.test.fail(err); }
        s.test.truth(shape);
        s.test.excludes(out, "Épreuve");
        s.test.contains(err, "Test");
        s.test.contains(err, "Épreuve\\nReview B\\r\\x1b[2J");
        s.test.contains(note, "Épreuve");
        let files = dir_entries(s.test, dest);
        let name = trim(files);
        let good_name = find(name, "\n") < 0 && ends_with(name, " - review.txt");
        if !good_name { s.test.fail(name); }
        s.test.truth(good_name);
        s.test.excludes(load(s.test, str(dest, "/", name)), "Épreuve");
    }
    {
        let source = str(s.folder(), "/snapshot.json");
        s.setup("snapshot.json", snapshot("Custom Bow"));
        let option = str("|--unique-snapshot|", source);
        let found, note = s.run(str("unique|find", option));
        let exported, err = s.run(str("unique|export|Custom Bow", option));
        s.test.equal(found, "Custom Bow\n");
        s.test.contains(exported, "Custom Bow");
    }
}

fn persistence<S>(s: S&, repo: u8[:]) {
    s.failure("config|show|--config|.", 1, "Could not read config");
    s.failure("config|get|langauge", 2, "Did you mean 'language'?");
    let _, reason = s.run("mastery|export|--rows|0|1|--images-dir|images|--data-dir|absent", 1);
    s.test.excludes(reason, "unrecognized arguments");
    // Use one absolute profile in several processes, each with a fresh HOME.
    let base = s.folder();
    let profile = str(base, "/profiles/local.conf");
    let first = s.index;
    for i in 5 {
        let root = s.test.temp_dir();
        let home_parent = str(root, "/", first + i, ".dir");
        let home = str(home_parent, "/home");
        if !make_dir(home_parent) || !make_dir(home) { s.test.fail(home); }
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
    s.test.absent(str(base, "/.parent"));
    s.test.file_equal(str(after_set, "/.snapshot"), load(s.test, str(after_get, "/.snapshot")));
    s.test.contains(shown, "English [default]");
    s.test.equal(lang, "French\n");
    s.test.equal(restored, "English\n");
    s.test.empty(err);
    for i in 5 {
        let root = s.test.temp_dir();
        let home = str(root, "/", first + i, ".dir/home");
        s.test.equal(dir_entries(s.test, home).len, 0);
    }
    let original = "# local profile\n[Config]\nother = keep me\n[Another]\nuser = editor\n";
    let folder_s = s.folder();
    let path = str(folder_s, "/Path of Exile, 100% #2");
    let cmd = str("--config|", folder_s, "/profile.conf|config|");
    s.install("profile.conf", original);
    if !make_dir(path) { s.test.fail(path); }
    s.run(str(cmd, "set|poe2_data_dir|", path));
    let snapshot_dir = s.folder();
    s.install(".observe", str(folder_s, "/profile.conf"));
    let current, _ = s.run(str(cmd, "get|poe2_data_dir"));
    s.run(str(cmd, "unset|poe2_data_dir"));
    s.test.equal(trim(current), path);
    s.test.file_equal(str(folder_s, "/profile.conf"), original);
    let saved = load(s.test, str(snapshot_dir, "/.snapshot"));
    for expected in ["# local profile", "other = keep me", "[Another]\nuser = editor"] { s.test.contains(saved, expected); }
    let location = str(s.folder(), "/itemclasses.json");
    let prefix = str("--config|", s.folder(), "/table.conf|");
    let fixture = str(repo, "/tests/fixtures/minimal_data");
    s.run(str(prefix, "config|set|ggpk_path|", fixture));
    s.run(str(prefix, "table|export|ItemClasses.dat|--game|1|-o|", location));
    rows(s.test, load(s.test, location));
    let opts = str("table|export|ItemClasses.dat|--game|1|--objects|--data-dir|", fixture);
    let normal, _ = s.run(opts);
    let compact, _ = s.run(str(opts, "|--compact"));
    rows(s.test, normal);
    rows(s.test, compact);
    let compact_ok = ends_with(compact, "\n") && find(compact, "\n") == compact.len - 1 && condensed(normal) == condensed(compact);
    if !compact_ok { s.test.fail("compact JSON changed values or line count"); }
    s.test.truth(compact_ok);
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

fn local_paths<S>(s: S&, repo: u8[:]) {
    let page, _ = s.run("unique|export|Widowhail");
    s.test.contains(page, "|name");
    s.test.contains(page, "Widowhail");
    s.install("custom.json", "{\"uniques\":[{\"name\":\"Widowhail\",\"base_item\":\"Crude Bow\",\"class_id\":\"Bow\",\"explicit_mods\":[]}]}");
    let plain, _ = s.run("unique|export|Widowhail|--unique-snapshot|custom.json");
    s.test.contains(plain, "|name = Widowhail");
    s.test.excludes(plain, "|explicit");
    s.test.excludes(plain, "|implicit");
    let help, err = s.run("table|export|--help");
    var line: u8[>..] = [];
    join(line, words(help), " ");
    s.test.contains(line, "Parquet requires --output-dir DIR");
    s.test.empty(err);
    s.install(".ambient-client", "");
    s.failure("tui|table|--data-dir|missing", 1, "missing");
    for sub in ["images", "blocker/images"] {
        let dir = s.folder();
        if sub == "images" { s.install("images/.keep", ""); }
        else { s.install("blocker", "not a folder"); }
        let _, msg = s.run(str("item|export|Crude Bow|--game|2|--data-dir|", repo, "/tests/fixtures/minimal_data|--offline|--quiet|--images-dir|", sub), 1);
        s.test.contains(msg, "BaseItemTypes.dat64");
        s.test.excludes(msg, "already exists");
        s.test.excludes(msg, "A parent is not a folder");
        if sub != "images" {
            s.test.file_equal(str(dir, "/blocker"), "not a folder");
            s.test.absent(str(dir, "/", sub));
        }
    }
    for topic, i in ["item", "map"] {
        let flag = if i == 0 { "--class" } else { "--series" };
        s.failure(str(topic, "|export|", flag, "|A|", flag, "-id=B"), 2, str("argument ", flag, "-id: not allowed with argument ", flag));
    }
}

fn snapshot(names: u8[:], aliases: u8[:] = "{}") -> u8[>..] {
    var data = str("{\"uniques\":[");
    for name, i in split(names, '|') {
        if i > 0 { data.push(','); }
        format(data, "{\"name\":\"", name, "\",\"base_item\":\"Crude Bow\",\"class_id\":\"Bow\"}");
    }
    format(data, "],\"aliases\":", aliases, "}");
    return data;
}

fn test_schemas(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    schemas(s);
}
fn test_options(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    options(s, repo);
}
fn test_profiles(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    profiles(s);
}
fn test_persistence(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    persistence(s, repo);
}
fn test_local_paths(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    local_paths(s, repo);
}
fn test_uniques(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    uniques(s);
}
fn test_unique_files(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    unique_files(s);
}
fn test_protect_files(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    protect_files(s, repo);
}

fn test_find_and_exact_export(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    s.setup("names.json", snapshot("Bleed I|Bleed II|Bleeding Concoction|Old Mjölner|Mjölner|Ice Nova|Fire Nova|New|Old Name II", "{\"Old Name\":\"New\",\"Old Names\":\"New\"}"));
    let option = str("|--unique-snapshot|", s.folder(), "/names.json");
    let expected = ["Bleed I\nBleeding Concoction\n", "Bleed I\nBleed II\nBleeding Concoction\n", "Mjölner\nOld Mjölner\n", "Ice Nova\n", "New\nOld Name II\n"];
    for query, i in ["BleedI", "bleed-i", "  MJOLNER ", "nova ice", "old name"] {
        let out, err = s.run(str("unique|find|", query, option));
        t.equal(out, expected[i], query);
    }
    for query in ["BleedI", "Mjolner"] {
        s.failure(str("unique|export|", query, option), 1, "No matching export");
    }
}

fn test_passive_selection(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    s.failure("passive|export", 2, "Give a name");
    s.failure("passive|export|--id|x|--rows|0|1", 2, "not allowed");
    s.failure("passive|export|--alternate|--rows|2|2", 2, "START < STOP");
    s.failure("passive|export|--filter-id|x|--all", 2, "remove --all");
    s.failure("passive|export|--id|x|--game|1", 1, "PoE 2");
}
