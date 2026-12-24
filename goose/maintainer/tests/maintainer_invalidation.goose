import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import json;
import testing from "../../../tools/vendor/goose-test/testing";

fn add(c: maintainer::Corpus&, id: i64, title: u8[:], ns: i64, rev: i64, body: u8[:]) -> bool {
    var raw = str("{\"query\":{\"pages\":[{\"pageid\":", id, ",\"ns\":", ns, ",\"title\":");
    json::format_string(raw, title);
    format(raw, ",\"revisions\":[{\"revid\":", rev, ",\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":");
    json::format_string(raw, body); raw.append("}}}]}]}}");
    return c.corpus_add(maintainer::corpus_site, raw) == maintainer::CorpusResult.Added;
}
fn invalidation_case() -> bool {
    var before = maintainer::Corpus {}; var after = maintainer::Corpus {};
    if !add(before, 1, "Alpha", 0, 10, "{{T}}") || !add(after, 1, "Alpha", 0, 10, "{{T}}") ||
       !add(before, 2, "Template:T", 10, 20, "old") || !add(after, 2, "Template:T", 10, 21, "new") ||
       !add(before, 3, "Generic", 0, 30, "[[Template:T]]") || !add(after, 3, "Generic", 0, 30, "[[Template:T]]") { return false; }
    let wiki = "Page:Alpha\trevision\t=10\nPage:Alpha\ttranscludes\tPage:Template:T\nPage:Generic\trevision\t=30\nPage:Generic\tlinks\tPage:Template:T\n";
    let ev = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\nPage:Alpha\ttranscludes\tPage:Template:T\tAlpha\t10\t1\tdirect\nPage:Generic\trevision\t=30\tGeneric\t30\t0\tdirect\nPage:Generic\tlinks\tPage:Template:T\tGeneric\t30\t1\tdirect\n";
    let event = "{\"query\":{\"recentchanges\":[{\"rcid\":1,\"pageid\":2,\"ns\":10,\"title\":\"Template:T\",\"revid\":21,\"old_revid\":20,\"type\":\"edit\",\"timestamp\":\"2026-01-01T00:01:00Z\"}]}}";
    let pin = source::sha256_hex(event);
    let change = [maintainer::InvalidationChange { 2, 20, 21, "2026-01-01T00:01:00Z", pin, event }];
    let parse = "{\"parse\":{\"title\":\"Alpha\",\"pageid\":1,\"revid\":10,\"templates\":[{\"title\":\"Template:T\",\"ns\":10}]}}";
    let sha = source::sha256_hex(parse);
    let capture = maintainer::ParseCapture { "Alpha", 0, 1, 10, "2026-01-01T00:00:00Z", sha, "https://www.poe2wiki.net" };
    let captures = [maintainer::InvalidationCapture { capture, parse }];
    var out = str("");
    if !maintainer::invalidate_sources(before, after, wiki, ev, wiki, ev, change, captures, 100, out) ||
        find(out, "\"total\":1") < 0 || find(out, "source_content_unchanged") < 0 ||
        find(out, "capture_predates_validated_dependency_source_event") < 0 || find(out, "\"title\":\"Generic\"") >= 0 { return false; }
    out.clear();
    if !maintainer::invalidate_sources(before, after, "", "", "", "", change, captures, 100, out) ||
        find(out, "\"total\":1") < 0 || find(out, "capture_predates_validated_dependency_source_event") < 0 { return false; }
    out.clear();
    let at = find(event, "\"rcid\""); let hidden = str(event[..at], "\"titlehidden\":false,", event[at..]);
    let hidden_sha = source::sha256_hex(hidden);
    let hidden_change = [maintainer::InvalidationChange { 2, 20, 21, "2026-01-01T00:01:00Z", hidden_sha, hidden }];
    return !maintainer::invalidate_sources(before, after, wiki, ev, wiki, ev, hidden_change, captures, 100, out) && out.len == 0;
}
fn test_invalidation(t: Test&) { t.truth(invalidation_case()); }
