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

fn folder(s: Suite&) -> u8[>..] { return str(s.test.temp_dir(), "/", s.index); }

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

fn setup(s: Suite&, path: u8[:], contents: u8[:]) {
    let dir = s.folder();
    if !make_dir(dir) { s.test.fail(dir); }
    s.test.write_fixture(dir, path, contents);
}

fn run(s: Suite&, command: u8[:], expected: i64 = 0, input: u8[:] = "") -> u8[>..], u8[>..] {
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
    let out, err = s.test.expect(argv[..], ProcessOptions { input: input, cwd: dir, limit: 262144, environment: environment[..] }, expected);
    return out, err;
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

fn item_pages<T>(t: T&, name: u8[:], text: u8[:]) {
    var count = 0;
    for page, i in split(text, "{{Item\n") {
        if i == 0 { continue; }
        var named_page = false;
        var cls = false;
        var skill = false;
        var base = false;
        var metadata = false;
        var closed = false;
        for line in split(page, '\n') {
            if trim(line) == "}}" { closed = true; break; }
            let key, raw, ok = split_once(line, '=');
            if !ok { continue; }
            let field = trim(key);
            let value = trim(raw);
            if field == "|name" { named_page = value.len > 0; }
            if field == "|class_id" { cls = value.len > 0; }
            if field == "|skill_id" { skill = value.len > 0; }
            if field == "|metadata_id" { metadata = starts_with(value, "Metadata/Items/"); }
            if field == "|base_item_id" {
                base = true;
                if !starts_with(value, "Metadata/Items/") { t.fail(name); }
                t.starts_with(value, "Metadata/Items/");
            }
        }
        let complete = closed && named_page && cls && (!base || skill) && (base || metadata);
        if !complete { t.fail(str("incomplete item: ", name)); }
        t.truth(complete);
        count++;
    }
    if count == 0 { t.fail(name); }
    t.truth(count > 0);
}

fn no_wiki<T>(t: T&, dir: u8[:]) {
    let names = dir_entries(t, dir);
    var bad = false;
    for file in split(names, '\n') {
        if ends_with(file, ".wiki") { bad = true; t.fail(file); }
    }
    t.truth(!bad);
}

fn guide(s: Suite&) {
    let custom = "start|--unique-snapshot|uniques.json";
    {
        let dir = s.folder();
        s.setup("Widowhail.wiki", "custom edits");
        let out, err = s.run("start", 0, "\n\n\n");
        let copy_path = str(dir, "/Widowhail (2).wiki");
        s.test.empty(out);
        s.test.file_equal(str(dir, "/Widowhail.wiki"), "custom edits");
        s.test.contains(load(s.test, copy_path), "|name = Widowhail");
        s.test.contains(err, copy_path);
        s.test.contains(err, "pypoe unique export Widowhail");
    }
    for query in ["Old Relic", "old re", "relic"] {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("New Relic", "{\"Old Relic\":\"New Relic\"}"));
        let out, err = s.run(custom, 0, str("1\n", query, "\n\n"));
        s.test.contains(err, "Selected New Relic");
        s.test.excludes(err, "Pick a number");
        s.test.excludes(err, "Search again");
        let prefix, hint, ok = split_once(err, "Print this draft again with ");
        if !ok { s.test.fail(err); }
        s.test.truth(ok);
        s.test.contains(hint, "New Relic");
        s.test.contains(load(s.test, str(dir, "/New Relic.wiki")), "|name = New Relic");
        let names = dir_entries(s.test, dir);
        var extra = false;
        for file in split(names, '\n') {
            if ends_with(file, ".wiki") && file != "New Relic.wiki" { extra = true; s.test.fail(file); }
        }
        s.test.truth(!extra);
    }
    {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("First|Second", "{\"Old A\":\"First\",\"Old B\":\"First\",\"Old C\":\"Second\"}"));
        let out, err = s.run(custom, 0, "1\nold\n2\n-\n");
        s.test.contains(err, "  1  First\n  2  Second\n");
        s.test.contains(out, "|name = Second");
        no_wiki(s.test, dir);
    }
    {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("Against the Darkness|Belly of the Beast|Widowhail"));
        s.setup("notes.txt", "do not replace");
        let out, err = s.run(custom, 0, "bad\n1\nwidwhail\nthe\n2\nnotes.txt\n\"my drafts/result.wiki\"\n");
        s.test.contains(err, "Did you mean Widowhail?");
        s.test.contains(err, "already exists");
        s.test.file_equal(str(dir, "/notes.txt"), "do not replace");
        s.test.contains(load(s.test, str(dir, "/my drafts/result.wiki")), "|name = Belly of the Beast");
    }
    for input in ["", "q\n", "1\nq\n", "1\nWidowhail\n", "1\nWidowhail\nq\n"] {
        let dir = s.folder();
        let out, err = s.run("start", 0, input);
        if out.len > 0 { s.test.fail(out); }
        s.test.empty(out);
        s.test.contains(err, "Cancelled");
        no_wiki(s.test, dir);
    }
    {
        let dir = s.folder();
        let out, err = s.run("start", 0, "3\n\n1\nWidowhail\n-\n");
        s.test.contains(err, embed_file("../data/default-build"));
        s.test.contains(err, "Download skipped");
        s.test.contains(out, "Widowhail");
        let clean = starts_with(out, "{{Item\n") && !is_dir(str(dir, "/.cache"));
        if !clean { s.test.fail(dir); }
        s.test.truth(clean);
    }
    {
        s.setup(".cache/pypoe2/1.2/Bundles2/_.index.bin", "index");
        s.setup(".cache/pypoe2/1.2/manifest.json", "{\"patch\":\"1.2\",\"files\":{},\"tables\":{},\"partial\":true}");
        let out, err = s.run("start|--patch|1.2", 0, "3\nn\nq\n");
        s.test.contains(err, "Download skipped");
        s.test.empty(out);
    }
    for ambiguous in 2 {
        let dir = s.folder();
        s.setup("uniques.json", snapshot(if ambiguous == 1 { "Widowhail|Spinehail" } else { "Widowhail|Andvarius" }));
        let out, err = s.run(custom, 0, if ambiguous == 1 { "1\nhail\nWidowhail\n-\n" } else { "1\nhail\n-\n" });
        let prompt = (find(err, "Pick a number") >= 0) == (ambiguous == 1);
        if !prompt { s.test.fail(err); }
        s.test.truth(prompt);
        s.test.contains(out, "|name = Widowhail");
        s.test.excludes(out, "Spinehail");
        no_wiki(s.test, dir);
    }
    {
        let out, err = s.run("start|--offline", 0, "3\nq\n");
        s.test.contains(err, "disabled by --offline");
        s.test.excludes(err, "[y/N]");
    }
    for command in ["start|--data-dir|.", "gem|export|--data-dir|.|Ice Nova"] {
        let out, err = s.run(command, 1, "3\n");
        s.test.empty(out);
        s.test.contains(err, "Unknown PoE 2 build");
        s.test.contains(err, "--patch BUILD");
        s.test.excludes(err, "Download game data now");
    }
    {
        s.setup("uniques.json", snapshot("Widowhail"));
        s.setup("not-a-folder", "file");
        let out, err = s.run(str(custom, "|unique|Widowhail"), 0, "not-a-folder/draft.wiki\n-\n");
        s.test.contains(err, "A parent is not a folder");
        s.test.contains(out, "|name = Widowhail");
    }
    for back in 2 {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("Bow|Ring"));
        let out, err = s.run(str(custom, "|unique|bow"), 0, if back == 1 { "back\nRing\n-\n" } else { "-\n" });
        if back == 1 {
            s.test.contains(out, "|name = Ring");
            s.test.excludes(out, "|name = Bow");
        } else {
            s.test.contains(out, "|name = Bow");
            s.test.excludes(err, "Choose 1");
            s.test.excludes(err, "Name or part");
        }
        no_wiki(s.test, dir);
    }
    {
        s.setup("uniques.json", snapshot("Bow 1|Bow 2|Bow 3|Bow 4|Bow 5|Bow 6|Bow 7|Bow 8|Bow 9|Bow 10"));
        let out, err = s.run(str(custom, "|unique|bow"), 0, "\n4\nback\n2\n-\n");
        s.test.contains(err, "Matches 9-10 of 10");
        s.test.contains(err, "Choose 1 to 2");
        s.test.contains(out, "|name = Bow 2");
    }
    {
        let dir = s.folder();
        s.setup("my drafts/Widowhail.wiki", "manual edits");
        let out, err = s.run("start", 0, "1\nback\n1\n\n'my drafts'\n");
        s.test.empty(out);
        s.test.file_equal(str(dir, "/my drafts/Widowhail.wiki"), "manual edits");
        s.test.exists(str(dir, "/my drafts/Widowhail (2).wiki"));
    }
}

