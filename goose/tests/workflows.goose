import std;
import os;

// Generate inputs first, then check the captured process results and filesystem.
struct Suite { root: const u8[:], emit: bool, index: i64 = 0 }
fn load(path: u8[:]) -> u8[>..] {
    var data: u8[>..] = [];
    if !read_file(path, data) { abort(path); }
    return data;
}
fn save(path: u8[:], text: u8[:]) { if !write_file(path, text) { abort(path); } }
fn folder(s: Suite&) -> u8[>..] { str(s.root, "/", s.index, ".dir") }
fn run(s: Suite&, command: u8[:], code: i64 = 0, input: u8[:] = "") -> u8[>..], u8[>..] {
    let base = str(s.root, "/", s.index);
    if s.emit {
        if starts_with(command, "@poe1|") { print(command); }
        else {
            if !make_dir(s.folder()) { abort(base); }
            save(str(base, ".in"), input);
            if command.len == 0 { print("@work"); } else { print("@work|", command); }
        }
        s.index++;
        return [], [];
    }
    s.index++;
    let status = load(str(base, ".status"));
    if status != str(code) { abort(str(command, ": expected ", code, ", got ", status, ": ", load(str(base, ".err")))); }
    return load(str(base, ".out")), load(str(base, ".err"));
}
fn has(text: u8[:], part: u8[:]) { if find(text, part) < 0 { abort(str("expected ", part, " in ", text)); } }
fn lacks(text: u8[:], part: u8[:]) { if find(text, part) >= 0 { abort(str("unexpected ", part, " in ", text)); } }
fn entries(dir: u8[:]) -> u8[>..] {
    var names: u8[>..] = [];
    if !list_dir(dir, names) { abort(dir); }
    return names;
}
fn item_pages(name: u8[:], text: u8[:]) {
    var count = 0;
    for page, i in split(text, "{{Item\n") {
        if i == 0 { continue; }
        var named = false;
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
            if field == "|name" { named = value.len > 0; }
            if field == "|class_id" { cls = value.len > 0; }
            if field == "|skill_id" { skill = value.len > 0; }
            if field == "|metadata_id" { metadata = starts_with(value, "Metadata/Items/"); }
            if field == "|base_item_id" { base = true; if !starts_with(value, "Metadata/Items/") { abort(name); } }
        }
        if !closed || !named || !cls || (base && !skill) || (!base && !metadata) { abort(str("incomplete item: ", name)); }
        count++;
    }
    if count == 0 { abort(name); }
}
fn local_items(s: Suite&) {
    var client: u8[>..] = [];
    if !env("PYPOE_TEST_CLIENT", client) || client.len == 0 {
        if !s.emit { print("Skipped 45 local PoE 1 item exports (set PYPOE_DATA_DIR)"); }
        return;
    }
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
        let out, err = s.run(str("@poe1|", name));
        if !s.emit { item_pages(name, out); }
    }
}
fn main() {
    var root: u8[>..] = [];
    if !env("PYPOE_TEST_ROOT", root) { abort("run with tools/ci/goose-cli-tests.sh"); }
    var suite = Suite { root, args().len == 1 };
    guide(suite);
    settings(suite);
    terminal(suite);
    navigation(suite);
    baselines(suite);
    split_exports(suite);
    local_items(suite);
}

