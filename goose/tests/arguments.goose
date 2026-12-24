import binary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import std;
import os;
import dictionary;
import testing from "../../tools/vendor/goose-test/testing";
import process from "../../tools/vendor/goose-test/process";

// Use the actual parser and stop at its dispatch boundary, including for
// commands that would require a network connection or could write files.
fn check_examples<T>(t: T&) {
    var count = 0;
    var index = 0;
    for line in split(embed_file("fixtures/guide-cases.tsv"), '\n') {
        if line.len == 0 { continue; }
        let label = str("example", index);
        index++;
        t.named(label) {
            let argv = split(line, '\t');
            var visited = false;
            run_cli(argv) { request =>
                if request.program != "pypoe tui" && command_info(request.program).children.len > 0 { t.fail(line); }
                if request.program == "pypoe wiki publish" || request.publish { t.fail(line); }
                visited = true;
                false
            };
            if !visited { t.fail(line); }
            t.truth(visited);
            count++;
        };
    }
    if count == 0 { t.fail("missing guide examples"); }
    t.truth(count > 0);
}

fn check_option<T>(t: T&, route: u8[:], flag: u8[:], options: u8[:], fallback: u8[:]) {
    let rule = command_info(str("pypoe ", route)).option_rule(flag);
    let ok = rule.found && rule.values == options && rule.fallback == fallback;
    if !ok { t.fail(str(route, " ", flag)); }
    t.truth(ok);
}

fn check_catalogue<T>(t: T&) {
    var routes = dictionary<const u8[:], bool> {};
    var index = 0;
    for line in split(embed_file("fixtures/route-cases.tsv"), '\n') {
        if line.len == 0 { continue; }
        let label = str("route", index);
        index++;
        t.named(label) {
            let path, expected, ok = split_once(line, '\t');
            let task = command_info(path);
            let valid = ok && routes.insert(path, true) && starts_with(task.text, str("Usage: ", path));
            if !valid { t.fail(line); }
            t.truth(valid);
            if task.local_options != expected {
                print(task.local_options);
                t.fail(line);
            }
            t.equal(task.local_options, expected);
        };
    }
    if routes.count != 41 { t.fail("public command count"); }
    t.equal(routes.count, 41);
    index = 0;
    for line in split(embed_file("../data/commands.tsv"), '\n') {
        let path, rest, ok = split_once(line, '\t');
        if !starts_with(path, "pypoe") { continue; }
        let label = str("command", index);
        index++;
        t.named(label) {
            let command = command_info(path);
            let mismatch = (command.children.len == 0 || path == "pypoe tui" || path == "pypoe") != routes.contains(path);
            if mismatch { t.fail(path); }
            t.truth(!mismatch);
            let missing_summary = command.children.len == 0 && command.summary.len == 0;
            if missing_summary { t.fail(path); }
            t.truth(!missing_summary);
        };
    }
    check_option(t, "unique export", "--format", "wikitext lua", "wikitext");
    check_option(t, "table export", "--format", "json parquet", "json");
    check_option(t, "gem check", "--format", "summary json", "summary");
    check_option(t, "map export", "--kind", "item series atlas", "item");
    for route in ["build verify", "table find", "tui table"] { check_option(t, route, "--game", "1 2", "2"); }
    for route in ["table export", "tui table"] { check_option(t, route, "--language", "", ""); }
    var choices: u8[>..] = [];
    for i in 50 { if i > 0 { choices.push(' '); } format(choices, i + 1); }
    check_option(t, "wiki publish", "--batch-size", choices, "25");
}

fn check_indexed_selection<T>(t: T&, topic: const u8[:]) {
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
        if r.program != str("pypoe ", topic, " export") || r.ids.len != 2 { t.fail(topic); }
        let empty: const u8[:][] = [];
        let request = WikiRequest { topic, 1, empty, r.ids, empty, empty, "", false };
        let options = RowOptions {};
        let rows = select_rows(table, request, options, "");
        let ok = rows.len == 2 && rows[0] == 1 && rows[1] == 0;
        if !ok { t.fail(topic); }
        visited = true;
        false
    };
    if !visited { t.fail(topic); }
    t.truth(visited);
}

fn test_indexed_selection(t: Test&) {
    check_indexed_selection(t, "mastery");
}