fn settings(s: Suite&) {
    for vector in ["distributor|2|STEAM", "distributor|DISTRIBUTOR.INTERNATIONAL|INTERNATIONAL", "language|french|French", "language|japanese|Japanese"] {
        let fields = split(vector, '|');
        s.setup("profile.conf", str("[Config]\n", fields[0], " = ", fields[1], "\n"));
        let out, err = s.run(str("--config|profile.conf|config|get|", fields[0]));
        s.test.equal(trim(out), fields[2]);
    }
    for vector in ["language|france|French", "language|bad, input|Choose from", "distributor|__class__|STEAM", "distributor|123|STEAM", "ggpk_path|missing|Folder not found", "poe2_data_dir|https://example.org|Folder not found", "theme|broken|wraeclast", "icons|broken|nerd", "artwork_bundles|broken|local", "game|3|1, 2"] {
        let fields = split(vector, '|');
        let dir = s.folder();
        let out, err = s.run(str("config|set|", fields[0], "|", fields[1], "|--config|profile.conf"), 1);
        s.test.contains(err, fields[2]);
        s.test.absent(str(dir, "/profile.conf"));
    }
    for shell in ["bash", "zsh", "fish", "powershell"] {
        s.setup("bad.conf", "[Config");
        let out, err = s.run(str("--config|bad.conf|--completion|", shell));
        s.test.empty(err);
        for word in ["pypoe", "ascendancy", "tui", "unique", "parquet", "package", "verify", "--wiki-snapshot", "poe2_data_dir", "--patch"] { s.test.contains(out, word); }
        s.test.excludes(out, "bad.conf");
    }
    for vector, i in ["gem|check|--fail-on-change", "item|export|Crude Bow|--game|1|--language|French", "gem|inspect|Spark|--base-revision|123", "gem|inspect|Spark|--base-revision|0|--article|missing", "item|export|Crude Bow|--game|1|--patch|3.30.0.9|--data-dir|."] {
        let hints = ["requires --baseline", "PoE 2 only", "requires --article", "must be positive", "use --patch or --data-dir"];
        let out, err = s.run(str("--config|.|", vector), 2);
        s.test.empty(out);
        s.test.contains(err, hints[i]);
        s.test.excludes(err, "Could not read config");
    }
    for route in ["item|find", "gem|find", "gem|inspect|Spark", "item|export|Crude Bow", "gem|export|Spark"] {
        let dir = s.folder();
        let out, err = s.run(str(route, "|--offline|--language|English"), 1);
        let clean = out.len == 0 && !is_dir(str(dir, "/.cache"));
        if !clean { s.test.fail(route); }
        s.test.truth(clean);
        s.test.contains(err, "No local PoE 2 data found");
        for lang in ["", "Frnech"] {
            let stdout, stderr = s.run(str(route, "|--config|.|--language|", lang), 2);
            s.test.empty(stdout);
            s.test.contains(stderr, "--language");
            s.test.excludes(stderr, "Could not read config");
        }
    }
}