fn setup(s: Suite&, path: u8[:], contents: u8[:]) {
    if !s.emit { return; }
    let dir = s.folder();
    if !make_dir(dir) { abort(dir); }
    save(str(dir, "/", path), contents);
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
fn no_wiki(dir: u8[:]) {
    for file in split(entries(dir), '\n') { if ends_with(file, ".wiki") { abort(file); } }
}
fn guide(s: Suite&) {
    let custom = "start|--unique-snapshot|uniques.json";
    {
        let dir = s.folder();
        s.setup("Widowhail.wiki", "custom edits");
        let out, err = s.run("start", 0, "\n\n\n");
        if !s.emit {
            let copy_path = str(dir, "/Widowhail (2).wiki");
            if out.len > 0 || load(str(dir, "/Widowhail.wiki")) != "custom edits" { abort(dir); }
            has(load(copy_path), "|name = Widowhail"); has(err, copy_path); has(err, "pypoe unique export Widowhail");
        }
    }
    for query in ["Old Relic", "old re", "relic"] {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("New Relic", "{\"Old Relic\":\"New Relic\"}"));
        let out, err = s.run(custom, 0, str("1\n", query, "\n\n"));
        if s.emit { continue; }
        has(err, "Selected New Relic"); lacks(err, "Pick a number"); lacks(err, "Search again");
        let prefix, hint, ok = split_once(err, "Print this draft again with ");
        if !ok { abort(err); }
        has(hint, "New Relic");
        has(load(str(dir, "/New Relic.wiki")), "|name = New Relic");
        for file in split(entries(dir), '\n') { if ends_with(file, ".wiki") && file != "New Relic.wiki" { abort(file); } }
    }
    {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("First|Second", "{\"Old A\":\"First\",\"Old B\":\"First\",\"Old C\":\"Second\"}"));
        let out, err = s.run(custom, 0, "1\nold\n2\n-\n");
        if !s.emit { has(err, "  1  First\n  2  Second\n"); has(out, "|name = Second"); no_wiki(dir); }
    }
    {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("Against the Darkness|Belly of the Beast|Widowhail"));
        s.setup("notes.txt", "do not replace");
        let out, err = s.run(custom, 0, "bad\n1\nwidwhail\nthe\n2\nnotes.txt\n\"my drafts/result.wiki\"\n");
        if !s.emit {
            has(err, "Did you mean Widowhail?"); has(err, "already exists");
            if load(str(dir, "/notes.txt")) != "do not replace" { abort(dir); }
            has(load(str(dir, "/my drafts/result.wiki")), "|name = Belly of the Beast");
        }
    }
    for input in ["", "q\n", "1\nq\n", "1\nWidowhail\n", "1\nWidowhail\nq\n"] {
        let dir = s.folder();
        let out, err = s.run("start", 0, input);
        if !s.emit { if out.len > 0 { abort(out); } has(err, "Cancelled"); no_wiki(dir); }
    }
    {
        let dir = s.folder();
        let out, err = s.run("start", 0, "3\n\n1\nWidowhail\n-\n");
        if !s.emit {
            has(err, embed_file("../data/default-build")); has(err, "Download skipped"); has(out, "Widowhail");
            if !starts_with(out, "{{Item\n") || is_dir(str(dir, "/.cache")) { abort(dir); }
        }
    }
    for ambiguous in 2 {
        let dir = s.folder();
        s.setup("uniques.json", snapshot(if ambiguous == 1 { "Widowhail|Spinehail" } else { "Widowhail|Andvarius" }));
        let out, err = s.run(custom, 0, if ambiguous == 1 { "1\nhail\nWidowhail\n-\n" } else { "1\nhail\n-\n" });
        if s.emit { continue; }
        if (find(err, "Pick a number") >= 0) != (ambiguous == 1) { abort(err); }
        has(out, "|name = Widowhail"); lacks(out, "Spinehail"); no_wiki(dir);
    }
    {
        let out, err = s.run("start|--offline", 0, "3\nq\n");
        if !s.emit { has(err, "disabled by --offline"); lacks(err, "[y/N]"); }
    }
    for command in ["start|--data-dir|.", "gem|export|--data-dir|.|Ice Nova"] {
        let out, err = s.run(command, 1, "3\n");
        if s.emit { continue; }
        if out.len > 0 { abort(out); }
        has(err, "Unknown PoE 2 build"); has(err, "--patch BUILD"); lacks(err, "Download game data now");
    }
    {
        s.setup("uniques.json", snapshot("Widowhail")); s.setup("not-a-folder", "file");
        let out, err = s.run(str(custom, "|unique|Widowhail"), 0, "not-a-folder/draft.wiki\n-\n");
        if !s.emit { has(err, "A parent is not a folder"); has(out, "|name = Widowhail"); }
    }
    for back in 2 {
        let dir = s.folder();
        s.setup("uniques.json", snapshot("Bow|Ring"));
        let out, err = s.run(str(custom, "|unique|bow"), 0, if back == 1 { "back\nRing\n-\n" } else { "-\n" });
        if s.emit { continue; }
        if back == 1 { has(out, "|name = Ring"); lacks(out, "|name = Bow"); }
        else { has(out, "|name = Bow"); lacks(err, "Choose 1"); lacks(err, "Name or part"); }
        no_wiki(dir);
    }
    {
        s.setup("uniques.json", snapshot("Bow 1|Bow 2|Bow 3|Bow 4|Bow 5|Bow 6|Bow 7|Bow 8|Bow 9|Bow 10"));
        let out, err = s.run(str(custom, "|unique|bow"), 0, "\n4\nback\n2\n-\n");
        if !s.emit { has(err, "Matches 9-10 of 10"); has(err, "Choose 1 to 2"); has(out, "|name = Bow 2"); }
    }
    {
        let dir = s.folder();
        if s.emit && (!make_dir(dir) || !make_dir(str(dir, "/my drafts"))) { abort(dir); }
        s.setup("my drafts/Widowhail.wiki", "manual edits");
        let out, err = s.run("start", 0, "1\nback\n1\n\n'my drafts'\n");
        if !s.emit && (out.len > 0 || load(str(dir, "/my drafts/Widowhail.wiki")) != "manual edits" || !file_exists(str(dir, "/my drafts/Widowhail (2).wiki"))) { abort(dir); }
    }
}

