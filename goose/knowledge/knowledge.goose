namespace knowledge;
import .scan;
import .view;
import .generation;
import .reason;
import .history;
import .derive;
import .inspector;
import .assets;
import std;
import os;

const help = """
Usage: pypoe knowledge build|refresh STORE GAME PATCH CLIENT
       pypoe knowledge COMMAND STORE [ARGS...] [--at GENERATION]
  generations | activate GENERATION | history ENTITY GENERATION GENERATION ... | diff OLD_GENERATION
  status | verify | investigate | coverage | unresolved | facts | snapshot
  json ENTITY [OFFSET] | html ENTITY [OFFSET]
  inspect ENTITY | sources ENTITY | explain ENTITY COLUMN | via ENTITY TABLE
  path ENTITY ENTITY | impact ENTITY HOPS | proof ENTITY TABLE [WITHDRAWN_ENTITY]
  inventory | candidates ITEM LEVEL | route PASSIVE PASSIVE
  pareto PASSIVE PASSIVE FLAG | connect PASSIVE PASSIVE ...
  motifs TABLE TABLE | rank ENTITY TABLE
  derive RULE_FILE [WITHDRAW_EDGE] | recheck RUN_ID (experimental)
Use KIND:ID or TABLE.dat:#ROW. Rows belong to one generation only.
""";
fn command(args: u8[:][:]) {
    if args.len == 0 || (args.len == 1 && args[0] == "--help") { print(help); return; }
    if args.len == 5 && (args[0] == "build" || args[0] == "refresh") && (args[2] == "1" || args[2] == "2") && args[1].len > 0 {
        build_store(args[1], if args[2] == "1" { 1 } else { 2 }, args[3], args[4], args[0] == "refresh"); return;
    }
    if args.len == 3 && args[0] == "activate" && args[2].len == 64 {
        let lock = lock_store(args[1]); defer dat_close(lock);
        with_generation(args[1], args[2], true) { v, h => v.verify(h); publish_current(v.root, h.generation); print("activated\t", h.generation); };
        return;
    }
    if args.len == 2 && args[0] == "generations" { generations(args[1]); return; }
    if args.len == 3 && args[0] == "recheck" { recheck(args[1], args[2]); return; }
    if args.len >= 5 && args[0] == "history" { intervals(args[1], args[2], args[3..]); return; }
    let mode = args[0]; let pinned = args.len >= 4 && args[args.len - 2] == "--at";
    let a = args[..if pinned { args.len - 2 } else { args.len }];
    let id = if pinned { args[args.len - 1] } else { "" };
    if (mode == "json" || mode == "html") && (a.len == 3 || a.len == 4) && (!pinned || id.len == 64) {
        let offset, valid = parse_int(if a.len == 4 { a[3] } else { "0" });
        if !valid || offset < 0 { write_stderr(help); exit(2); }
        write_stdout(inspect_page(a[1], id, a[2], offset, mode == "html")); write_stdout("\n"); return;
    }
    let assets = contains(["pareto", "connect", "route", "candidates"], mode);
    let metadata = contains(["inventory", "status", "coverage", "unresolved", "investigate", "diff"], mode);
    if (pinned && id.len != 64) || a.len < 2 || a[1].len == 0 || !((a.len == 2 && ((metadata && mode != "diff") || contains(["verify", "facts", "snapshot"], mode))) ||
        (a.len == 3 && contains(["inspect", "sources", "diff", "derive"], mode)) || (a.len == 4 && contains(["rank", "via", "route", "candidates", "path", "impact", "explain", "motifs", "derive"], mode)) ||
        (mode == "connect" && a.len >= 4 && a.len <= 66) || (mode == "pareto" && a.len == 5) ||
        ((a.len == 4 || a.len == 5) && mode == "proof")) { write_stderr(help); exit(2); }
    with_generation(a[1], id, !metadata, assets) { v, h =>
        print("generation\t1\t", h.generation);
        print("build\t", h.game_id, "\t", h.patch, "\t", h.schema);
        print(h.summary);
        if mode == "inventory" {
            var text = str("");
            if h.listing.len == 0 { print("unavailable\tasset inventory"); }
            else {
                if !read_object(v.root, h.listing, text) { abort("invalid asset inventory"); }
                print("archive\t", h.archive, "\t", h.listing); write_stdout(text);
            }
        }
        else if mode == "verify" { v.verify(h); }
        else if mode == "diff" { v.difference(h, a[2]); }
        else if mode == "derive" { v.derive(h, a[2], if a.len == 4 { a[3] } else { "-1" }); }
        else if metadata {
            if mode != "status" {
                var coverage = str(""); if !read_object(v.root, h.coverage, coverage) { abort("invalid knowledge coverage"); }
                if mode == "investigate" {
                    for issue in triage(coverage) {
                        print("investigate\t", issue.kind, "\t", issue.column, "\t", issue.name, "\t", issue.encoding, "\t", issue.reason, "\t", issue.invalid, "\t", issue.minority, "\t", issue.values);
                    }
                }
                for input, i in v.inputs {
                    if mode == "coverage" || input.rows < 0 { print("table\t", v.specs[i].name, "\t", input.status, "\t", input.path, "\t", input.rows, "\t", input.object); }
                }
                if mode == "coverage" { write_stdout(coverage); }
                else if mode == "unresolved" {
                    for line in split(coverage, '\n') {
                        if line.len == 0 { continue; }
                        let f = split(line, '\t'); if f.len != 17 { abort("invalid column report"); }
                        if f[4] == "unavailable" || f[4] == "unbound" || f[9] != "0" || f[10] != "0" || starts_with(f[3], "Unknown") { print(line); }
                    }
                }
            }
        } else if mode == "facts" { v.export_facts(""); }
        else if mode == "snapshot" { v.export_facts(str(h.game_id, "@", h.patch)); }
        else {
            var query: u8[:][>..] = []; query.resize(5, a[0]); query.push(a[0]); query.append(a[2..]);
            v.investigate_entity(query, null, h.game_id == 1);
        }
        print("end\t", h.opened, "\t", v.specs.len);
    };
}