fn terminal(s: Suite&) {
    for vector, i in ["table", "table|--data-dir|", "table|--data-dir|folder\x1b[2J", "table|--data-dir|.|--language| \t", "table|--data-dir|.|--game|3", "table|--data-dir|.|--data-dir|other", "table|--data-dir|.|--output|file", "unique"] {
        let hints = ["--data-dir", "--data-dir", "--data-dir", "--language", "--game", "only be supplied once", "unrecognized arguments", "invalid choice"];
        let out, err = s.run(str("tui|", vector), 2);
        s.test.empty(out);
        s.test.contains(err, hints[i]);
        s.test.excludes(err, "\x1b");
    }
    // Native startup is independent of whether the optional Python TUI is installed.
    for vector, i in ["tui", "tui|table|--data-dir|.", "tui|table|--game|1|--data-dir|."] {
        let hints = ["pypoe unique find hail", "pypoe table find Item --game 2", "pypoe table find Item --game 1"];
        let out, err = s.run(vector, 1);
        s.test.empty(out);
        s.test.contains(err, hints[i]);
        s.test.contains(err, "interactive terminal");
        s.test.excludes(err, "pip install");
        s.test.excludes(err, "\x1b");
    }
}

fn audit_report(records: u8[:], counts: u8[:] = "{\"checked\":1}", language: u8[:] = "English") -> u8[>..] {
    var data = str("{\"audit_version\":2,\"build\":\"1.0.0.1\",\"language\":\"", language, "\",\"bundle_index_sha256\":\"");
    data.push_n('a', 64);
    format(data, "\",\"records\":[", records, "]");
    if counts.len > 0 { format(data, ",\"counts\":", counts); }
    data.push('}');
    return data;
}

