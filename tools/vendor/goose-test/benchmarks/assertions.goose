import testing from "../testing";
import std;
import os;
fn main() {
    let a = args();
    let mode = a[1];
    var r = rng { s: 31 };
    var xs: u64[>..] = [];
    for i in 1000000 { xs.push(rand_u64(r)); }
    var checksum = 0 as u64;
    var samples: i64[>..] = [];
    for sample in 14 {
        var t = Test { name: mode };
        let start = clock_ns();
        let msg = execute(t) {
            if mode == "raw" {
                for x in xs { if x == 0 { abort("zero"); } checksum += x; }
            } else if mode == "assert" {
                for x in xs { t.truth(x != 0); checksum += x; }
            } else {
                t.generated(xs.len) { i => let x = xs[i]; t.truth(x != 0); checksum += x; };
            }
        };
        let elapsed = clock_ns() - start;
        if msg.len > 0 { abort(msg); }
        if sample >= 3 { samples.push(elapsed); }
    }
    sort(samples);
    var mem: u8[>..] = [];
    if !read_file("/proc/self/status", mem) { abort("need Linux procfs"); }
    for line in split(mem, '\n') {
        if starts_with(line, "VmHWM:") { print(mode, " median_ns=", samples[5], " min_ns=", samples[0], " max_ns=", samples[10], " ", line, " checksum=", checksum); }
    }
}
