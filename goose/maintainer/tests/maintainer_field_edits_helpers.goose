import formats from "../../formats";
import maintainer from "..";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing;

fn fe_snapshot(title: u8[:], rev: i64, text: u8[:], pageid: i64 = 0, latest: i64 = 0) -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[{\"ns\":0,\"title\":"); json::format_string(out, title);
    if pageid > 0 { format(out, ",\"pageid\":", pageid); } if latest > 0 { format(out, ",\"lastrevid\":", latest); }
    format(out, ",\"revisions\":[{\"revid\":", rev, ",\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":"); json::format_string(out, text); out.append("}}}]}]}}"); return out;
}
fn fe_jsonl(title: u8[:], id: i64, rev: i64, text: u8[:]) -> u8[>..] {
    var out = str("{\"title\":"); json::format_string(out, title); format(out, ",\"page_id\":", id, ",\"revision\":", rev, ",\"namespace\":0,\"model\":\"wikitext\",\"server_time\":\"2026-01-01T00:00:00Z\",\"text\":"); json::format_string(out, text); out.append("}\n"); return out;
}
fn fe_s(n: json::Node?, key: u8[:]) -> const u8[:] { let v, ok = json::as_string(json::member(n, key)); return if ok { v } else { "" }; }
fn fe_i(n: json::Node?, key: u8[:]) -> i64 { let v, ok = json::as_i64(json::member(n, key)); return if ok { v } else { -1 }; }
fn fe_row(n: json::Node?, key: u8[:]) -> json::Node? {
    let rows = json::member(n, "rows"); guard rows else { return null; } var r = rows.first; while r { if fe_s(r, "field") == key { return r; } r .= r.next; } return null;
}
const item_old = "{{Item\n|metadata_id = Metadata/Items/Ring\n|class_id = Ring\n|required_level = 5\n|required_strength = 10\n|required_dexterity = 5\n|flavour_text = On the edge <<Whispers>>\n}}";
const item_new = "{{Item\n|metadata_id = Metadata/Items/Ring\n|class_id = Ring\n|required_level = 8\n|required_strength = 12\n|required_dexterity = 7\n|flavour_text = On the edge <<Whispers>>\n}}";
const article = "Équipement 魔\n{{Item\n|metadata_id = Metadata/Items/Ring\n|class_id = Ring\n|required_level =   5   \n|required_strength = 12\n|required_dexterity = 6\n}}\n[[Other]]\n";
fn fe_replay(manifest: u8[:], raw: u8[:], second: u8[:], expected: u8[:], mode: bool) -> bool {
    var c = maintainer::Corpus {}; var g = maintainer::ActiveGeneration { active: c }; if !maintainer::generation_load_manifest(g, manifest) { return false; }
    var out = str("untouched"); var reads = 0;
    let valid = maintainer::plan_active_field_edits("item", item_old, item_new, g, 10, 8192, out) { i, bytes =>
        reads++; if i == 0 { bytes.append(raw); } else { bytes.append(if mode { "tampered" } else { second }); } true
    };
    return reads == 2 && valid == !mode && (if mode { out == "untouched" && !g.ready } else { out[9..] == expected && g.ready });
}
fn fe_locator_check() -> bool {
    let raw = fe_jsonl("Ring", 7, 17, article); let path = str(".cache/goose/restore-locator-", time_ns(), ".jsonl");
    if !write_file(path, raw) { return false; } defer delete_file(path);
    let paths: const u8[:][1] = [path[..]]; let sha = source::sha256_hex(raw); let pins: const u8[:][1] = [sha[..]];
    var blob = str(""); if !maintainer::build_source_locator(paths, blob, pins) { return false; }
    var loc = maintainer::SourceLocator {}; if !maintainer::load_source_locator(loc, blob, paths, pins) { return false; }
    var rows = str(maintainer::retrieval_header, "1\t1\tPage:Ring\texact_id\t1\tPage:Ring\tlinks\tPage:Other\twiki\tRing\t17\t9\tdirect\tdirect\tverified\twithin_bounds\n");
    let p = fe_snapshot("Ring", 17, article, 7); let snapshots: const u8[:][1] = [p[..]]; var expected = str(""); var actual = str("");
    if !maintainer::pack_context(rows, snapshots, 8192, expected) || !maintainer::pack_located_context(rows, loc, 8192, actual) || actual != expected || find(actual, "matched_source") < 0 { return false; }
    // Same-size mutation with an otherwise valid identity must not replay.
    let at = find(raw, "Other"); let changed = str(raw[..at], "False", raw[at + 5..]); if !write_file(path, changed) { return false; } actual.clear(); actual.append("untouched");
    if maintainer::pack_located_context(rows, loc, 8192, actual) || actual != "untouched" { return false; }
    var loc2 = maintainer::SourceLocator {}; let wrong: const u8[:][1] = ["0000000000000000000000000000000000000000000000000000000000000000"];
    if maintainer::load_source_locator(loc2, blob, paths, wrong) { return false; }
    blob[blob.len - 1] ^= 1; var loc3 = maintainer::SourceLocator {}; return !maintainer::load_source_locator(loc3, blob, paths, pins);
}
