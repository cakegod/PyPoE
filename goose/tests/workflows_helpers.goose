import std;
import os;
import testing;
import process;

struct Suite { test: Test&, repo: const u8[:], index: i64 = 0 }

fn project_root<T>(t: T&) -> u8[>..] {
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.check(false, "PYPOE_TEST_REPO is not set; run tools/goose-test ..."); }
    return repo;
}

fn folder(s: Suite&) -> u8[>..] { return str(s.test.temp_dir(), "/", s.index); }

fn load<T>(t: T&, path: u8[:]) -> u8[>..] {
    var data: u8[>..] = [];
    if !read_file(path, data) { t.check(false, str("cannot read file: ", path)); }
    return data;
}

fn dir_entries<T>(t: T&, dir: u8[:]) -> u8[>..] {
    var names: u8[>..] = [];
    if !list_dir(dir, names) { t.check(false, str("cannot list directory: ", dir)); }
    return names;
}

fn setup(s: Suite&, path: u8[:], contents: u8[:]) {
    let dir = s.folder();
    if !make_dir(dir) { s.test.check(false, dir); }
    s.test.fixture(path, contents, Scratch.At { dir });
}

fn run(s: Suite&, command: u8[:], expected: i64 = 0, input: u8[:] = "") -> u8[>..], u8[>..] {
    let dir = folder(s);
    s.index++;
    if !make_dir(dir) { s.test.check(false, dir); }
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
    let _, out, err = s.test.command(argv[..], ProcessOptions { input: input, cwd: dir, limit: 262144, environment: environment[..] }, Exit.Code { expected });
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
                if !starts_with(value, "Metadata/Items/") { t.check(false, name); }
                t.starts_with(value, "Metadata/Items/");
            }
        }
        let complete = closed && named_page && cls && (!base || skill) && (base || metadata);
        if !complete { t.check(false, str("incomplete item: ", name)); }
        t.check(complete);
        count++;
    }
    if count == 0 { t.check(false, name); }
    t.check(count > 0);
}

fn no_wiki<T>(t: T&, dir: u8[:]) {
    let names = dir_entries(t, dir);
    var bad = false;
    for file in split(names, '\n') {
        if ends_with(file, ".wiki") { bad = true; t.check(false, file); }
    }
    t.check(!bad);
}