fn settings(s: Suite&) {
    for vector in ["distributor|2|STEAM", "distributor|DISTRIBUTOR.INTERNATIONAL|INTERNATIONAL", "language|french|French", "language|japanese|Japanese"] {
        let fields = split(vector, '|');
        s.setup("profile.conf", str("[Config]\n", fields[0], " = ", fields[1], "\n"));
        let out, err = s.run(str("--config|profile.conf|config|get|", fields[0]));
        if !s.emit && trim(out) != fields[2] { abort(vector); }
    }
    for vector in ["language|france|French", "language|bad, input|Choose from", "distributor|__class__|STEAM", "distributor|123|STEAM", "ggpk_path|missing|Folder not found", "poe2_data_dir|https://example.org|Folder not found", "theme|broken|wraeclast", "icons|broken|nerd", "artwork_bundles|broken|local", "game|3|1, 2"] {
        let fields = split(vector, '|');
        let dir = s.folder();
        let out, err = s.run(str("config|set|", fields[0], "|", fields[1], "|--config|profile.conf"), 1);
        if s.emit { continue; }
        has(err, fields[2]);
        if file_exists(str(dir, "/profile.conf")) { abort(vector); }
    }
    for shell in ["bash", "zsh", "fish", "powershell"] {
        s.setup("bad.conf", "[Config");
        let out, err = s.run(str("--config|bad.conf|--completion|", shell));
        if s.emit { continue; }
        if err.len > 0 { abort(err); }
        for word in ["pypoe", "ascendancy", "tui", "unique", "parquet", "package", "verify", "--wiki-snapshot", "poe2_data_dir", "--patch"] { has(out, word); }
        lacks(out, "bad.conf");
    }
    for vector, i in ["gem|check|--fail-on-change", "item|export|Crude Bow|--game|1|--language|French", "gem|inspect|Spark|--base-revision|123", "gem|inspect|Spark|--base-revision|0|--article|missing", "item|export|Crude Bow|--game|1|--patch|3.30.0.9|--data-dir|."] {
        let hints = ["requires --baseline", "PoE 2 only", "requires --article", "must be positive", "use --patch or --data-dir"];
        let out, err = s.run(str("--config|.|", vector), 2);
        if s.emit { continue; }
        if out.len > 0 { abort(out); }
        has(err, hints[i]); lacks(err, "Could not read config");
    }
    for route in ["item|find", "gem|find", "gem|inspect|Spark", "item|export|Crude Bow", "gem|export|Spark"] {
        let dir = s.folder();
        let out, err = s.run(str(route, "|--offline|--language|English"), 1);
        if !s.emit {
            if out.len > 0 || is_dir(str(dir, "/.cache")) { abort(route); }
            has(err, "No local PoE 2 data found");
        }
        for lang in ["", "Frnech"] {
            let stdout, stderr = s.run(str(route, "|--config|.|--language|", lang), 2);
            if !s.emit { if stdout.len > 0 { abort(route); } has(stderr, "--language"); lacks(stderr, "Could not read config"); }
        }
    }
}

