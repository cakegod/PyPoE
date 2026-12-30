import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing;

fn prose_snapshot(title: u8[:], rev: i64, text: u8[:], ns: i64 = 0, model: u8[:] = "wikitext") -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[{\"ns\":"); format(out, ns, ",\"title\":"); json::format_string(out, title);
    format(out, ",\"revisions\":[{\"revid\":", rev, ",\"slots\":{\"main\":{\"contentmodel\":"); json::format_string(out, model);
    out.append(",\"content\":"); json::format_string(out, text); out.append("}}}]}]}}"); return out;
}
fn prose_i(n: json::Node?, key: u8[:]) -> i64 {
    let v, ok = json::as_i64(json::member(n, key)); if !ok { return -1; } return v;
}
fn prose_s(n: json::Node?, key: u8[:]) -> const u8[:] {
    let v, ok = json::as_string(json::member(n, key)); if !ok { return ""; } return v;
}
fn prose_graph(out: u8[>..]&, rank: i64, title: u8[:], rev: i64) {
    format(out, rank, "\t0\tPage:", title, "\texact_id\t1\tPage:", title, "\trevision\t=", rev,
        "\twiki\t", title, "\t", rev, "\t0\tdirect\tdirect\tverified\twithin_bounds\n");
}