fn test_external_topics(t: Test&) {
    var list: u8[>..] = [];
    if !env("PYPOE_ARGUMENT_TOPICS", list) || list.len == 0 {
        t.skip("set PYPOE_ARGUMENT_TOPICS to newline-separated topics for indexed selection checks");
    }
    var count = 0;
    for line in split(list, '\n') {
        let topic = trim(line);
        if topic.len == 0 { continue; }
        let label = str("topic", count);
        count++;
        t.named(label) { check_indexed_selection(t, topic); };
    }
    if count == 0 { t.skip("no topics in PYPOE_ARGUMENT_TOPICS"); }
}

fn test_english_links(t: Test&) {
    for topic in ["item", "map"] {
        let argv = ["pypoe", topic, "export", "--no-english-file-links"];
        for n in [3, 4] {
            t.named(str(topic, "_", n)) {
                var visited = false;
                run_cli(argv[..n]) { request =>
                    let ok = request.english_links == (n == 3);
                    if !ok { t.fail(topic); }
                    visited = true;
                    false
                };
                if !visited { t.fail(topic); }
                t.truth(visited);
            };
        }
    }
}

fn test_parser_selectors(t: Test&) {
    t.cases(2) { i =>
        var visited = false;
        run_cli(["pypoe", "-q", "item", "export", "--id", "A", "--id=B"]) { r =>
            let ok = r.quiet && r.ids.len == 2 && r.ids[0] == "A" && r.ids[1] == "B";
            if !ok { t.fail("selector order"); }
            visited = true;
            false
        };
        if !visited { t.fail("selector order"); }
        t.truth(visited);
    };
}

fn test_unique_cluster(t: Test&) {
    var visited = false;
    run_cli(["pypoe", "unique", "export", "-qodraft.wiki", "--", "-qwLITERAL"]) { r =>
        let ok = r.quiet && r.output == "draft.wiki" && r.operands.len == 3 && r.operands[2] == "-qwLITERAL";
        if !ok { t.fail("cluster"); }
        visited = true;
        false
    };
    if !visited { t.fail("cluster"); }
    t.truth(visited);
}

fn test_gem_operand(t: Test&) {
    let actions = ["inspect", "export"];
    t.cases(actions.len) { i =>
        let action = actions[i];
        var visited = false;
        run_cli(["pypoe", "gem", action, "Ice Nova"]) { r =>
            let ok = r.gem.gem_query(r.program) == "Ice Nova";
            if !ok { t.fail("quoted operand"); }
            visited = true;
            false
        };
        if !visited { t.fail("quoted operand"); }
        t.truth(visited);
    };
}

fn test_english_file_links(t: Test&) {
    for topic in ["map", "item"] {
        t.named(str(topic, "_default")) {
            var visited = false;
            run_cli(["pypoe", topic, "export"]) { r =>
                let ok = r.english_links;
                if !ok { t.fail(topic); }
                visited = true;
                false
            };
            if !visited { t.fail(topic); }
            t.truth(visited);
        };
        t.named(str(topic, "_disabled")) {
            var visited = false;
            run_cli(["pypoe", topic, "export", "--no-english-file-links"]) { r =>
                let ok = !r.english_links;
                if !ok { t.fail(topic); }
                visited = true;
                false
            };
            if !visited { t.fail(topic); }
            t.truth(visited);
        };
    }
}

fn test_explicit_directories(t: Test&) {
    var visited = false;
    run_cli(["pypoe", "item", "find", "", "--data-dir", "."]) { r =>
        let ok = r.operands[2].len == 0 && r.data_dir == ".";
        if !ok { t.fail("explicit current directory"); }
        visited = true;
        false
    };
    if !visited { t.fail("explicit current directory"); }
    t.truth(visited);
    visited = false;
    run_cli(["pypoe", "build", "verify", "--cache-dir", "."]) { r =>
        let ok = r.cache == ".";
        if !ok { t.fail("cache directory"); }
        visited = true;
        false
    };
    if !visited { t.fail("cache directory"); }
    t.truth(visited);
    visited = false;
    run_cli(["pypoe", "wiki", "compare", "--live", "--state-dir", "."]) { r =>
        let ok = r.state == ".";
        if !ok { t.fail("state directory"); }
        visited = true;
        false
    };
    if !visited { t.fail("state directory"); }
    t.truth(visited);
}