fn baseline(s: Suite&, data: u8[:], valid: bool = false) {
    let dir = s.folder();
    s.setup("previous.json", data);
    s.setup("existing.json", "old");
    let out, err = s.run("gem|check|--offline|--baseline|previous.json|-o|existing.json", 1);
    let clean = out.len == 0 && load(s.test, str(dir, "/existing.json")) == "old";
    if !clean { s.test.fail(dir); }
    s.test.truth(clean);
    if valid {
        s.test.contains(err, "already exists");
        return;
    }
    s.test.excludes(err, "already exists");
    let mentions = find(err, "baseline") >= 0 || find(err, "Baseline") >= 0 || find(err, "duplicate") >= 0 || find(err, "Duplicate") >= 0;
    if !mentions { s.test.fail(err); }
    s.test.truth(mentions);
}

fn baselines(s: Suite&) {
    let record = "{\"name\":\"Gem\",\"id\":\"Metadata/Example\",\"variant\":\"Example\",\"effect\":\"SharedEffect\",\"game_class\":\"Active Skill Gem\",\"fields\":{\"name\":\"Gem\",\"class_id\":\"Active Skill Gem\",\"metadata_id\":\"Metadata/Example\",\"skill_id\":\"SharedEffect\",\"gem_effect_id\":\"Example\",\"gem_format\":\"1\",\"gem_levels[2].cost_amounts\":\"0\"},\"status\":\"checked\",\"findings\":[]}";
    s.baseline(audit_report(record), true);
    s.baseline(audit_report(record, "{\"checked\":1,\"review\":0,\"error\":0,\"internal\":0}"), true);
    s.baseline(audit_report("", "{}"));
    s.baseline(audit_report(str(record, ",", record), "{\"checked\":2}"));
    for counts in ["{\"review\":1}", "{\"checked\":true}", "[\"checked\"]", ""] { s.baseline(audit_report(record, counts)); }
    s.baseline(audit_report(record, "{\"checked\":1}", "French"));
    s.baseline("{\"audit_version\":1}");
    // Change the record identity without changing the projected fields. Keep
    // counts consistent so a counts-only check cannot pass the review cases.
    for vector in [
        "\"id\":\"Metadata/Example\"|\"id\":\"Metadata/Other\"",
        "\"effect\":\"SharedEffect\"|\"effect\":\"Different\"",
        "\"variant\":\"Example\"|\"variant\":null",
        "\"name\":\"Gem\"|\"name\":\"Changed\"",
        "\"game_class\":\"Active Skill Gem\"|\"game_class\":\"UncutSkillGemStackable\"",
        "\"checked\"|\"review\"",
        "\"checked\"|\"error\"",
        "\"findings\":[]|\"internal_reason\":\"Playtest\",\"findings\":[]",
        "[]|[{\"severity\":\"error\",\"check\":\"wrong_identity\"}]",
        "[]|[{\"severity\":\"review\",\"check\":\"no_description\"}]",
        "\"checked\",\"findings\":[]|\"review\",\"findings\":[{\"severity\":\"review\"}]",
        "\"checked\",\"findings\":[]|\"review\",\"findings\":[\"unknown\"]",
    ] {
        let old, change, ok = split_once(vector, '|');
        let before, after, found = split_once(record, old);
        if !found || !ok { s.test.fail(vector); }
        s.test.truth(found && ok);
        let status = if starts_with(change, "\"review\"") { "review" } else if change == "\"error\"" { "error" } else { "checked" };
        s.baseline(audit_report(str(before, change, after), str("{\"", status, "\":1}")));
    }
}