fn guide(s: Suite&) {
    let custom = "start|--unique-snapshot|uniques.json";
    {
        let dir = s.folder();
        s.setup("Widowhail.wiki", "custom edits");
        let out, err = s.run("start", 0, "\n\n\n");
        let copy_path = str(dir, "/Widowhail (2).wiki");
        s.test.equal((out).len, 0);
        s.test.file_bytes_equal(str(dir, "/Widowhail.wiki"), "custom edits");
        s.test.check(find(load(s.test, copy_path), "|name = Widowhail") >= 0);
        s.test.check(find(err, copy_path) >= 0);
        s.test.check(find(err, "pypoe unique export Widowhail") >= 0);
    }
    for query in ["Old Relic", "old re", "relic"] {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("New Relic", "{\"Old Relic\":\"New Relic\"}"));
        let out, err = s.run(custom, 0, str("1\n", query, "\n\n"));
        s.test.check(find(err, "Selected New Relic") >= 0);
        s.test.check(find(err, "Pick a number") < 0);
        s.test.check(find(err, "Search again") < 0);
        let prefix, hint, ok = split_once(err, "Print this draft again with ");
        if !ok { s.test.check(false, err); }
        s.test.check(ok);
        s.test.check(find(hint, "New Relic") >= 0);
        s.test.check(find(load(s.test, str(dir, "/New Relic.wiki")), "|name = New Relic") >= 0);
        let names = dir_entries(s.test, dir);
        var extra = false;
        for file in split(names, '\n') {
            if ends_with(file, ".wiki") && file != "New Relic.wiki" { extra = true; s.test.check(false, file); }
        }
        s.test.check(!extra);
    }
    {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("First|Second", "{\"Old A\":\"First\",\"Old B\":\"First\",\"Old C\":\"Second\"}"));
        let out, err = s.run(custom, 0, "1\nold\n2\n-\n");
        s.test.check(find(err, "  1  First\n  2  Second\n") >= 0);
        s.test.check(find(out, "|name = Second") >= 0);
        no_wiki(s.test, dir);
    }
    {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("Against the Darkness|Belly of the Beast|Widowhail"));
        s.setup("notes.txt", "do not replace");
        let out, err = s.run(custom, 0, "bad\n1\nwidwhail\nthe\n2\nnotes.txt\n\"my drafts/result.wiki\"\n");
        s.test.check(find(err, "Did you mean Widowhail?") >= 0);
        s.test.check(find(err, "already exists") >= 0);
        s.test.file_bytes_equal(str(dir, "/notes.txt"), "do not replace");
        s.test.check(find(load(s.test, str(dir, "/my drafts/result.wiki")), "|name = Belly of the Beast") >= 0);
    }
    for input in ["", "q\n", "1\nq\n", "1\nWidowhail\n", "1\nWidowhail\nq\n"] {
        let dir = s.folder();
        let out, err = s.run("start", 0, input);
        if out.len > 0 { s.test.check(false, out); }
        s.test.equal((out).len, 0);
        s.test.check(find(err, "Cancelled") >= 0);
        no_wiki(s.test, dir);
    }
    {
        let dir = s.folder();
        let out, err = s.run("start", 0, "3\n\n1\nWidowhail\n-\n");
        s.test.check(find(err, embed_file("../data/default-build")) >= 0);
        s.test.check(find(err, "Download skipped") >= 0);
        s.test.check(find(out, "Widowhail") >= 0);
        let clean = starts_with(out, "{{Item\n") && !is_dir(str(dir, "/.cache"));
        if !clean { s.test.check(false, dir); }
        s.test.check(clean);
    }
    {
        s.setup(".cache/pypoe2/1.2/Bundles2/_.index.bin", "index");
        s.setup(".cache/pypoe2/1.2/manifest.json", "{\"patch\":\"1.2\",\"files\":{},\"tables\":{},\"partial\":true}");
        let out, err = s.run("start|--patch|1.2", 0, "3\nn\nq\n");
        s.test.check(find(err, "Download skipped") >= 0);
        s.test.equal((out).len, 0);
    }
    for ambiguous in 2 {
        let dir = s.folder();
        s.setup("uniques.json", snapshot(if ambiguous == 1 { "Widowhail|Spinehail" } else { "Widowhail|Andvarius" }));
        let out, err = s.run(custom, 0, if ambiguous == 1 { "1\nhail\nWidowhail\n-\n" } else { "1\nhail\n-\n" });
        let prompt = (find(err, "Pick a number") >= 0) == (ambiguous == 1);
        if !prompt { s.test.check(false, err); }
        s.test.check(prompt);
        s.test.check(find(out, "|name = Widowhail") >= 0);
        s.test.check(find(out, "Spinehail") < 0);
        no_wiki(s.test, dir);
    }
    {
        let out, err = s.run("start|--offline", 0, "3\nq\n");
        s.test.check(find(err, "disabled by --offline") >= 0);
        s.test.check(find(err, "[y/N]") < 0);
    }
    for command in ["start|--data-dir|.", "gem|export|--data-dir|.|Ice Nova"] {
        let out, err = s.run(command, 1, "3\n");
        s.test.equal((out).len, 0);
        s.test.check(find(err, "Unknown PoE 2 build") >= 0);
        s.test.check(find(err, "--patch BUILD") >= 0);
        s.test.check(find(err, "Download game data now") < 0);
    }
    {
        s.setup("uniques.json", snapshot("Widowhail"));
        s.setup("not-a-folder", "file");
        let out, err = s.run(str(custom, "|unique|Widowhail"), 0, "not-a-folder/draft.wiki\n-\n");
        s.test.check(find(err, "A parent is not a folder") >= 0);
        s.test.check(find(out, "|name = Widowhail") >= 0);
    }
    for back in 2 {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("Bow|Ring"));
        let out, err = s.run(str(custom, "|unique|bow"), 0, if back == 1 { "back\nRing\n-\n" } else { "-\n" });
        if back == 1 {
            s.test.check(find(out, "|name = Ring") >= 0);
            s.test.check(find(out, "|name = Bow") < 0);
        } else {
            s.test.check(find(out, "|name = Bow") >= 0);
            s.test.check(find(err, "Choose 1") < 0);
            s.test.check(find(err, "Name or part") < 0);
        }
        no_wiki(s.test, dir);
    }
    {
        s.setup("uniques.json", snapshot("Bow 1|Bow 2|Bow 3|Bow 4|Bow 5|Bow 6|Bow 7|Bow 8|Bow 9|Bow 10"));
        let out, err = s.run(str(custom, "|unique|bow"), 0, "\n4\nback\n2\n-\n");
        s.test.check(find(err, "Matches 9-10 of 10") >= 0);
        s.test.check(find(err, "Choose 1 to 2") >= 0);
        s.test.check(find(out, "|name = Bow 2") >= 0);
    }
    {
        let dir = s.folder();
        s.setup("my drafts/Widowhail.wiki", "manual edits");
        let out, err = s.run("start", 0, "1\nback\n1\n\n'my drafts'\n");
        s.test.equal((out).len, 0);
        s.test.file_bytes_equal(str(dir, "/my drafts/Widowhail.wiki"), "manual edits");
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
        s.test.check(find(err, fields[2]) >= 0);
        s.test.check(!file_exists(str(dir, "/profile.conf")) && !is_dir(str(dir, "/profile.conf")));
    }
    for shell in ["bash", "zsh", "fish", "powershell"] {
        s.setup("bad.conf", "[Config");
        let out, err = s.run(str("--config|bad.conf|--completion|", shell));
        s.test.equal((err).len, 0);
        for word in ["pypoe", "ascendancy", "tui", "unique", "parquet", "package", "verify", "--wiki-snapshot", "poe2_data_dir", "--patch"] { s.test.check(find(out, word) >= 0); }
        s.test.check(find(out, "bad.conf") < 0);
    }
    for vector, i in ["gem|check|--fail-on-change", "item|export|Crude Bow|--game|1|--language|French", "gem|inspect|Spark|--base-revision|123", "gem|inspect|Spark|--base-revision|0|--article|missing", "item|export|Crude Bow|--game|1|--patch|3.30.0.9|--data-dir|."] {
        let hints = ["requires --baseline", "PoE 2 only", "requires --article", "must be positive", "use --patch or --data-dir"];
        let out, err = s.run(str("--config|.|", vector), 2);
        s.test.equal((out).len, 0);
        s.test.check(find(err, hints[i]) >= 0);
        s.test.check(find(err, "Could not read config") < 0);
    }
    for route in ["item|find", "gem|find", "gem|inspect|Spark", "item|export|Crude Bow", "gem|export|Spark"] {
        let dir = s.folder();
        let out, err = s.run(str(route, "|--offline|--language|English"), 1);
        let clean = out.len == 0 && !is_dir(str(dir, "/.cache"));
        if !clean { s.test.check(false, route); }
        s.test.check(clean);
        s.test.check(find(err, "No local PoE 2 data found") >= 0);
        for lang in ["", "Frnech"] {
            let stdout, stderr = s.run(str(route, "|--config|.|--language|", lang), 2);
            s.test.equal((stdout).len, 0);
            s.test.check(find(stderr, "--language") >= 0);
            s.test.check(find(stderr, "Could not read config") < 0);
        }
    }
}

