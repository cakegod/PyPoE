import knowledge from "../../knowledge";
import profiling from "../../profiling";
// Standalone CLI driver kept for cli.local parse-only cases and narrow help checks.
import binary;
import game from "../../game";
import storage from "../../storage";
import gems from "../../gems";
import formats from "../../formats";
import release from "../../release";
import source from "../../source";
import main from "../..";
import std;
import os;
import dictionary;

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
            if starts_with(trim(line), "pypoe build download --patch") && (argv.len < 5 || argv[4] != trim(embed_file("../../data/default-build"))) { abort(line); }
            seen = true;
            false
        };
        if !seen { abort(line); }
        count++;
    }
    if count == 0 { abort("no copyable help examples"); }
}

fn main() {
    let routes = args();
    if routes.len == 2 && routes[1] == "--examples" { narrow_examples(); return; }
    if routes.len > 1 && routes[1] == "--parse-only" {
        run_cli(routes[1..]) { request => false };
        return;
    }
    abort("arguments_cli: expected --parse-only or --examples");
}
