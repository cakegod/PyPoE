import lint from "../vendor/goose-lint/lint";
import std;
import os;
import scan from "./core";
fn main() {
    var r = scan::Report {}; let argv = args();
    var cap = 15; var paths: const u8[:][>..] = []; var i = 1;
    while i < argv.len {
        let v = argv[i]; i++;
        if v == "--help" { print("goose-analyze [--top N] FILE.goose... (0 = all; advisory only)"); return; }
        if v == "--top" && i < argv.len { let n, ok = parse_int(argv[i]); i++; if !ok || n < 0 { write_stderr("invalid --top\n"); exit(2); } cap = n; }
        else if starts_with(v, "--") { write_stderr(str("unknown/incomplete option: ", v, "\n")); exit(2); }
        else { paths.push(v); }
    }
    if paths.len == 0 { write_stderr("supply at least one .goose source path\n"); exit(2); }
    sort(paths) { a, b => compare(a, b) < 0 };
    var previous: const u8[:] = "";
    for path in paths { if path == previous { continue; } previous = path;
        var raw = str(""); if !read_file(path, raw) { write_stderr(str("cannot read: ", path, "\n")); exit(2); } scan::inspect(r, path, raw);
    }
    print("Analyzed ", r.filenames.len, " files, ", r.functions.len, " functions. Advisory only.");
    for metric in ["statements", "cognitive"] {
        print("\nBy ", metric, ":\nstatements  span  cyclomatic  cognitive  nesting  location");
        sort(r.functions) { a, b =>
            let x = if metric == "statements" { a.statements } else { a.cognitive }; let y = if metric == "statements" { b.statements } else { b.cognitive };
            if x != y { x > y } else if a.path != b.path { compare(a.path, b.path) < 0 } else { a.first < b.first }
        };
        for f, j in r.functions { if cap > 0 && j >= cap { break; }
            print(f.statements, "  ", f.last - f.first + 1, "  ", f.cyclomatic, "  ", f.cognitive, "  ", f.nesting, "  ", f.path, ":", f.first, "-", f.last, " ", f.name);
        }
    }
    let groups = scan::ranked_clones(r);
    print("\nClone candidates (", groups.len, " raw groups), ranked by repeat tokens. --top 0 includes overlapping candidates. Columns are byte-based.");
    var shown: scan::Group[>..] = [];
    for g in groups {
        if cap > 0 && shown.len >= cap { break; }
        if cap > 0 && scan::represented(r, g, shown) { continue; }
        shown.push(g);
        print(if g.normalized { "local-renamed" } else { "exact tokens" }, ": ", g.count, " sites, ", g.tokens, " tokens per site");
        var at = g.first; while at >= 0 { let s = r.sites[at]; print("  ", r.filenames[s.path], ":", s.first, ":", s.col, "-", s.last, ":", s.endcol); at = s.next; }
    }
}