fn split_exports(s: Suite&) {
    let original = snapshot("First|Last:One");
    for fmt in ["wikitext", "lua"] {
        let suffix = if fmt == "lua" { "lua" } else { "txt" };
        for conflict in ["snapshot", "directory", "none"] {
            let root = s.folder();
            let dest = str(root, "/drafts");
            let first = str(dest, "/unique_First.", suffix);
            let last = str(dest, "/unique_Last_One.", suffix);
            let input = str(root, "/input.json");
            let file = if conflict == "snapshot" { last[..] } else { input[..] };
            if conflict != "none" {
                s.setup(str("drafts/unique_First.", suffix), "manual edits");
            }
            if conflict == "directory" {
                if !make_dir(last) { s.test.fail(last); }
            }
            if conflict == "snapshot" { s.setup(str("drafts/unique_Last_One.", suffix), original); }
            else { s.setup("input.json", original); }
            let out, err = s.run(str("unique|export|--all|--unique-snapshot|", file, "|--format|", fmt, "|--output-dir|", dest), if conflict == "none" { 0 } else { 1 });
            s.test.empty(out);
            s.test.file_equal(file, original);
            for dir in [root[..], dest[..]] {
                let names = dir_entries(s.test, dir);
                var parts = false;
                for name in split(names, '\n') {
                    if ends_with(name, ".part") { parts = true; s.test.fail(name); }
                }
                s.test.truth(!parts);
            }
            if conflict == "none" {
                s.test.contains(load(s.test, first), "First");
                s.test.contains(load(s.test, last), "Last:One");
            } else {
                s.test.file_equal(first, "manual edits");
                if conflict == "directory" {
                    let last_is_dir = is_dir(last);
                    if !last_is_dir { s.test.fail(last); }
                    s.test.truth(last_is_dir);
                }
                s.test.contains(err, dest);
                s.test.contains(err, "already exists");
            }
        }
    }
}