fn test_home_expansion(t: Test&) {
    var home: u8[>..] = [];
    let have_home = env("HOME", home);
    var visited = false;
    run_cli(["pypoe", "gem", "inspect", "Ice Nova", "--article", "~/article.txt", "-o", "~/report.json"]) { r =>
        let ok = have_home && local_path(r.gem.article) == str(home, "/article.txt") && local_path(r.output) == str(home, "/report.json");
        if !ok { t.fail("home expansion"); }
        visited = true;
        false
    };
    if !visited { t.fail("home expansion"); }
    t.truth(visited);
}

fn test_catalogue(t: Test&) {
    check_catalogue(t);
}

fn test_examples(t: Test&) {
    check_examples(t);
}

fn run_modifier<T>(t: T&, exe: u8[:], client: u8[:], dir: u8[:], extra: const (const u8[:])[:]) -> u8[>..] {
    var argv: (const u8[:])[>..] = [exe[..], "mod", "export", "--offline", "--game", "1", "--data-dir", client[..]];
    argv.append(extra);
    var home = str("HOME=", dir);
    var profile = str("USERPROFILE=", dir);
    var data = str("APPDATA=", dir);
    var environment: (const u8[:])[>..] = ["LANG=C.UTF-8", home[..], profile[..], data[..]];
    let out, _ = t.expect(argv[..], ProcessOptions { cwd: dir, limit: 262144, environment: environment[..] }, 0);
    return out;
}

fn test_modifiers(t: Test&) {
    var client: u8[>..] = [];
    if !env("PYPOE_TEST_CLIENT", client) || client.len == 0 {
        t.skip("set PYPOE_TEST_CLIENT to a PoE 1 client directory to run modifier exports");
    }
    var manifest: u8[>..] = [];
    if !read_file(str(client, "/manifest.json"), manifest) || find(manifest, "3.30.0.9.2") < 0 {
        t.skip("modifier export checks require a PoE 1 client manifest containing 3.30.0.9.2");
    }
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 {
        t.skip("set PYPOE_TEST_REPO to the repository root to run modifier exports");
    }
    let exe = str(repo, "/.cache/goose/pypoe");
    if !file_exists(exe) {
        t.skip("modifier export checks require built .cache/goose/pypoe");
    }
    let draft_dir = t.sandbox();
    let file = str(draft_dir, "/draft.txt");
    var draft_args: (const u8[:])[>..] = ["--id", "Strength1", "-o", file[..]];
    run_modifier(t, exe, client, draft_dir, draft_args[..]);
    var raw: u8[>..] = [];
    if !read_file(file, raw) { t.fail(file); }
    t.truth(file_exists(file));
    var draft: u8[>..] = [];
    format_replaced(draft, raw, "\r\n", "\n");
    let digest = content_digest(draft);
    if digest != "30a03a8ce6f63e0fbeba6a83e013e5332bbac82054c48369ee7e8f0106c2877f" { t.fail(file); }
    t.equal(digest, "30a03a8ce6f63e0fbeba6a83e013e5332bbac82054c48369ee7e8f0106c2877f");
    let alt_dir = t.sandbox();
    var alt_args: (const u8[:])[>..] = ["--id", "UniqueJewelAlternateTreeInRadiusVaal", "--id", "UniqueJewelAlternateTreeAbyssMurderous"];
    let alt = run_modifier(t, exe, client, alt_dir, alt_args[..]);
    t.contains(alt, "sacrificed in the name of &lt;random Historical Figure&gt;");
    t.contains(alt, "souls in the thrall of &lt;random Historical Figure&gt;");
    for id in ["Strength1", "MonsterCriticals1"] {
        t.named(id) {
            let dir = t.sandbox();
            var page_args: (const u8[:])[>..] = ["--id"];
            page_args.push(id);
            let page = run_modifier(t, exe, client, dir, page_args[..]);
            let expected = if id == "Strength1" {
                "+(8-12) to [[Strength]]"
            } else {
                "300% increased Global [[Critical Strike Chance]] (Hidden)<br>+65% to Global [[Critical Strike Multiplier]] (Hidden)"
            };
            var count = 0;
            for line in split(page, '\n') {
                let field, text, ok = split_once(line, '=');
                if ok && trim(field) == "|stat_text" {
                    count++;
                    if trim(text) != expected { t.fail(line); }
                    t.equal(trim(text), expected);
                }
            }
            if count != 1 { t.fail(id); }
            t.equal(count, 1);
        };
    }
}