fn terminal(s: Suite&) {
    for vector, i in ["table", "table|--data-dir|", "table|--data-dir|folder\x1b[2J", "table|--data-dir|.|--language| \t", "table|--data-dir|.|--game|3", "table|--data-dir|.|--data-dir|other", "table|--data-dir|.|--output|file", "unique"] {
        let hints = ["--data-dir", "--data-dir", "--data-dir", "--language", "--game", "only be supplied once", "unrecognized arguments", "invalid choice"];
        let out, err = s.run(str("tui|", vector), 2);
        s.test.equal((out).len, 0);
        s.test.check(find(err, hints[i]) >= 0);
        s.test.check(find(err, "\x1b") < 0);
    }
    // Native startup is independent of whether the optional Python TUI is installed.
    for vector, i in ["tui", "tui|table|--data-dir|.", "tui|table|--game|1|--data-dir|."] {
        let hints = ["pypoe unique find hail", "pypoe table find Item --game 2", "pypoe table find Item --game 1"];
        let out, err = s.run(vector, 1);
        s.test.equal((out).len, 0);
        s.test.check(find(err, hints[i]) >= 0);
        s.test.check(find(err, "interactive terminal") >= 0);
        s.test.check(find(err, "pip install") < 0);
        s.test.check(find(err, "\x1b") < 0);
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
    if !clean { s.test.check(false, dir); }
    s.test.check(clean);
    if valid {
        s.test.check(find(err, "already exists") >= 0);
        return;
    }
    s.test.check(find(err, "already exists") < 0);
    let mentions = find(err, "baseline") >= 0 || find(err, "Baseline") >= 0 || find(err, "duplicate") >= 0 || find(err, "Duplicate") >= 0;
    if !mentions { s.test.check(false, err); }
    s.test.check(mentions);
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
        if !found || !ok { s.test.check(false, vector); }
        s.test.check(found && ok);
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
                if !make_dir(last) { s.test.check(false, last); }
            }
            if conflict == "snapshot" { s.setup(str("drafts/unique_Last_One.", suffix), original); }
            else { s.setup("input.json", original); }
            let out, err = s.run(str("unique|export|--all|--unique-snapshot|", file, "|--format|", fmt, "|--output-dir|", dest), if conflict == "none" { 0 } else { 1 });
            s.test.equal((out).len, 0);
            s.test.file_bytes_equal(file, original);
            for dir in [root[..], dest[..]] {
                let names = dir_entries(s.test, dir);
                var parts = false;
                for name in split(names, '\n') {
                    if ends_with(name, ".part") { parts = true; s.test.check(false, name); }
                }
                s.test.check(!parts);
            }
            if conflict == "none" {
                s.test.check(find(load(s.test, first), "First") >= 0);
                s.test.check(find(load(s.test, last), "Last:One") >= 0);
            } else {
                s.test.file_bytes_equal(first, "manual edits");
                if conflict == "directory" {
                    let last_is_dir = is_dir(last);
                    if !last_is_dir { s.test.check(false, last); }
                    s.test.check(last_is_dir);
                }
                s.test.check(find(err, dest) >= 0);
                s.test.check(find(err, "already exists") >= 0);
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
            if !valid { s.test.check(false, route); }
            s.test.check(valid);
            if route == "gem" && suffix.len == 0 {
                s.test.check(find(out, trim(embed_file("../data/default-build"))) >= 0);
                for task in ["export", "inspect", "check"] { s.test.check(find(out, str("pypoe gem ", task)) >= 0); }
                s.test.equal(dir_entries(s.test, dir).len, 0);
            }
        }
    }
    for vector, i in ["config|get|langauge", "module|export|tagz", "table|fnid", "wiki|reveiw", "gem|chekc", "gem|check|--ptach"] {
        let hints = ["language", "tags", "pypoe table find", "pypoe wiki review", "pypoe gem check", "--patch"];
        let out, err = s.run(vector, 2);
        s.test.equal((out).len, 0);
        s.test.check(find(err, str("Did you mean '", hints[i], "'?")) >= 0);
    }
    for route in ["gem|export", "gem|inspect", "table|find", "start|item"] {
        let out, err = s.run(str(route, "|Ice|Nova"), 2);
        if route != "gem|inspect" { s.test.check(find(err, "Quote a name or search phrase") >= 0); }
        if starts_with(route, "gem|") { s.run(str(route, "|Ice Nova|--offline"), 1); }
    }
    for old, i in ["gem", "gem-audit", "source"] {
        let tasks = ["export", "check", "inspect"];
        let out, err = s.run(str("export|", old), 2);
        s.test.equal((out).len, 0);
        s.test.check(find(err, "invalid choice") >= 0);
        s.run(str("gem|", tasks[i], "|--help"));
    }
    {
        let out, err = s.run("skill|export|--gem|Falling Thunder", 2);
        s.test.equal((out).len, 0);
        s.test.check(find(err, "use 'pypoe gem export NAME'") >= 0);
    }
    {
        let out, err = s.run("wiki");
        s.test.equal((err).len, 0);
        for term in ["compare", "review", "publish", "verify"] { s.test.check(find(out, term) >= 0); }
    }
    for cmd, i in ["wiki|review", "wiki|publish|--sha256|4444444444444444444444444444444444444444444444444444444444444444", "wiki|publish|approval.json|--sha256|ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff|--patch|1.0.0.1"] {
        let hints = ["missing RUN", "missing APPROVAL", "unrecognized arguments: --patch"];
        let out, err = s.run(cmd, 2);
        s.test.equal((out).len, 0);
        s.test.check(find(err, hints[i]) >= 0);
    }
    {
        let path = str(s.folder(), "/options.conf");
        s.run(str("config|set|language|French|--config|", path));
        let home = s.folder();
        let out, err = s.run(str("config|get|language|--config|", path));
        let clean = out == "French\n" && err.len == 0 && file_exists(path) && dir_entries(s.test, home).len == 0;
        if !clean { s.test.check(false, path); }
        s.test.check(clean);
    }
    {
        let out, err = s.run("table|find|itemclases");
        let ignored, hint = s.run("table|export|ItemClases|--data-dir|missing", 1);
        let clean = out.len == 0 && err.len == 0;
        if !clean { s.test.check(false, "unknown table search"); }
        s.test.check(clean);
        s.test.check(find(hint, "Did you mean ItemClasses.dat?") >= 0);
    }
    {
        let home = s.folder();
        let out, err = s.run("");
        s.test.equal((err).len, 0);
        s.test.equal(dir_entries(s.test, home).len, 0);
        let intro, rest, found = split_once(out, "\nCommands:\n");
        let listing, tail, ok = split_once(rest, "\nOptions:\n");
        if !found || !ok { s.test.check(false, out); }
        s.test.check(found && ok);
        let commands = ["start", "tui", "config", "unique", "item", "gem", "table", "skill", "mod", "passive", "area", "monster", "ascendancy", "mastery", "incursion", "map", "module", "batch", "build", "schema", "wiki", "site"];
        var seen: bool[>..] = [];
        seen.push_n(false, commands.len);
        for line in split(listing, '\n') {
            if !starts_with(line, "    ") { continue; }
            let fields = words(line);
            if fields.len == 0 { s.test.check(false, line); }
            let idx = find_index(commands) { it == fields[0] };
            if idx < 0 { s.test.check(false, line); }
            seen[idx] = true;
        }
        let missing = any(seen) { !it };
        if missing { s.test.check(false, listing); }
        s.test.check(!missing);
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