fn navigation(s: Suite&) {
    for route in ["area", "mastery", "gem"] {
        for suffix in ["|export|--help", "|--help", ""] {
            let dir = s.folder();
            let out, err = s.run(str(route, suffix));
            let prefix = str("Usage: pypoe ", route, if suffix == "|export|--help" { " export" } else { " COMMAND ..." });
            let valid = err.len == 0 && starts_with(out, prefix);
            if !valid { s.test.fail(route); }
            s.test.truth(valid);
            if route == "gem" && suffix.len == 0 {
                s.test.contains(out, trim(embed_file("../data/default-build")));
                for task in ["export", "inspect", "check"] { s.test.contains(out, str("pypoe gem ", task)); }
                s.test.equal(dir_entries(s.test, dir).len, 0);
            }
        }
    }
    for vector, i in ["config|get|langauge", "module|export|tagz", "table|fnid", "wiki|reveiw", "gem|chekc", "gem|check|--ptach"] {
        let hints = ["language", "tags", "pypoe table find", "pypoe wiki review", "pypoe gem check", "--patch"];
        let out, err = s.run(vector, 2);
        s.test.empty(out);
        s.test.contains(err, str("Did you mean '", hints[i], "'?"));
    }
    for route in ["gem|export", "gem|inspect", "table|find", "start|item"] {
        let out, err = s.run(str(route, "|Ice|Nova"), 2);
        if route != "gem|inspect" { s.test.contains(err, "Quote a name or search phrase"); }
        if starts_with(route, "gem|") { s.run(str(route, "|Ice Nova|--offline"), 1); }
    }
    for old, i in ["gem", "gem-audit", "source"] {
        let tasks = ["export", "check", "inspect"];
        let out, err = s.run(str("export|", old), 2);
        s.test.empty(out);
        s.test.contains(err, "invalid choice");
        s.run(str("gem|", tasks[i], "|--help"));
    }
    {
        let out, err = s.run("skill|export|--gem|Falling Thunder", 2);
        s.test.empty(out);
        s.test.contains(err, "use 'pypoe gem export NAME'");
    }
    {
        let out, err = s.run("wiki");
        s.test.empty(err);
        for term in ["compare", "review", "publish", "verify"] { s.test.contains(out, term); }
    }
    for cmd, i in ["wiki|review", "wiki|publish|--sha256|4444444444444444444444444444444444444444444444444444444444444444", "wiki|publish|approval.json|--sha256|ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff|--patch|1.0.0.1"] {
        let hints = ["missing RUN", "missing APPROVAL", "unrecognized arguments: --patch"];
        let out, err = s.run(cmd, 2);
        s.test.empty(out);
        s.test.contains(err, hints[i]);
    }
    {
        let path = str(s.folder(), "/options.conf");
        s.run(str("config|set|language|French|--config|", path));
        let home = s.folder();
        let out, err = s.run(str("config|get|language|--config|", path));
        let clean = out == "French\n" && err.len == 0 && file_exists(path) && dir_entries(s.test, home).len == 0;
        if !clean { s.test.fail(path); }
        s.test.truth(clean);
    }
    {
        let out, err = s.run("table|find|itemclases");
        let ignored, hint = s.run("table|export|ItemClases|--data-dir|missing", 1);
        let clean = out.len == 0 && err.len == 0;
        if !clean { s.test.fail("unknown table search"); }
        s.test.truth(clean);
        s.test.contains(hint, "Did you mean ItemClasses.dat?");
    }
    {
        let home = s.folder();
        let out, err = s.run("");
        s.test.empty(err);
        s.test.equal(dir_entries(s.test, home).len, 0);
        let intro, rest, found = split_once(out, "\nCommands:\n");
        let listing, tail, ok = split_once(rest, "\nOptions:\n");
        if !found || !ok { s.test.fail(out); }
        s.test.truth(found && ok);
        let commands = ["start", "tui", "config", "unique", "item", "gem", "table", "skill", "mod", "passive", "area", "monster", "ascendancy", "mastery", "incursion", "map", "module", "batch", "build", "schema", "wiki", "site"];
        var seen: bool[>..] = [];
        seen.push_n(false, commands.len);
        for line in split(listing, '\n') {
            if !starts_with(line, "    ") { continue; }
            let fields = words(line);
            if fields.len == 0 { s.test.fail(line); }
            let idx = find_index(commands) { it == fields[0] };
            if idx < 0 { s.test.fail(line); }
            seen[idx] = true;
        }
        let missing = any(seen) { !it };
        if missing { s.test.fail(listing); }
        s.test.truth(!missing);
    }
}