// Search accepts normalized spellings. Export lookup uses the stricter folded key.
fn check_search<T>(t: T&, choices: Choice[:], count: i64, query: u8[:], expected: const u8[:][:]) {
    t.named(query) {
        let hits = search(choices, count, query);
        t.equal(hits.len, expected.len);
        for hit, i in hits { t.equal(choices[hit.index].name, expected[i]); }
    };
}

fn test_name_search(t: Test&) {
    let levels = [Choice { "Level 10", 0, "level 10" }, Choice { "Level 2", 1, "level 2" }, Choice { "Spark", 2, "spark" }];
    check_search(t, levels, 3, "lev", ["Level 2", "Level 10"]);
    t.named("sparc") {
        t.equal(search(levels, 3, "sparc").len, 0);
        t.contains(suggestion(levels, "sparc"), "Did you mean Spark");
    };
    let items = [Choice { "Shortbow", 0, "shortbow" }, Choice { "Two-Stone Ring", 1, "two-stone ring" }, Choice { "Prospero's Coin", 2, "prospero's coin" }];
    check_search(t, items, 3, "short bow", ["Shortbow"]);
    check_search(t, items, 3, "two stone", ["Two-Stone Ring"]);
    check_search(t, items, 3, "prosperos", ["Prospero's Coin"]);
    let bows = [Choice { "Got Short Bow", 0, "got short bow" }, Choice { "Short-Bow", 1, "short-bow" }, Choice { "Shortbow Ring", 2, "shortbow ring" }];
    check_search(t, bows, 3, "Short Bow", ["Short-Bow", "Got Short Bow"]);
    let aliases = [Choice { "Old Name II", 0, "old name ii" }, Choice { "New", 1, "new" }, Choice { "Old-Name", 1, "old-name" }];
    check_search(t, aliases, 2, "Old Name", ["New", "Old Name II"]);
}

fn test_table_search(t: Test&) {
    let choices = [Choice { "BaseItems.dat", 0, "baseitems.dat" }, Choice { "Items.dat", 1, "items.dat" }];
    let hits = search(choices, 2, "items", true);
    t.equal(hits.len, 2);
    t.equal(hits[0].index, 1);
    t.equal(hits[1].index, 0);
    t.equal(search(choices, 2, "items")[0].index, 0, "non-table search keeps natural order");
}

// The CLI owns one output transaction per process, so the matrix is serial.
fn test_json_batches(t: Test&) {
    let fixture = embed_file("fixtures/json-batches.br");
    let length, ok = binary::read_u32le(fixture, 0);
    var reference: u8[>..] = [];
    t.truth(ok && storage::brotli(fixture[4..], length, reference));
    let parts = split(reference, "\n---\n");
    let columns = game::layout("Name:ref|string", 4);
    for variant in 8 {
        let compact = variant < 4;
        let named = variant % 4 >= 2;
        let ascii = variant % 2 == 1;
        let label = str("compact=", compact, ",objects=", named, ",ascii=", ascii);
        t.named(label) {
            let opts = TableOptions { game_id: 1, parquet: false, compact: compact, objects: named, ascii_only: ascii, virtual: true, lengths: true };
            let path = str(t.sandbox(), "/batch", variant, ".json");
            t.equal(begin_tables(terminated(path), 0), 1);
            let slot = variant / 2 * 4;
            for size in [0, 1, 512, 513] {
                var raw:  u8[>..] = [];
                var tail: u8[>..] = [0xbb; 8];
                binary::write_u32le(raw, size as u32);
                for i in size {
                    binary::write_u32le(raw, tail.len as u32);
                    each_utf8(str("\"波\" \\ ", i, "\nÅ")) { cp => binary::write_u16le(tail, cp as u16); };
                    binary::write_u32le(tail, 0);
                }
                raw.append(tail);
                let table = game::open_dat(raw, columns, 4);
                t.equal(table.count, size);
                // The in-memory Python fixtures have no physical record length.
                write_json_table(table, str("Rows", size, ".dat"), parts[slot], parts[slot + 1], 0, opts, size == 0);
            }
            output(if compact { "]" } else { "\n]" });
            t.equal(finish_tables(), 1);
            t.file_equal(path, parts[slot + 2 + variant % 2]);
        };
    }
}

