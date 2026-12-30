import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import storage from "../../storage";
import source from "../../source";
import std;
import json;
import dictionary;
import testing;

fn archive_row(out: u8[>..]&, id: i64, title: u8[:], rev: i64, body: u8[:]) {
    format(out, "{\"page_id\":", id, ",\"title\":"); json::format_string(out, title);
    format(out, ",\"namespace\":0,\"revision\":", rev, ",\"model\":\"wikitext\",\"server_time\":\"2026-01-01T00:00:00Z\",\"text\":");
    json::format_string(out, body); out.append("}\n");
}
fn api_current(id: i64, title: u8[:], rev: i64, body: u8[:], stamp: u8[:] = "2026-01-02T00:01:00Z") -> u8[>..] {
    var out = str("{\"batchcomplete\":true,\"curtimestamp\":\"2026-01-02T01:00:00Z\",\"query\":{\"pages\":[{\"pageid\":", id, ",\"title\":");
    json::format_string(out, title); format(out, ",\"ns\":0,\"lastrevid\":", rev, ",\"revisions\":[{\"revid\":", rev, ",\"timestamp\":");
    json::format_string(out, stamp); out.append(",\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":"); json::format_string(out, body); out.append("}}}]}]}}"); return out;
}
fn refresh_plan(body: u8[:], timestamp: u8[:] = "2026-01-02T00:01:00Z", newrev: i64 = 21) -> u8[>..] {
    var raw = str("{\"format\":\"maintainer.refresh_discovery.v1\",\"site\":\"https://www.poe2wiki.net/api.php\",\"site_binding\":\"declared\",\"retention_continuity\":\"not_established\",\"complete_namespace_claim\":false,\"publish_authorized\":false,\"window_gap\":false,\"older_window\":false,\"window_start\":\"2026-01-01T00:00:00Z\",\"window_end\":\"2026-01-02T01:00:00Z\",\"prior_cursor\":{\"through\":\"2026-01-01T00:00:00Z\",\"rcid\":10},\"next_cursor\":{\"through\":\"2026-01-02T01:00:00Z\",\"rcid\":11},\"capture_sha256\":[\"", source::sha256_hex("capture"), "\"],\"coverage\":{\"terminal_response\":true,\"included_tasks\":1,\"omitted_tasks\":0},\"tasks\":[{\"pageid\":2,\"prior_pageid\":2,\"prior_revision\":20,\"prior_namespace\":0,\"prior_title\":\"B\",\"prior_content_sha256\":\"", source::sha256_hex(body), "\",\"last_observed_title\":\"B\",\"last_observed_namespace\":0,\"last_observed_move_target\":null,\"move_target_namespace\":null,\"highest_observed_revision\":", newrev, ",\"status\":\"refresh_revision\",\"event_kinds\":[\"edit\"],\"first_observed_timestamp\":\"2026-01-02T00:01:00Z\",\"last_observed_timestamp\":\"2026-01-02T00:03:00Z\",\"highest_revision_timestamp\":");
    json::format_string(raw, timestamp); raw.append(",\"first_rcid\":11,\"last_rcid\":11,\"review_only\":true,\"generation_chain_ok\":true,\"generation_eligible\":true}]}"); return raw;
}
