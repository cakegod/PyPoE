import maintainer from "../maintainer";
import source from "../source";
import game from "../game";
import profiling from "../profiling";
import formats from "../formats";
import storage from "../storage";
import gems from "../gems";
import std;
import os;

// Compare a single all-vertex marked-ancestor pass against repeated bounded
// per-vertex walks on the exact same synthetic diamond-chain graph.
// Both compute the same saturated state; neither enumerates all paths.
fn main() {
    let a = args(); if a.len != 3 || !contains(["bulk", "walk"], a[1]) { abort("bulk|walk DIAMONDS"); }
    let blocks, ok = parse_int(a[2]); if !ok || blocks < 1 || blocks > 100000 { abort("invalid diamond count"); }
    let n = blocks * 3 + 1;
    var arcs: maintainer::DeriveArc[>..] = []; var marks: bool[>..] = []; marks.resize(n, false);
    for b in blocks {
        let v = (b * 3) as i32;
        for link in [[v, v + 1], [v, v + 2], [v + 1, v + 3], [v + 2, v + 3]] { arcs.push(maintainer::DeriveArc { link[0], link[1], arcs.len as i32 }); }
        if b % 7 == 0 { arcs.push(maintainer::DeriveArc { v, v + 1, arcs.len as i32 }); }
        if b % 23 == 0 { marks[v + 1] = true; marks[v + 2] = true; }
    }
    let started = time_ns();
    let good = maintainer::with_derive_graph(n, arcs, maintainer::DeriveMode.Directed) { g =>
        var p = maintainer::DerivedPaths {}; if !maintainer::derive_rooted(g, [0 as i32], p) { abort("invalid derived result"); }
        var checksum: i64 = 0;
        fn sum(v: maintainer::DerivedMark) { checksum += v.count as i64 * 3 + (v.candidate as i64 + 1) * 7 + (if v.unmarked { 1 } else { 0 }); }
        if a[1] == "bulk" {
            var out: maintainer::DerivedMark[>..] = []; if !maintainer::derive_marked(g, p, marks, out) { abort("invalid derived result"); }
            for v in out { sum(v); }
        } else {
            for i in n {
                let status = maintainer::with_derive_nearest(g, p, marks, i as i32, arcs.len) { c, via, unmarked =>
                    sum(maintainer::DerivedMark { if c.len == 1 { c[0] } else { -1 }, min(c.len, 2) as u8, unmarked }); true
                };
                if status != maintainer::DeriveStatus.Complete { abort("invalid derived result"); }
            }
        }
        print("nodes=", n, " arcs=", arcs.len, " checksum=", checksum, " elapsed_ns=", time_ns() - started); true
    }; if !good { abort("derivation failed"); }
}
