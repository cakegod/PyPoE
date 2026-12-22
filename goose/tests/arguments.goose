import binary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import main from "..";
import std;
import runner from "./runner";
import os;
import dictionary;

// Use the actual parser and stop at its dispatch boundary, including for
// commands that would require a network connection or could write files.
fn examples() {
    var count = 0;
    for line in split(embed_file("fixtures/guide-cases.tsv"), '\n') {
        if line.len == 0 { continue; }
        let argv = split(line, '\t');
        var visited = false;
        run_cli(argv) { request =>
            if request.program != "pypoe tui" && command_info(request.program).children.len > 0 { abort(line); }
            if request.program == "pypoe wiki publish" || request.publish { abort(line); }
            visited = true;
            false
        };
        if !visited { abort(line); }
        count++;
    }
    if count == 0 { abort("missing guide examples"); }
}

fn catalogue() {
    var routes = dictionary<const u8[:], bool> {};
    for line in split(embed_file("fixtures/route-cases.tsv"), '\n') {
        if line.len == 0 { continue; }
        let path, expected, ok = split_once(line, '\t');
        let task = command_info(path);
        if !ok || !routes.insert(path, true) || !starts_with(task.text, str("Usage: ", path)) { abort(line); }
        if task.local_options != expected { print(task.local_options); abort(line); }
    }
    if routes.count != 41 { abort("public command count"); }
    for line in split(embed_file("../data/commands.tsv"), '\n') {
        let path, rest, ok = split_once(line, '\t');
        if !starts_with(path, "pypoe") { continue; }
        let command = command_info(path);
        if (command.children.len == 0 || path == "pypoe tui" || path == "pypoe") != routes.contains(path) { abort(path); }
        if command.children.len == 0 && command.summary.len == 0 { abort(path); }
    }
    fn check(route: u8[:], flag: u8[:], options: u8[:], fallback: u8[:]) {
        let rule = command_info(str("pypoe ", route)).option_rule(flag);
        if !rule.found || rule.values != options || rule.fallback != fallback { abort(str(route, " ", flag)); }
    }
    check("unique export", "--format", "wikitext lua", "wikitext");
    check("table export", "--format", "json parquet", "json");
    check("gem check", "--format", "summary json", "summary");
    check("map export", "--kind", "item series atlas", "item");
    for route in ["build verify", "table find", "tui table"] { check(route, "--game", "1 2", "2"); }
    for route in ["table export", "tui table"] { check(route, "--language", "", ""); }
    var choices: u8[>..] = [];
    for i in 50 { if i > 0 { choices.push(' '); } format(choices, i + 1); }
    check("wiki publish", "--batch-size", choices, "25");
}

fn main() {
    let routes = args();
    if routes.len > 1 && routes[1] == "--modifiers" { modifiers(routes.len == 2); return; }
    if routes.len == 2 && routes[1] == "--examples" { narrow_examples(); return; }
    if routes.len > 1 && routes[1] == "--parse-only" {
        run_cli(routes[1..]) { request => false };
        return;
    }
    // Run unsupported selectors explicitly while their CLI implementations are pending.
    if routes.len > 1 { for topic in routes[1..] { indexed_selection(topic); } return; }
    indexed_selection("mastery");
    for topic in ["item", "map"] {
        let argv = ["pypoe", topic, "export", "--no-english-file-links"];
        for n in [3, 4] {
            var visited = false;
            run_cli(argv[..n]) { request =>
                if request.english_links != (n == 3) { abort(topic); }
                visited = true; false
            };
            if !visited { abort(topic); }
        }
    }
    catalogue();
    examples();
    for i in 2 {
        run_cli(["pypoe", "-q", "item", "export", "--id", "A", "--id=B"]) { r =>
            if !r.quiet || r.ids.len != 2 || r.ids[0] != "A" || r.ids[1] != "B" { abort("selector order"); }
            false
        };
    }
    run_cli(["pypoe", "unique", "export", "-qodraft.wiki", "--", "-qwLITERAL"]) { r =>
        if !r.quiet || r.output != "draft.wiki" || r.operands.len != 3 || r.operands[2] != "-qwLITERAL" { abort("cluster"); }
        false
    };
    for action in ["inspect", "export"] {
        run_cli(["pypoe", "gem", action, "Ice Nova"]) { r =>
            if r.gem.gem_query(r.program) != "Ice Nova" { abort("quoted operand"); }
            false
        };
    }
    for topic in ["map", "item"] {
        run_cli(["pypoe", topic, "export"]) { r => if !r.english_links { abort(topic); } false };
        run_cli(["pypoe", topic, "export", "--no-english-file-links"]) { r => if r.english_links { abort(topic); } false };
    }
    run_cli(["pypoe", "item", "find", "", "--data-dir", "."]) { r =>
        if r.operands[2].len != 0 || r.data_dir != "." { abort("explicit current directory"); }
        false
    };
    run_cli(["pypoe", "build", "verify", "--cache-dir", "."]) { r => if r.cache != "." { abort("cache directory"); } false };
    run_cli(["pypoe", "wiki", "compare", "--live", "--state-dir", "."]) { r => if r.state != "." { abort("state directory"); } false };
    run_cli(["pypoe", "gem", "inspect", "Ice Nova", "--article", "~/article.txt", "-o", "~/report.json"]) { r =>
        var home: u8[>..] = [];
        if !env("HOME", home) || local_path(r.gem.article) != str(home, "/article.txt") || local_path(r.output) != str(home, "/report.json") { abort("home expansion"); }
        false
    };
}

