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

fn snapshot(title: u8[:], rev: i64, text: u8[:], ns: i64 = 0) -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[{\"ns\":"); format(out, ns, ",\"title\":");
    json::format_string(out, title); format(out, ",\"revisions\":[{\"revid\":", rev, ",\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":");
    json::format_string(out, text); out.append("}}}]}]}}");
    return out;
}
fn citation(out: u8[>..]&, rank: i64, page: u8[:], rev: i64, line: i64, claim: u8[:] = "direct",
            confidence: u8[:] = "direct", status: u8[:] = "verified", target: u8[:] = "Test") {
    format(out, rank, "\t6\tPage:P\tlexical\t1\tPage:", page, "\ttranscludes\tPage:Template:", target, "\twiki\t",
        page, "\t", rev, "\t", line, "\t", claim, "\t", confidence, "\t", status, "\ttruncated\n");
}
fn game_fact(out: u8[>..]&, rank: i64) {
    format(out, rank, "\t0\tPage:P\tlexical\t1\tSkill:X\tvalue\t=001\tgame\t\t\t\tgame_fact\tgame_fact\tnot_applicable\ttruncated\n");
}
fn meta_fact(out: u8[>..]&, rank: i64, page: u8[:], rev: i64) {
    format(out, rank, "\t0\tPage:P\tlexical\t1\tPage:", page, "\trevision\t=", rev, "\twiki\t", page, "\t", rev, "\t0\tdirect\tdirect\tverified\ttruncated\n");
}
fn get_i(n: json::Node?, key: u8[:]) -> i64 {
    let v, ok = json::as_i64(json::member(n, key)); if !ok { return -1; } return v;
}
fn get_text(n: json::Node?, key: u8[:]) -> const u8[:] {
    let s, ok = json::as_string(json::member(n, key)); if !ok { return ""; } return s;
}
