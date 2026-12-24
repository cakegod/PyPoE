namespace batchcheck;
import std;
import os;
import json;
import binary;

extern fn content_sha256(bytes: const u8[:], out: u8[:]) -> i32;
extern fn file_sha256(path: const u8[:], out: u8[:], expected: i64) -> i32;
extern fn dat_open(path: const u8[:]) -> i32;
extern fn dat_size(fd: i32) -> i64;
extern fn dat_read(fd: i32, offset: i64, data: u8[:]) -> i32;
extern fn dat_close(fd: i32);
extern fn stage_folder(path: u8[:]) -> i32;
extern fn release_measure(packed: const u8[:], stats: i64[:]) -> i32;
extern fn release_clear_scratch(path: const u8[:]) -> i32;

fn z(s: u8[:]) -> u8[>..] { var result = str(s); result.push(0); return result; }
fn hex(hash: u8[:]) -> u8[>..] {
    var out = str(""); let digits = "0123456789abcdef";
    for b in hash { out.push(digits[b >> 4]); out.push(digits[b & 15]); } return out;
}
fn count(report: u8[:]) -> i64 {
    var nodes: json::Node[>..] = []; var strings = str("");
    let row, err = json::parse(report, nodes, strings); guard row else { return -1; }
    let complete, valid = json::as_bool(json::member(row, "execution_complete"));
    if !valid || !complete { return -1; }
    let jobs = json::member(row, "jobs"); guard jobs else { return -1; }
    match jobs.val { Arr => {}, _ => { return -1; }, }
    var n: i64 = 0; var ok = true;
    json::each(jobs) { j =>
        let value, present = json::as_i64(json::member(json::member(j, "counts"), "pages"));
        if !present || value < 0 || value > 0x7fffffffffffffff - n { ok = false; } else { n += value; }
    };
    return if ok { n } else { -1 };
}
struct Entry { at: i64, len: i64, digest: u8[32], ordinal: i64 }
root struct Output { pages: i64 = 0, bytes: i64 = 0, digest: u8[32] = [0; 32], titles: u8[>..] = [], rows: Entry[>..] = [] }
fn length(fd: i32, at: i64, size: i64) -> i64 {
    var n: u8[4] = [0; 4]; if size - at < 4 || dat_read(fd, at, n) == 0 { return -1; }
    let v = binary::u32le(n, 0) as i64; return if v <= size - at - 4 { v } else { -1 };
}
// Read headers from one open file. Peak memory is the largest individual
// title/body, not the size of the whole export; summary-only skips bodies.
fn inspect(dir: u8[:], listed: bool, out: Output&) -> u8[>..] {
    var raw = str(""); if !read_file(str(dir, "/report.json"), raw) { return str("Missing finalized report."); }
    let pages = count(raw); if pages < 0 { return str("Incomplete or invalid batch report."); }
    let path = z(str(dir, "/pages.stream")); let fd = dat_open(path); if fd < 0 { return str("Missing page stream."); }
    defer dat_close(fd);
    let size = dat_size(fd); if size < 0 { return str("Invalid page stream."); }
    var at: i64 = 0;
    while at < size {
        let start = length(fd, at, size); if start < 0 { return str("Truncated title."); }
        let title = at + 4; at = title + start;
        let body = length(fd, at, size); if body < 0 { return str("Truncated body."); } at += 4;
        if listed {
            let from = out.titles.len; out.titles.push_n(0, start);
            var data = str(""); data.push_n(0, body); var hash: u8[32] = [0; 32];
            if dat_read(fd, title, out.titles[from..]) == 0 || dat_read(fd, at, data) == 0 || content_sha256(data, hash) == 0 { return str("Cannot read page."); }
            out.rows.push(Entry { from, start, hash, out.pages });
        }
        at += body; out.pages++;
    }
    out.bytes = size;
    if out.pages != pages || file_sha256(path, out.digest, size) == 0 { return str("Count or stream hash check failed."); }
    return str("");
}
fn listing(out: Output&) -> u8[>..] {
    sort(out.rows) { a, b =>
        let cmp = compare(out.titles[a.at..a.at + a.len], out.titles[b.at..b.at + b.len]);
        cmp < 0 || (cmp == 0 && a.ordinal < b.ordinal)
    };
    var text = str("");
    for row in out.rows { format(text, hex(row.digest), "\t", out.titles[row.at..row.at + row.len], "\n"); }
    return text;
}
fn normalized_digest(s: u8[:]) -> u8[>..] {
    var out = str(""); if s.len != 64 { return out; }
    for ch in s { let d = parse_digit(ch, 16); if d < 0 { return str(""); } out.push("0123456789abcdef"[d]); }
    return out;
}
root struct Options {
    mode: const u8[:], directory: u8[>..] = [], patch: u8[>..] = [], list_path: u8[>..] = [],
    game: i64                             = 2, runs: i64 = 1, limit: f64 = 0.0, expected: u8[>..] = [], args: u8[>..] = [],
}
fn parse(argv: const (const u8[:])[:], opt: Options&) -> bool {
    if opt.mode != "hash" && opt.mode != "bench" && opt.mode != "check" { return false; }
    if opt.mode == "bench" { opt.runs = 3; }
    var i = 0;
    while i < argv.len {
        let arg = str(argv[i]); i++;
        let flag, arg_value, eq = split_once(arg, '=');
        let ours = flag == "--runs" || flag == "--max-cpu" || flag == "--expect-sha256" || flag == "--page-list";
        let native = flag == "--output-dir" || flag == "--patch" || flag == "--game";
        if !ours && !native {
            if opt.mode == "check" { if opt.directory.len > 0 || starts_with(arg, "-") { return false; } opt.directory = str(arg); }
            else { opt.args.append(z(arg)); }
            continue;
        }
        if native && opt.mode == "check" { return false; }
        var value = str(arg_value);
        if !eq { if i >= argv.len { return false; } value = str(argv[i]); i++; }
        if value.len == 0 { return false; }
        if native {
            opt.args.append(z(arg)); if !eq { opt.args.append(z(value)); }
            if flag == "--output-dir" { opt.directory = str(value); }
            if flag == "--patch" { opt.patch = str(value); }
            if flag == "--game" { let n, ok = parse_int(value); if !ok || (n != 1 && n != 2) { return false; } opt.game = n; }
        } else if flag == "--expect-sha256" {
            if normalized_digest(value).len != 64 { return false; } opt.expected = str(value);
        } else if flag == "--page-list" { if opt.mode == "bench" { return false; } opt.list_path = str(value); }
        else if flag == "--runs" {
            let n, ok = parse_int(value); if opt.mode != "bench" || !ok || n <= 0 { return false; } opt.runs = n;
        } else {
            let n, ok = parse_flt(value); if opt.mode != "bench" || !ok || !(n > 0.0 && n - n == 0.0) { return false; } opt.limit = n;
        }
    }
    if (opt.mode == "check" && opt.directory.len == 0) || (opt.runs > 1 && opt.directory.len > 0) { return false; }
    return true;
}
fn median(values: f64[:]) -> f64 {
    sort(values) { a, b => a < b };
    return (values[(values.len - 1) / 2] + values[values.len / 2]) / 2.0;
}
fn failed(message: u8[:]) -> i32 { write_stderr(str(message, "\n")); return 1; }

