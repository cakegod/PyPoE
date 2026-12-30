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

fn investigation_snapshot(title: u8[:], rev: i64, text: u8[:]) -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[{\"ns\":0,\"title\":"); json::format_string(out, title);
    format(out, ",\"revisions\":[{\"revid\":", rev, ",\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":");
    json::format_string(out, text); out.append("}}}]}]}}"); return out;
}
fn inv_int(n: json::Node?, key: u8[:]) -> i64 {
    let v, ok = json::as_i64(json::member(n, key)); return if ok { v } else { -1 };
}
fn inv_text(n: json::Node?, key: u8[:]) -> const u8[:] {
    let v, ok = json::as_string(json::member(n, key)); return if ok { v } else { "" };
}