fn test_table_selection(t: Test&) {
    let specs = [game::TableSpec { "TestSpec.dat", 0, "" }, game::TableSpec { "Other.dat", 0, "" }];
    var names: u8[>..] = [];
    for path in ["Data/TestSpec.datc64", "Data\\TestSpec.datc64"] {
        t.named(path) {
            let selected = selection(specs, ["TestSpec.dat", path, path, "TestSpec.dat"], false, names);
            t.equal(selected.len, 1);
            t.equal(selected[0].spec.name, "TestSpec.dat");
            t.equal(selected[0].path, "Data/TestSpec.datc64");
        };
    }
    let all_tables = selection(specs, [], true, names);
    t.equal(all_tables.len, 2);
    for table, i in all_tables { t.equal(table.path, specs[i].name); }
}

fn test_common_selections(t: Test&) {
    for topic in ["mod", "area", "mastery"] {
        for selector, i in ["Exact Name", "--id|ExampleId", "--rows|5|10", "--all"] {
            t.named(str(topic, "_", i)) {
                let args = str("pypoe|", topic, "|export|", selector);
                var visited = false;
                run_cli(split(args, '|')) { r =>
                    t.equal(r.program, str("pypoe ", topic, " export"));
                    t.equal(r.topic, topic);
                    t.equal(r.game_id, if topic == "mastery" { 1 } else { 2 });
                    t.equal(r.operands.len, if i == 0 { 3 } else { 2 });
                    if i == 0 { t.equal(r.operands[2], "Exact Name"); }
                    t.equal(r.ids.len, if i == 1 { 1 } else { 0 });
                    if i == 1 { t.equal(r.ids[0], "ExampleId"); }
                    t.equal(r.rows.start, if i == 2 { 5 } else { 0 });
                    t.equal(r.rows.stop, if i == 2 { 10 } else { 0 });
                    t.equal(r.every, i == 3);
                    visited = true;
                    false
                };
                t.truth(visited);
            };
        }
    }
}

fn test_gem_source_defaults(t: Test&) {
    for action in ["check", "inspect", "export"] {
        t.named(action) {
            for explicit in [false, true] {
                let args = str("pypoe|gem|", action, if action == "check" { "" } else { "|Ice Nova" }, if explicit { "|--patch|2.0.0.1|-o|target" } else { "" });
                var visited = false;
                run_cli(split(args, '|')) { r =>
                    t.equal(r.patch, if explicit { "2.0.0.1" } else { "" });
                    t.equal(r.output, if explicit { "target" } else { "-" });
                    visited = true;
                    false
                };
                t.truth(visited);
            }
        };
    }
}

fn test_windowed_json(t: Test&) {
    // Tiny windows force row, list and UTF-16 boundaries within the fixture.
    let fields = game::layout("Label:ref|string Names:ref|list|ref|string", 4);
    var data: u8[>..] = [];
    binary::write_u32le(data, 4);
    for i in [8, 24, 8, 24] {
        binary::write_u32le(data, i as u32);
        binary::write_u32le(data, 2);
        binary::write_u32le(data, 40);
    }
    data.push_n(0xbb, 8);
    for s in ["ABC🌹D", "長名字abc"] {
        formats::encode_utf16le(s, data, false);
        binary::write_u32le(data, 0);
    }
    binary::write_u32le(data, 24);
    binary::write_u32le(data, 8);
    let path = str(t.sandbox(), "/window.dat");
    t.truth(write_file(path, data));
    let memory = game::open_dat(data, fields, 4);
    let file = dat_open(terminated(path));
    t.truth(file >= 0);
    var stream = WindowDat { file, dat_size(file), fields, 4, 12 };
    t.truth(stream.open_rows());
    t.equal(stream.count, 4);
    let opts = TableOptions { 1, false, false, true, true, true, false };
    let expected = str(path, ".expected");
    let actual = str(path, ".actual");
    t.equal(begin_tables(terminated(expected), 0), 1);
    write_json_table(memory, "Example", "[]", "[]", 12, opts, true);
    t.equal(finish_tables(), 1);
    t.equal(begin_tables(terminated(actual), 0), 1);
    write_json_table(stream, "Example", "[]", "[]", 12, opts, true);
    t.equal(finish_tables(), 1);
    dat_close(file);
    var raw: u8[>..] = [];
    t.truth(read_file(expected, raw));
    t.file_equal(actual, raw);
}