fn one(opt: Options&, reference: u8[>..]&, cpus: f64[>..]&, walls: f64[>..]&) -> i32 {
    var scratch = z(".cache/goose/tmp/release-batch-XXXXXX");
    let owned = opt.directory.len == 0;
    if owned && (!make_dir(".cache") || !make_dir(".cache/goose") || !make_dir(".cache/goose/tmp") || stage_folder(scratch) == 0) { return failed("Cannot create local release scratch."); }
    defer { if owned && release_clear_scratch(scratch) == 0 { write_stderr("Could not clean release scratch.\n"); } }
    let dir = if owned { scratch[..scratch.len - 1] } else { opt.directory[..] };
    var wall = 0.0; var usage: i64[2] = [0; 2];
    if opt.mode != "check" {
        var native = str(""); if !env("PYPOE_NATIVE", native) || native.len == 0 { native = str(".cache/goose/pypoe"); }
        var args = z(native); args.append(z("batch")); args.append(z("export"));
        args.append(opt.args);
        if owned { args.append(z("--output-dir")); args.append(z(dir)); }
        let start = clock_ns(); let code = release_measure(args, usage);
        wall = (clock_ns() - start) / 1000000000.0;
        if code != 0 { write_stderr(str("Native batch exited ", code, ".\n")); return if code > 0 { code } else { 1 }; }
    }
    var dest = str(opt.list_path);
    // Keep traditional release hash-list location on pinned builds.
    if dest.len == 0 && opt.mode == "hash" && opt.patch.len > 0 && opt.patch != "." && opt.patch != ".." && find(opt.patch, "/") < 0 {
        let cache = str(if opt.game == 1 { ".cache/pypoe/" } else { ".cache/pypoe2/" }, opt.patch);
        if is_dir(cache) { dest = str(cache, "/pages.jsonl"); }
    }
    var check = Output {};
    let error = inspect(dir, dest.len > 0, check); if error.len > 0 { return failed(error); }
    let sha = hex(check.digest);
    if reference.len > 0 && sha != reference { return failed(str("Page digest changed. Expected ", reference, ", got ", sha, ".")); }
    if reference.len == 0 { reference.append(sha); }
    if opt.mode != "bench" {
        if dest.len > 0 && check.pages > 0 {
            if opt.list_path.len > 0 && destination(z(dest), z("")) != 0 { return failed("Explicit --page-list expects a new file."); }
            for name in ["/pages.jsonl", "/pages.stream", "/report.json"] {
                if destination(z(dest), z(str(dir, name))) == 2 { return failed("Refusing to overwrite batch output with a page list."); }
            }
            let text = listing(check);
            if !write_file_atomic(dest, text) { return failed("Cannot write page list."); }
            var hash: u8[32] = [0; 32]; if content_sha256(text, hash) == 0 { return failed("Cannot hash page list."); }
            print("PAGE_LIST ", dest, " SHA256 ", hex(hash), " PAGES ", check.pages);
        }
        print("PAGE_HASH ", sha, " BYTES ", check.bytes, " PAGES ", check.pages);
    } else {
        if check.pages == 0 { return failed("Export returned no pages."); }
        let cpu = usage[0] / 1000000.0; cpus.push(cpu); walls.push(wall);
        print("BENCH run=", cpus.len, " wall=", wall, " cpu=", cpu, " rss_mb=", usage[1] / 1024.0, " pages=", check.pages, " bytes=", check.bytes, " sha256=", sha);
    }
    return 0;
}
extern fn destination(path: const u8[:], source: const u8[:]) -> i32 = "destination_state";
fn run(opt: Options&) -> i32 {
    var digest = normalized_digest(opt.expected); var cpus: f64[>..] = []; var walls: f64[>..] = [];
    for i in opt.runs { let status = one(opt, digest, cpus, walls); if status != 0 { return status; } }
    if opt.mode == "bench" {
        let cpu = median(cpus); print("BENCH_MEDIAN mode=native-on-disk cpu=", cpu, " min=", cpus[0], " runs=", cpus.len, " wall=", median(walls));
        if opt.limit > 0 { print("BENCH_GUARD limit=", opt.limit, " passed=", cpu <= opt.limit); return if cpu <= opt.limit { 0 } else { 1 }; }
    }
    return 0;
}
