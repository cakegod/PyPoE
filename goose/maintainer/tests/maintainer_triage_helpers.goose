import maintainer from "..";
import game from "../../game";
import storage from "../../storage";
import gems from "../../gems";
import formats from "../../formats";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing;

fn triage_pin(old: u8[:], now: u8[:], wiki: u8[:], evidence: u8[:], out: u8[>..]&) -> bool {
    let a = source::sha256_hex(old); let b = source::sha256_hex(now); let c = source::sha256_hex(wiki); let d = source::sha256_hex(evidence);
    return maintainer::plan_triage(maintainer::TriageCapture { "1.0.0.1", "1.0.0.2", a, b, c, d }, old, now, wiki, evidence, 20, 65536, out);
}
fn triage_int(n: json::Node?, key: u8[:]) -> i64 {
    let v, ok = json::as_i64(json::member(n, key)); return if ok { v } else { -1 };
}
fn triage_string(n: json::Node?, key: u8[:]) -> const u8[:] {
    let v, ok = json::as_string(json::member(n, key)); return if ok { v } else { "" };
}
