// Isolate parallel reads and decoding on the same loose index, not full CLI latency.
import storage from "../storage";
import binary;
import os;
import std;

thread_fn scan(path: u8[], id: i64, workers: i64) {
    var b = storage::Bundle {};
    if !storage::open_bundle(path, storage::Region { 0, 0x7fffffffffffffff }, b) { abort("invalid bundle"); }
    let span = b.size * 10;
    var pos = span * id;
    var sum: u64 = 0;
    while pos < b.total {
        var window: u8[>..] = [];
        if !storage::read_span(path, b, pos, min(span, b.total - pos), window) { abort("decode failed"); }
        var at = 0;
        while at + 8 <= window.len { sum += binary::u64le(window, at); at += 20; }
        pos += span * workers;
    }
    qput(sum);
}

fn main() {
    let argv = args();
    if argv.len != 3 { abort("expected index file and worker count (1, 2, 4)"); }
    let n = if argv[2] == "1" { 1 } else if argv[2] == "2" { 2 } else if argv[2] == "4" { 4 } else { 0 };
    if n == 0 { abort("invalid worker count"); }
    var ids: i64[>..] = [];
    for i in n { ids.push(thread_spawn(scan, str(argv[1]), i, n)); }
    var sum: u64 = 0;
    for id in ids { thread_wait(id); sum += qget<u64>(); }
    print(sum);
}
