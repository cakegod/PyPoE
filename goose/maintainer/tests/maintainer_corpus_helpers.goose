import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import json;
import dictionary;
import std;
import testing;

fn api_page(id: i64, title: u8[:], ns: i64, rev: i64, model: u8[:], content: u8[:], latest: i64 = 0) -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[{\"pageid\":", id, ",\"title\":");
    json::format_string(out, title); format(out, ",\"ns\":", ns);
    if latest != 0 { format(out, ",\"lastrevid\":", latest); }
    format(out, ",\"revisions\":[{\"revid\":", rev, ",\"slots\":{\"main\":{\"contentmodel\":");
    json::format_string(out, model); out.append(",\"content\":"); json::format_string(out, content); out.append("}}}]}]}}");
    return out;
}

fn append_inventory(out: u8[>..]&, id: i64, title: u8[:], ns: i64, rev: i64, comma: bool = false) {
    if comma { out.push(','); }
    format(out, "{\"pageid\":", id, ",\"ns\":", ns, ",\"title\":"); json::format_string(out, title);
    format(out, ",\"lastrevid\":", rev, "}");
}
fn inventory_two() -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[");
    append_inventory(out, 1, "Alpha", 0, 10); append_inventory(out, 2, "Beta", 0, 11, true);
    out.append("]}}"); return out;
}
