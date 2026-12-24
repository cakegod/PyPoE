namespace knowledge;
import .scan;
import .view;
import .generation;
import .reason;
import std;
import os;

const help = """
Usage: pypoe knowledge build STORE GAME PATCH CLIENT
       pypoe knowledge COMMAND STORE [ARGS...] [--at GENERATION]
  status | verify | coverage | unresolved | facts | snapshot
  inspect ENTITY | sources ENTITY | explain ENTITY COLUMN | via ENTITY TABLE
  path ENTITY ENTITY | impact ENTITY HOPS | proof ENTITY TABLE [WITHDRAWN_ENTITY]
  motifs TABLE TABLE | rank ENTITY TABLE
Use KIND:ID or TABLE.dat:#ROW. Rows belong to one generation only.
""";
fn command(args: u8[:][:]) {
    if args.len == 0 || (args.len == 1 && args[0] == "--help") { print(help); return; }
    if args.len == 5 && args[0] == "build" && (args[2] == "1" || args[2] == "2") && args[1].len > 0 {
        build_store(args[1], if args[2] == "1" { 1 } else { 2 }, args[3], args[4]); return;
    }
    let mode = args[0]; let pinned = args.len >= 4 && args[args.len - 2] == "--at";
    let a = args[..if pinned { args.len - 2 } else { args.len }];
    let id = if pinned { args[args.len - 1] } else { "" };
    let metadata = contains(["status", "coverage", "unresolved"], mode);
    if (pinned && id.len != 64) || a.len < 2 || a[1].len == 0 || !((a.len == 2 && (metadata || contains(["verify", "facts", "snapshot"], mode))) ||
        (a.len == 3 && contains(["inspect", "sources"], mode)) || (a.len == 4 && contains(["rank", "via", "path", "impact", "explain", "motifs"], mode)) ||
        ((a.len == 4 || a.len == 5) && mode == "proof")) { write_stderr(help); exit(2); }
    with_generation(a[1], id, !metadata) { v, h =>
        print("generation\t1\t", h.generation);
        print("build\t", h.game_id, "\t", h.patch, "\t", h.schema);
        print(h.summary);
        if mode == "verify" { v.verify(h); }
        else if metadata {
            if mode != "status" {
                var coverage = str(""); if !read_object(v.root, h.coverage, coverage) { abort("invalid knowledge coverage"); }
                for input, i in v.inputs {
                    if mode == "coverage" || input.rows < 0 { print("table\t", v.specs[i].name, "\t", input.status, "\t", input.path, "\t", input.rows, "\t", input.object); }
                }
                if mode == "coverage" { write_stdout(coverage); }
                else {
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
            v.investigate_entity(query, null);
        }
        print("end\t", h.opened, "\t", v.specs.len);
    };
}