fn terminal(s: Suite&) {
    for vector, i in ["table", "table|--data-dir|", "table|--data-dir|folder\x1b[2J", "table|--data-dir|.|--language| \t", "table|--data-dir|.|--game|3", "table|--data-dir|.|--data-dir|other", "table|--data-dir|.|--output|file", "unique"] {
        let hints = ["--data-dir", "--data-dir", "--data-dir", "--language", "--game", "only be supplied once", "unrecognized arguments", "invalid choice"];
        let out, err = s.run(str("tui|", vector), 2);
        if s.emit { continue; }
        if out.len > 0 { abort(out); }
        has(err, hints[i]); lacks(err, "\x1b");
    }
    // Native startup is independent of whether the optional Python TUI is installed.
    for vector, i in ["tui", "tui|table|--data-dir|.", "tui|table|--game|1|--data-dir|."] {
        let hints = ["pypoe unique find hail", "pypoe table find Item --game 2", "pypoe table find Item --game 1"];
        let out, err = s.run(vector, 1);
        if s.emit { continue; }
        if out.len > 0 { abort(out); }
        has(err, hints[i]); has(err, "interactive terminal"); lacks(err, "pip install"); lacks(err, "\x1b");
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
    if s.emit { return; }
    if out.len > 0 || load(str(dir, "/existing.json")) != "old" { abort(dir); }
    if valid { has(err, "already exists"); return; }
    lacks(err, "already exists");
    if find(err, "baseline") < 0 && find(err, "Baseline") < 0 && find(err, "duplicate") < 0 && find(err, "Duplicate") < 0 { abort(err); }
}
fn baselines(s: Suite&) {
    let record = """{"name":"Gem","id":"Metadata/Example","variant":"Example","effect":"SharedEffect","game_class":"Active Skill Gem","fields":{"name":"Gem","class_id":"Active Skill Gem","metadata_id":"Metadata/Example","skill_id":"SharedEffect","gem_effect_id":"Example","gem_format":"1","gem_levels[2].cost_amounts":"0"},"status":"checked","findings":[]}""";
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
        if !found || !ok { abort(vector); }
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
            if s.emit {
                if !make_dir(root) { abort(root); }
                if conflict != "none" {
                    if !make_dir(dest) { abort(dest); }
                    save(first, "manual edits");
                }
                if conflict == "directory" && !make_dir(last) { abort(last); }
                save(file, original);
            }
            let out, err = s.run(str("unique|export|--all|--unique-snapshot|", file, "|--format|", fmt, "|--output-dir|", dest), if conflict == "none" { 0 } else { 1 });
            if s.emit { continue; }
            if out.len > 0 || load(file) != original { abort(root); }
            for dir in [root[..], dest[..]] { for name in split(entries(dir), '\n') { if ends_with(name, ".part") { abort(name); } } }
            if conflict == "none" { has(load(first), "First"); has(load(last), "Last:One"); }
            else {
                if load(first) != "manual edits" || (conflict == "directory" && !is_dir(last)) { abort(dest); }
                has(err, dest); has(err, "already exists");
            }
        }
    }
}

