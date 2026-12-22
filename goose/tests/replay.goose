// One row per CLI invocation, with deduplicated binary snapshots. No Python
// fixture loader, network, game installation or persistent state is needed.
import std;
import os;
import base64;
import runner from "./runner";

fn integer(field: u8[:]) -> i64 {
    let n, ok = parse_int(field);
    if !ok || n < 0 { abort(str("invalid fixture index: ", field)); }
    return n;
}
fn expand(data: u8[:], dir: u8[:]) -> u8[>..] {
    var result: u8[>..] = [];
    format_replaced(result, data, "{cwd}", dir);
    return result;
}
fn main() {
    let lines = split(embed_file("fixtures/replay/files.b64"), '\n');
    var data:    u8[>..]  = [];
    var offsets: i64[>..] = [];
    for line in lines {
        offsets.push(data.len);
        if !base64::decode(data, line) { abort("invalid replay data"); }
    }
    fn blob(id: u8[:]) -> const u8[:] {
        let n = integer(id);
        return data[offsets[n]..offsets[n + 1]];
    }
    var root: u8[>..] = [];
    let argv = args();
    if argv.len == 3 && argv[1] == "--blob" { write_stdout(blob(argv[2])); return; }
    if !env("PYPOE_TEST_ROOT", root) { abort("run with tools/ci/goose-cli-tests.sh"); }
    var s = Suite { root, argv.len == 1 };
    var filter: u8[>..] = [];
    env("PYPOE_REPLAY", filter);
    var parity: u8[>..] = [];
    let rows = if env("PYPOE_PARITY", parity) && parity == "1" { embed_file("fixtures/replay/parity.tsv") } else { embed_file("fixtures/replay/cases.tsv") };
    for row in split(rows, '\n') {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        if fields.len != 7 { abort(row); }
        let dir = s.folder();
        let name = fields[0];
        if find(name, filter) < 0 && filter.len > 0 { continue; }
        let tree = blob(if s.emit { fields[1] } else { fields[2] });
        if s.emit && !make_dir(dir) { abort(dir); }
        fn compare(label: u8[:], id: u8[:], actual: u8[:]) {
            let expected = expand(blob(id), dir);
            if expected != actual {
                var i = 0;
                while i < expected.len && i < actual.len && expected[i] == actual[i] { i++; }
                abort(str(name, " invocation ", s.index, ": ", label, " differs at byte ", i, " (expected ", expected.len, " bytes, got ", actual.len, ")"));
            }
        }
        // Every expected file must exist. Count children of all expected
        // directories too, so unexpected side effects cannot pass unnoticed.
        var remaining = if s.emit { 0 } else { entry_count(entries(dir)) };
        for entry in split(tree, '\n') {
            let id, path, ok = split_once(entry, '\t');
            if !ok || path.len == 0 || path[0] == '/' || find(path, "..") >= 0 { abort(entry); }
            let target = str(dir, "/", path);
            if s.emit {
                if id == "-" { if !make_dir(target) { abort(target); } }
                else { save(target, expand(blob(id), dir)); }
            } else {
                remaining--;
                if id == "-" { remaining += entry_count(entries(target)); }
                else if id == "*" { if !file_exists(target) { abort(target); } }
                else { compare(path, id, load(target)); }
            }
        }
        if remaining != 0 { abort(str(name, ": unexpected output files")); }
        let out, err = s.run(expand(fields[6], dir), integer(fields[3]));
        if !s.emit {
            if starts_with(fields[4], "ids:") {
                var ids: u8[>..] = [];
                for line in split(out, '\n') {
                    let key, value, found = split_once(line, '=');
                    if found && trim(key) == "|metadata_id" { format(ids, trim(value), "\n"); }
                }
                compare("metadata IDs", fields[4][4..], ids);
            } else { compare("stdout", fields[4], out); }
            let check = fields[5];
            if check == "!" { if err.len == 0 { abort(name); } }
            else if check == "-" { continue; }
            else if starts_with(check, "+") {
                for fragment in split(check, ';') {
                    let part = trim(fragment);
                    if part[0] == '+' { has(err, part[1..]); }
                    else if part[0] == '-' { lacks(err, part[1..]); }
                    else { abort(check); }
                }
            } else { compare("stderr", check, err); }
        }
    }
    if s.index == 0 { abort(str("no replay cases match: ", filter)); }
    if !s.emit { print("Checked ", s.index, " offline CLI invocations"); }
}
fn entry_count(list: u8[:]) -> i64 {
    var count = 0;
    for name in split(list, '\n') { if name.len > 0 { count++; } }
    return count;
}