fn test_windowed_payload(t: Test&) {
    let fields = game::layout("Values:ref|list|int Label:ref|string", 8);
    var data: u8[>..] = [];
    binary::write_u32le(data, 3);
    for count in [4, -1, 0x7fffffffffffffff] {
        binary::write_i64le(data, count);
        binary::write_i64le(data, 8);
        binary::write_i64le(data, 24);
    }
    data.push_n(0xbb, 8);
    for i in 4 { binary::write_i32le(data, i as i32); }
    let label = "This string spans many tiny pages 🌹";
    formats::encode_utf16le(label, data, false);
    binary::write_u32le(data, 0);
    let path = str(t.sandbox(), "/values.datc64");
    t.truth(write_file(path, data));
    let fd = dat_open(terminated(path));
    t.truth(fd >= 0);
    var table = WindowDat { fd, dat_size(fd), fields, 8, 7 };
    t.truth(table.open_rows());
    let list, valid = table.list(0, fields[0]);
    t.truth(valid);
    let text, ok = table.string_at(24);
    t.truth(ok);
    t.equal(text, label);
    for i in 4 { t.equal(list.integer(i), i); }
    for row in [1, 2] {
        let values, found = table.list(row, fields[0]);
        t.is_false(found);
    }
    for offset in [-1, 7, data.len, 0x7fffffffffffffff] {
        let invalid, found = table.string_at(offset);
        t.is_false(found);
    }
    var truncated = WindowDat { fd, data.len - 1, fields, 8, 7 };
    t.truth(truncated.open_rows());
    let partial, complete = truncated.string_at(24);
    t.is_false(complete);
    var short = WindowDat { fd, 83, fields, 8, 7 };
    t.is_false(short.open_rows());
    dat_close(fd);
}