fn local_items(s: Suite&, client: u8[:]) {
    for name in [
        "Jade Amulet",
        "Monkey Paw Talisman",
        "Avian Twins Talisman",
        "Gold Ring",
        "Rustic Sash",
        "Prismatic Jewel",
        "Assassin's Mitts",
        "Soldier Boots",
        "Oiled Coat",
        "Sallet",
        "Steel Kite Shield",
        "Sharktooth Arrow Quiver",
        "Gemini Claw",
        "Sai",
        "Tornado Wand",
        "Gladius",
        "Vaal Rapier",
        "Vaal Hatchet",
        "Auric Mace",
        "Harbinger Bow",
        "Foul Staff",
        "Reaver Sword",
        "Vaal Axe",
        "Terror Maul",
        "Void Sceptre",
        "Fishing Rod",
        "Vortex",
        "Summon Stone Golem",
        "Vaal Haste",
        "Eviscerate",
        "Lightning Trap",
        "Pyroclast Mine",
        "Chance to Poison Support",
        "Cast On Critical Strike Support",
        "Trap Support",
        "Vaal Orb",
        "The Void",
        "Colossal Life Flask",
        "Diamond Flask",
        "Silver Flask",
        "Jade Flask",
        "Mortal Grief",
        "Offering to the Goddess",
        "Golden Key",
        "Bane of the Loyal",
    ] {
        let out, err = s.run(str("--offline|item|export|--game|1|--data-dir|", client, "|", name));
        item_pages(s.test, name, out);
    }
}

fn test_guide(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    guide(s);
}
fn test_settings(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    settings(s);
}
fn test_terminal(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    terminal(s);
}
fn test_navigation(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    navigation(s);
}
fn test_baselines(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    baselines(s);
}
fn test_split_exports(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    split_exports(s);
}
fn test_local_items(t: Test&) {
    var client: u8[>..] = [];
    if !env("PYPOE_TEST_CLIENT", client) || client.len == 0 {
        t.skip("set PYPOE_TEST_CLIENT to a PoE 1 client directory to run the 45 local PoE 1 item exports");
    }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    local_items(s, client);
}

fn test_browser_options(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for args in ["--data-dir", "--patch|1.2.3", "--language|German", "--html|--no-open", "--data-dir|--html"] {
        let out, err = s.run(str("web|", args), 2);
        t.empty(out);
        t.contains(err, "Usage: pypoe web");
    }
}

fn test_guided_gem(t: Test&) {
    var roots: u8[>..] = [];
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 {
        t.skip("set PYPOE_TEST_POE2_CLIENT to a local English build for guided gem export");
        return;
    }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    let lines = split(roots, '\n');
    let client = trim(lines[0]);
    let opts = str("|--data-dir|", client, "|Ice Nova");
    let expected, log = s.run(str("--offline|gem|export", opts));
    s.setup("draft.wiki", "Keep this");
    let dir = s.folder();
    let draft, err = s.run(str("--offline|start|gem", opts), 0, "draft.wiki\n-\n");
    t.contains(err, "already exists");
    t.contains(draft, "Ice Nova");
    t.equal(draft, expected);
    t.equal(load(t, str(dir, "/draft.wiki")), "Keep this");
}

fn test_workspace(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    s.setup(".cache/pypoe2/1.0.2/Bundles2/_.index.bin", "index");
    s.setup(".cache/pypoe2/1.0.3/manifest.json", "{}");
    s.setup(".cache/pypoe2/.workspace", "1.0.2");
    let builds, err = s.run("web-worker|list");
    t.contains(builds, "\"1.0.2\"");
    t.contains(builds, "\"1.0.3\""); // Manifest-only builds must be selectable for repair.
    t.contains(builds, "\"saved\":\"1.0.2\"");
    s.setup(".cache/pypoe2/1.0.2/Bundles2/_.index.bin", "index");
    let saved = str(s.folder(), "/.cache/pypoe2/.workspace");
    let written, save_error = s.run("web-worker|save/1.0.2");
    t.equal(load(t, saved)[..], "1.0.2");
    s.setup(".cache/pypoe2/.workspace", "1.0.2");
    let preference = str(s.folder(), "/.cache/pypoe2/.workspace");
    let cleared, clear_error = s.run("web-worker|forget");
    t.truth(!file_exists(preference));
    for action in ["open/../3", "open/1.2", "install/1.2#", "install/1..2", "save/1.0.3"] {
        let empty, error = s.run(str("web-worker|", action), 1);
        t.empty(empty);
    }
    s.setup(".cache/pypoe2/1.2/test", "original");
    let path = str(s.folder(), "/.cache/pypoe2/1.2/test");
    let empty, error = s.run("web-worker|install/1.2", 1);
    t.contains(error, "already exists");
    t.equal(load(t, path)[..], "original");
}