fn indexed_selection(topic: const u8[:]) {
    let fields = game::layout("Id:ref|string", 8);
    var data: u8[>..] = [];
    binary::write_u32le(data, 2);
    binary::write_i64le(data, 8);
    binary::write_i64le(data, 14);
    data.resize(data.len + 8, 0xbb);
    for id in "AB" { data.push(id); data.resize(data.len + 5, 0); }
    let table = game::open_dat(data, fields, 8);
    var visited = false;
    run_cli(["pypoe", topic, "export", "--id", "B", "--id", "A"]) { r =>
        if r.program != str("pypoe ", topic, " export") || r.ids.len != 2 { abort(topic); }
        let empty: const u8[:][] = [];
        let request = WikiRequest { topic, 1, empty, r.ids, empty, empty, "", false };
        let options = RowOptions {};
        let rows = select_rows(table, request, options, "");
        if rows.len != 2 || rows[0] != 1 || rows[1] != 0 { abort(topic); }
        visited = true;
        false
    };
    if !visited { abort(topic); }
}

// Parse the copyable commands emitted by the real CLI. The examples use
// bare words and whole quoted arguments, never shell expansion.
fn narrow_examples() {
    var page: u8[>..] = [];
    read_stdin(page);
    var count = 0;
    for line in split(page, '\n') {
        if !starts_with(line, "  pypoe ") { continue; }
        var argv: const u8[:][>..] = [];
        var rest = trim(line);
        while rest.len > 0 {
            let quote = rest[0] == '"' || rest[0] == '\'';
            let boundary = if quote { rest[0] } else { ' ' };
            if quote { rest = rest[1..]; }
            let part, tail, found = split_once(rest, boundary);
            if quote && (!found || (tail.len > 0 && tail[0] != ' ')) { abort(line); }
            argv.push(part);
            rest = trim(tail);
        }
        var seen = false;
        run_cli(argv) { request =>
            if request.publish || request.program == "pypoe wiki publish" { abort(line); }
            if request.program != "pypoe tui" && command_info(request.program).children.len > 0 { abort(line); }
            if starts_with(trim(line), "pypoe build download --patch") && (argv.len < 5 || argv[4] != trim(embed_file("../data/default-build"))) { abort(line); }
            seen = true;
            false
        };
        if !seen { abort(line); }
        count++;
    }
    if count == 0 { abort("no copyable help examples"); }
}

fn modifiers(emit: bool) {
    var client: u8[>..] = [];
    var root:   u8[>..] = [];
    if !env("PYPOE_TEST_ROOT", root) || !env("PYPOE_TEST_CLIENT", client) { return; }
    var manifest: u8[>..] = [];
    if !read_file(str(client, "/manifest.json"), manifest) || find(manifest, "3.30.0.9.2") < 0 { return; }
    var s = Suite { root, emit };
    let prefix = str("mod|export|--offline|--game|1|--data-dir|", client, "|--id|");
    let file = str(s.folder(), "/draft.txt");
    s.run(str(prefix, "Strength1|-o|", file));
    let alt, _ = s.run(str(prefix, "UniqueJewelAlternateTreeInRadiusVaal|--id|UniqueJewelAlternateTreeAbyssMurderous"));
    if !emit {
        var draft: u8[>..] = [];
        format_replaced(draft, load(file), "\r\n", "\n");
        if content_digest(draft) != "30a03a8ce6f63e0fbeba6a83e013e5332bbac82054c48369ee7e8f0106c2877f" { abort(file); }
        has(alt, "sacrificed in the name of &lt;random Historical Figure&gt;");
        has(alt, "souls in the thrall of &lt;random Historical Figure&gt;");
    }
    for id, i in ["Strength1", "MonsterCriticals1"] {
        let page, _ = s.run(str(prefix, id));
        if !emit {
            let expected = if i == 0 { "+(8-12) to [[Strength]]" } else { "300% increased Global [[Critical Strike Chance]] (Hidden)<br>+65% to Global [[Critical Strike Multiplier]] (Hidden)" };
            var count = 0;
            for line in split(page, '\n') {
                let field, text, ok = split_once(line, '=');
                if ok && trim(field) == "|stat_text" { count++; if trim(text) != expected { abort(line); } }
            }
            if count != 1 { abort(id); }
        }
    }
}