fn test_digest_adapter(t: Test&) {
    let path = str(t.sandbox(), "/index");
    var data: u8[>..] = [];
    data.push_n('a', 1000000);
    t.truth(write_file(path, data));
    let expected = "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0";
    t.equal(index_digest(path), expected);
    t.equal(content_digest(data), expected);
    var digest: u8[32] = [0; 32];
    t.equal(file_sha256(terminated(path), digest[..], data.len - 1), 0);
    t.equal(file_sha256(terminated(path), digest[..], data.len), 1);
    t.equal(hex_digest(digest), expected);
    t.equal(content_sha256(data, digest[..31]), 0);
    t.equal(content_digest(""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
}

fn test_browser_drafts(t: Test&) {
    var data: u8[>..] = [];
    browser_string(data, "</script>\n\"θ\"");
    t.equal(data[..], "\"\\u003c/script>\\n\\\"θ\\\"\"");
    let page = browser_page();
    t.contains(page, "{{Item\\n|name = Widowhail\\n");
    t.contains(page, "The Dancing Mirage");
    t.contains(page, "Vow of Naoma");
    t.contains(page, "Review before publishing");
}

fn test_browser_sources(t: Test&) {
    var data: u8[>..] = [];
    browser_row(data, "Ice Nova", "Active Skill Gem", "Nova", "Check <level>", "{{Item}}", "Ice Nova - review.wiki");
    t.contains(data, "Check \\u003clevel>");
    t.contains(data, "{{Item}}\\n");
    t.contains(data, "Ice Nova - review.wiki");
    var batch = GemBatch {};
    projection_failed(batch, "Failed", "ID", "Gem", "bad");
    var jobs: GemFile[>..] = [];
    t.truth(gem_jobs(batch, jobs) == 0 && jobs.len == 0);
}

fn test_workspace_sources(t: Test&) {
    for value in ["1", "1.2/3", "../4", "1..2", "1.2.", ".1.2", "1.2?", "2.0%00"] { t.truth(!workspace_build(value)); }
    t.truth(workspace_build("1.0.0.5.3"));
    t.truth(bundle_path_ok("Folders/data/00/balance.datc64"));
    for value in ["../escape", "/absolute", "dir/../bad", "x?url", "x%2f", "foo\\bar"] { t.truth(!bundle_path_ok(value)); }
}

fn test_download_plan(t: Test&) {
    t.truth(bundle_path_ok("Folders/items with spaces.bundle.bin"));
    t.equal(bundle_url(1, "3.2", "a b.bundle.bin")[..], "https://patch.poecdn.com/3.2/Bundles2/a%20b.bundle.bin");
    t.equal(bundle_url(2, "1.2", "_.index.bin")[..], "https://patch-poe2.poecdn.com/1.2/Bundles2/_.index.bin");
    let feed = "{\"games\":{\"poe1\":\"3.2\",\"poe2\":\"1.2\"}}";
    t.equal(feed_patch(1, feed)[..], "3.2");
    t.equal(feed_patch(2, feed)[..], "1.2");
    for bad in ["{}", "{\"games\":{\"poe2\":\"1.2/3\"}}", "{\"games\":{\"poe1\":\"3.2\"}}", "not json"] { t.empty(feed_patch(2, bad)); }
}

fn test_batch_pages(t: Test&) {
    t.equal(batch_title("Modifier:", "a_b__c___d-~")[..], "Modifier:a~b~~c~-3~d---~");
    t.equal(batch_filename(42, " ../a:/b. ")[..], "00042__a_b.wiki");
    let directory = t.sandbox();
    var job = BatchPages { directory: directory, offset: 9 };
    job.add_batch_page("Modifier:", "A", "θ", "check", true);
    job.add_batch_page("Passive Skill:", "B", "", "no name", false);
    t.equal(job.skipped, 1); t.equal(job.pages, 1);
    t.equal(job.manifest[..], "{\"title\": null, \"file\": \"00010_Modifier_A.wiki\", \"text_bytes\": 2, \"draft_name\": \"Modifier:A\", \"review\": \"check\"}\n");
    t.equal(job.stream.len, 10); t.equal(job.stream[0], 0); t.equal(job.stream[4], 2);
    let target = str(job.directory, "/00010_Modifier_A.wiki");
    t.truth(batch_create(terminated(target), "replacement") == 0);
    var body = str(""); t.truth(read_file(target, body)); t.equal(body[..], "θ");
}

fn test_native_batch_entry(t: Test&) {
    let directory = t.sandbox();
    var job = BatchPages { directory: directory, offset: 0 };
    job.add_batch_entry("Name_with_under", "", "", false);
    job.add_batch_entry("Monster:Local", "μ", "verify", true);
    t.equal(job.pages, 2); t.equal(job.local, 1); t.equal(job.held, 1);
    t.equal(job.skipped, 0); t.equal(job.blocked, 0);
    t.contains(job.manifest[..], "\"title\": \"Name_with_under\"");
    t.contains(job.manifest[..], "\"text_bytes\": 0");
    t.equal(job.stream.len, 33);
}

fn test_batch_title_snapshot_keys(t: Test&) {
    t.equal(batch_key("  ::Template:éclair_sombre", 2)[..], "Template:Éclair sombre");
    t.equal(batch_key("  ßeite  eins  ", 2)[..], "SSeite eins");
    t.equal(batch_key(" :: :foo", 2)[..], ":foo");
    t.equal(batch_key("mastery:test", 1)[..], "Mastery:Test");
    t.equal(batch_key("mastery:test", 2)[..], "Mastery:test");
}

fn test_snapshot_counts_do_not_change_rendered_titles(t: Test&) {
    let dir = t.sandbox();
    t.write_fixture(dir,"titles.json","{\"items\":[\"aegis__Aurora\",\"New title\",\"Skill:Blocked\"],\"module\":\"module:game/gem tags\"}");
    var data=str(""); var known=dictionary<const u8[:],bool>{};
    batch_snapshot(str(dir,"/titles.json"),2,data,known);
    var job=BatchPages { directory:dir, offset:0 }; job.titles .= known;
    for name in ["Aegis Aurora","Module:Game/gem_tags","New Title","Skill:Blocked"] {
        job.add_batch_entry(name,"draft","",false); t.contains(job.manifest[..],str("\"title\": \"",name,"\""));
    }
    t.equal(job.pages,4); t.equal(job.created,1); t.equal(job.updated,2); t.equal(job.blocked,1);
}