fn navigation(s: Suite&) {
    for route in ["area", "mastery", "gem"] {
        for suffix in ["|export|--help", "|--help", ""] {
            let dir = s.folder();
            let out, err = s.run(str(route, suffix));
            if s.emit { continue; }
            let prefix = str("Usage: pypoe ", route, if suffix == "|export|--help" { " export" } else { " COMMAND ..." });
            if err.len > 0 || !starts_with(out, prefix) { abort(route); }
            if route == "gem" && suffix.len == 0 {
                has(out, trim(embed_file("../data/default-build")));
                for task in ["export", "inspect", "check"] { has(out, str("pypoe gem ", task)); }
                if entries(dir).len != 0 { abort(dir); }
            }
        }
    }
    for vector, i in ["config|get|langauge", "module|export|tagz", "table|fnid", "wiki|reveiw", "gem|chekc", "gem|check|--ptach"] {
        let hints = ["language", "tags", "pypoe table find", "pypoe wiki review", "pypoe gem check", "--patch"];
        let out, err = s.run(vector, 2);
        if !s.emit { if out.len > 0 { abort(out); } has(err, str("Did you mean '", hints[i], "'?")); }
    }
    for route in ["gem|export", "gem|inspect", "table|find", "start|item"] {
        let out, err = s.run(str(route, "|Ice|Nova"), 2);
        if !s.emit && route != "gem|inspect" { has(err, "Quote a name or search phrase"); }
        if starts_with(route, "gem|") { s.run(str(route, "|Ice Nova|--offline"), 1); }
    }
    for old, i in ["gem", "gem-audit", "source"] {
        let tasks = ["export", "check", "inspect"];
        let out, err = s.run(str("export|", old), 2);
        if !s.emit { if out.len != 0 { abort(out); } has(err, "invalid choice"); }
        s.run(str("gem|", tasks[i], "|--help"));
    }
    {
        let out, err = s.run("skill|export|--gem|Falling Thunder", 2);
        if !s.emit { if out.len != 0 { abort(out); } has(err, "use 'pypoe gem export NAME'"); }
    }
    {
        let out, err = s.run("wiki");
        if !s.emit { if err.len > 0 { abort(err); } for term in ["compare", "review", "publish", "verify"] { has(out, term); } }
    }
    for cmd, i in ["wiki|review", "wiki|publish|--sha256|4444444444444444444444444444444444444444444444444444444444444444", "wiki|publish|approval.json|--sha256|ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff|--patch|1.0.0.1"] {
        let hints = ["missing RUN", "missing APPROVAL", "unrecognized arguments: --patch"];
        let out, err = s.run(cmd, 2);
        if !s.emit { if out.len > 0 { abort(out); } has(err, hints[i]); }
    }
    {
        let path = str(s.folder(), "/options.conf");
        s.run(str("config|set|language|French|--config|", path));
        let home = s.folder();
        let out, err = s.run(str("config|get|language|--config|", path));
        if !s.emit && (out != "French\n" || err.len > 0 || !file_exists(path) || entries(home).len > 0) { abort(path); }
    }
    {
        let out, err = s.run("table|find|itemclases");
        let ignored, hint = s.run("table|export|ItemClases|--data-dir|missing", 1);
        if !s.emit { if out.len > 0 || err.len > 0 { abort("unknown table search"); } has(hint, "Did you mean ItemClasses.dat?"); }
    }
    {
        let home = s.folder();
        let out, err = s.run("");
        if !s.emit {
            if err.len > 0 || entries(home).len > 0 { abort(home); }
            let intro, rest, found = split_once(out, "\nCommands:\n");
            let listing, tail, ok = split_once(rest, "\nOptions:\n");
            if !found || !ok { abort(out); }
            let commands = ["start", "tui", "config", "unique", "item", "gem", "table", "skill", "mod", "passive", "area", "monster", "ascendancy", "mastery", "incursion", "map", "module", "batch", "build", "schema", "wiki", "site"];
            var seen: bool[>..] = [];
            seen.push_n(false, commands.len);
            for line in split(listing, '\n') {
                if !starts_with(line, "    ") { continue; }
                let fields = words(line);
                if fields.len == 0 { abort(line); }
                let idx = find_index(commands) { it == fields[0] };
                if idx < 0 { abort(line); }
                seen[idx] = true;
            }
            for hit in seen { if !hit { abort(listing); } }
        }
    }
}