fn test_build_management(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for options in ["--force|--offline", "--latest|--patch|1.2", "--force=false", "--latest=false", "--table| ", "--patch|../1.2", "extra"] {
        let out, err = s.run(str("build|download|", options), 2);
        t.empty(out);
    }
    s.setup(".cache/pypoe/3.2/manifest.json", "{}");
    s.setup(".cache/pypoe2/1.2/Bundles2/_.index.bin", "index");
    let listing, err = s.run("web-worker|1/list");
    t.contains(listing, "\"3.2\"");
    t.truth(find(listing, "1.2") < 0);
    for action in ["1/open/3.2", "1/save/3.2", "3/list", "1/repair/../1", "1/repair/3.2", "1/install/3.2/.."] {
        let empty, error = s.run(str("web-worker|", action), 1);
        t.empty(empty);
    }
    s.setup(".cache/pypoe/3.2/manifest.json", "{}");
    let incomplete, error = s.run("web-worker|1/verify/3.2");
    t.equal(trim(incomplete), "0");
}

fn test_modifier_drafts(t: Test&) {
    var roots = str("");
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 { t.skip("Set PYPOE_TEST_POE2_CLIENT to a local PoE 2 build"); return; }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for root in split(roots, '\n') {
        if root.len == 0 { continue; }
        let cmd = str("--offline|mod|export|--language|English|--data-dir|", root, "|");
        let draft, review = s.run(str(cmd, "--id|LocalIncreasedPhysicalDamagePercent1|--id|BucklerImplicitDisplayParry1",
            "|--id|DarkshrineDrop5RareClaws|--id|MapAbyssPackUnionofSouls|--id|ExpeditionMonsterModRuneArcane|--id|Strength1"));
        t.contains(draft, "(40-49)% increased [[Physical]] Damage");
        t.contains(draft, "= ParryPlayer");
        t.contains(draft, "5 additional Rare Claws (Hidden)");
        t.contains(draft, "22% more Pack size");
        t.contains(draft, "20% more [[Waystone]]s");
        t.contains(draft, "= archnemesis_arcane_enchanted");
        t.contains(draft, "+(5-8) to [[Strength]]");
        t.truth(find(review, "Review ") < 0);
    }
}

fn test_passive_drafts(t: Test&) {
    var roots = str("");
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 { t.skip("Set PYPOE_TEST_POE2_CLIENT to a local PoE 2 build"); return; }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for root in split(roots, '\n') {
        if root.len == 0 { continue; }
        let cmd = str("--offline|passive|export|--language|English|--data-dir|", root, "|");
        let draft, review = s.run(str(cmd, "--id|attributes1|--id|attributes87|--id|buckler1|--id|duelist47|--id|generic_attribute_strength"));
        t.contains(draft, "= attributes1\n");
        t.contains(draft, "|tree1_connections");
        t.contains(review, "Review passive_skill_attributes87.txt · Passive is absent");
        t.contains(review, "but has no stat ID");
        t.contains(review, "Linked to hidden passive");
        t.truth(find(review, "passive_skill_generic_attribute_strength.txt") < 0);
        let alt, ignored = s.run(str(cmd, "--alternate|--filter-id|^kalguur_keystone_1$"));
        t.contains(alt, "= Kalguuran\n");
        t.contains(alt, "|stat1_min");
    }
}
