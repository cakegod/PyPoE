import os;
import std;

extern fn working_directory(out: u8[:]) -> i64;

fn ask(prompt: u8[:], fallback: u8[:] = "") -> u8[>..] {
    write_stderr(str(prompt, " "));
    var line: u8[>..] = [];
    let ok = read_line(line);
    let value = trim(line);
    let command = folded(value);
    if !ok || command == "q" || command == "quit" {
        write_stderr("Cancelled. No draft saved.\n");
        exit(0);
    }
    if command == "back" { return str("back"); }
    if value.len == 0 { return str(fallback); }
    return str(value);
}

fn menu() -> const u8[:] {
    write_stderr("  1  Unique item  Widowhail (included)\n  2  Base item    Crude Bow (game data)\n  3  Gem          Ice Nova (game data)\n");
    loop {
        let answer = folded(ask("\nChoose 1-3 [1]", "1"));
        if answer == "1" || answer == "unique" { return "unique"; }
        if answer == "back" { continue; }
        if answer == "2" || answer == "item" { return "item"; }
        if answer == "3" || answer == "gem" { return "gem"; }
        write_stderr("Enter a number from 1 to 3, or q to quit.\n");
    }
}

fn pick(choices: Choice[:], count: i64, initial: u8[:], example: u8[:] = "Widowhail", resource: u8[:] = "unique item") -> i64 {
    var query: u8[>..<] = [];
    query.append(initial);
    loop {
        if query.len == 0 { query.append(ask(str("Name or part of a name [", example, "]"), example)); }
        if query == "back" { return -1; }
        let hits = search(choices, count, query);
        if hits.len == 0 {
            let hint = suggestion(choices[..count], query);
            write_stderr(str("No ", resource, " names match '", query, "'.", if hint.len > 0 { hint } else { " Try a shorter search or omit it." }, "\n"));
            query.resize(0);
            query.append(ask("Search again"));
            continue;
        }
        let key = folded(query);
        for hit in hits { if hits.len == 1 || choices[hit.index].key == key { return hit.index; } }
        var offset = 0;
        loop {
            let end = min(offset + 8, hits.len);
            let more = end < hits.len;
            if more || offset > 0 { write_stderr(str("Matches ", offset + 1, "-", end, " of ", hits.len, "\n")); }
            for i in end - offset { write_stderr(str("  ", i + 1, "  ", choices[hits[offset + i].index].name, "\n")); }
            let answer = ask(str("Pick a number or type a new search.", if more { " Enter for more." } else { "" }));
            if answer == "back" && offset > 0 { offset -= 8; continue; }
            if answer.len == 0 && more { offset += 8; continue; }
            if answer.len == 1 && answer[0] > '0' && answer[0] <= '0' + end - offset {
                return hits[offset + answer[0] - '1'].index;
            }
            if (all(answer) { digit(it) }) {
                write_stderr(str("Choose 1 to ", end - offset, ", type a new search or enter back.\n"));
                continue;
            }
            query.resize(0);
            if answer != "back" { query.append(answer); }
            break;
        }
    }
}

fn fresh(name: u8[:], folder: u8[:]) -> u8[>..] {
    let stem = str(folder, if folder.len > 0 && !ends_with(folder, "/") { "/" } else { "" }, filename(name));
    var number = 1;
    loop {
        let suffix: u8[>..] = if number == 1 { str("") } else { str(" (", number, ")") };
        let path = str(stem, suffix, ".wiki");
        if destination_state(terminated(path), terminated("")) <= 0 { return str(path); }
        number++;
    }
}

fn destination<F>(name: const u8[:], topic: const u8[:]) -> bool {
    let target = fresh(name, "");
    var cwd: u8[4096] = [0; 4096];
    let len = working_directory(cwd);
    if len < 0 { fail("Cannot determine current directory."); }
    write_stderr(str("\nSelected ", name, "\nSave in ", cwd[..len], "\n"));
    loop {
        let answer = ask(str("File name, folder, full path or - to print [", target, "]"), target);
        if answer == "back" { return false; }
        var value = answer[..];
        if value.len >= 2 && (value[0] == '"' || value[0] == '\'') && value[0] == value[value.len - 1] { value = value[1..value.len - 1]; }
        if trim(value).len == 0 || find(value, "://") >= 0 || starts_with(value, "//") || starts_with(value, "\\\\") || (any(value) { it < 32 || it == 127 }) {
            write_stderr("Choose a local file or folder.\n");
            continue;
        }
        let local = local_path(value);
        let path: u8[>..] = if is_dir(local) { fresh(name, local) } else { str(local) };
        if path != "-" {
            let state = destination_state(terminated(path), terminated(""));
            if state < 0 { write_stderr("A parent is not a folder. Choose a different path.\n"); continue; }
            if state > 0 { write_stderr(str(path, " already exists. Choose a new name to keep your old draft.\n")); continue; }
        }
        F(path);
        if path != "-" {
            if !starts_with(path, "/") { write_stderr(str("Saved ", cwd[..len], "/")); } else { write_stderr("Saved "); }
            write_stderr(str(path, "\nOpen it in a text editor. Copy the text into the wiki editor and choose Show preview.\n"));
        }
        write_stderr(str("Print this draft again with pypoe ", topic, " export "));
        if starts_with(name, "-") { write_stderr("-- "); }
        if (all(name) { ascii::is_alnum(it) || contains("_@%+=:,./-", it) }) { write_stderr(name); }
        else {
            var quoted: u8[>..] = [];
            format_replaced(quoted, name, "'", "'\"'\"'");
            write_stderr(str("'", quoted, "'"));
        }
        write_stderr("\n");
        return true;
    }
}

fn guide(choices: Choice[:], records: json::Node&[:], args: const u8[:][:], source: Selection&, offline: bool) {
    write_stderr("PoE 2 wiki drafts\nCreate a local infobox. Nothing is published.\nType back to go back or q to quit.\n\n");
    var show_menu = args.len == 0;
    var first = true;
    loop {
        let route = if show_menu { menu() } else { args[0] };
        let initial = if first && args.len == 2 { args[1] } else { "" };
        first = false;
        show_menu = true;
        if route == "item" || route == "gem" {
            if discover(source, route, initial, true, offline) { return; }
            continue;
        }
        if route != "unique" { usage("start", "Expected unique, item or gem."); }
        var query: const u8[:] = initial;
        loop {
            let index = pick(choices, records.len, query);
            if index < 0 { break; }
            let done = destination(field(records[index], "name"), "unique") { path =>
                var rows: json::Node&[>..] = [];
                rows.push(records[index]);
                save(rows, path, false, false, true);
            };
            if done { return; }
            query = "";
        }
    }
}
