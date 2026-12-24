import game from "../game";
import storage from "../storage";
import source from "../source";
import maintainer from "../maintainer";
import profiling from "../profiling";
import dictionary;
import json;
import os;
import std;

// Bounded offline inputs. The general relationship explorer and its native
// game-fact producer remain independent of this index.
let MAX_SNAPSHOT = 64 * 1024 * 1024;
let MAX_BATCH = 512 * 1024 * 1024;
let MAX_TSV = 256 * 1024 * 1024;
let MAX_PAGE = 4 * 1024 * 1024;
fn read_bounded(path: u8[:], max: i64, data: u8[>..]&) {
    let n = read_file(path, 0, max + 1, data);
    if n < 0 || n > max { abort(str("Cannot read bounded input: ", path)); }
}
fn bounded_number(raw: u8[:], low: i64, high: i64) -> i64 {
    fn invalid() { abort(str("Expected a decimal limit from ", low, " to ", high)); }
    for ch in raw { if ch < '0' || ch > '9' { invalid(); } }
    let n, ok = parse_int(raw);
    if !ok || n < low || n > high { invalid(); }
    return n;
}
fn fact_row(row: u8[:]) -> bool {
    let source, rest, ok = split_once(row, '\t');
    let relation, target, found = split_once(rest, '\t');
    for ch in row { if ch == 0 || ch == '\r' { return false; } }
    let from = find(source, ":"); let to = find(target, ":");
    return ok && found && from > 0 && from < source.len - 1 && relation.len > 0 && target.len >= 2 &&
           (target[0] == '=' || (to > 0 && to < target.len - 1)) && !contains(target, '\t');
}
fn citation_rows(facts: u8[:], citations: u8[:], title: u8[:], revision: i64, lines: i64) -> bool {
    if facts.len == 0 { return citations.len == 0; }
    if facts[facts.len - 1] != '\n' || citations.len == 0 || citations[citations.len - 1] != '\n' { return false; }
    var covered = dictionary<const u8[:], bool> {};
    for row in split(facts[..facts.len - 1], '\n') {
        if !fact_row(row) { return false; }
        covered.insert(row, false);
    }
    for row in split(citations[..citations.len - 1], '\n') {
        if contains(row, '\r') { return false; }
        let fields = split(row, '\t');
        if fields.len != 7 || fields[3] != title { return false; }
        let rev, ok = parse_int(fields[4]); let line, good = parse_int(fields[5]);
        if !ok || rev != revision || !good || line < 0 || line > lines { return false; }
        if fields[6] != "direct" && fields[6] != "candidate" && fields[6] != "unresolved" { return false; }
        let triple = row[..fields[0].len + fields[1].len + fields[2].len + 2];
        if line == 0 && (fields[6] != "direct" || triple != str("Page:", title, "\trevision\t=", revision)) { return false; }
        let found = covered.get(triple);
        if !found { return false; }
        found = true;
    }
    var complete = true;
    covered.each() { key, cited => if !cited { complete = false; } };
    return complete;
}
fn index(args: u8[:][:]) {
    let prefix = args[0];
    if prefix.len == 0 || args.len < 2 || args.len > 4097 { abort("Expected an output prefix and 1 to 4096 API snapshots"); }
    let facts_path = str(prefix, ".facts.tsv"); let evidence_path = str(prefix, ".evidence.tsv");
    var facts = profiling::Facts {}; var evidence = str("");
    var titles = str("");
    var seen = dictionary<const u8[:], bool> {};
    var revisions = dictionary<i64, bool> {};
    var total = 0;
    for path in args[1..] {
        if path == facts_path || path == evidence_path { abort("Input and output paths overlap"); }
        var raw = str(""); read_bounded(path, MAX_SNAPSHOT, raw);
        total += raw.len; if total > MAX_BATCH { abort("Snapshot batch exceeds 512 MiB"); }
        let valid = profiling::wiki_snapshot_pages(raw, true) { title, ns, revision, model, content =>
            let canonical = maintainer::wiki_title(title);
            if !maintainer::wiki_api_title_chars(title) || !maintainer::wiki_api_title(ns, canonical) ||
               content.len > MAX_PAGE || seen.contains(canonical) || revisions.contains(revision) {
                abort(str("Invalid or repeated page/revision: ", title));
            }
            let at = titles.len; titles.append(canonical);
            seen.insert(titles[at..], true); revisions.insert(revision, true);
            let f = facts.rows.len; let e = evidence.len;
            format(facts.rows, "Page:", canonical, "\trevision\t=", revision, "\n");
            format(evidence, facts.rows[f..facts.rows.len - 1], "\t", canonical, "\t", revision, "\t0\tdirect\n");
            if !maintainer::extract_wiki_page(facts, evidence, canonical, ns, revision, model, content) {
                abort(str("Unable to index: ", canonical, " (", model, ")"));
            }
            var lines = 1;
            for ch in content { if ch == '\n' { lines++; } }
            if facts.rows.len > MAX_TSV || evidence.len > MAX_TSV ||
               !citation_rows(facts.rows[f..], evidence[e..], canonical, revision, lines) {
                abort(str("Invalid or excessive facts/evidence: ", canonical));
            }
        };
        if !valid { abort(str("Invalid or incomplete MediaWiki snapshot: ", path)); }
    }
    // Both files are prepared and validated before the first publish.
    if !write_file_atomic(facts_path, facts.rows) || !write_file_atomic(evidence_path, evidence) {
        abort("Cannot save the wiki index");
    }
}
fn json_fields(obj: json::Node?, allowed: const u8[:][:], minimum: i64) -> bool {
    if !profiling::snapshot_object(obj) { return false; }
    guard obj else { return false; }
    var n = 0; var valid = true;
    json::each(obj) { member => n++; if !contains(allowed, member.key) { valid = false; } };
    return valid && n >= minimum && n <= allowed.len;
}
fn json_string(obj: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(obj, key));
    if !ok { abort(str("Expected string JSON field: ", key)); }
    return value;
}
fn json_int(obj: json::Node&, key: u8[:]) -> i64 {
    let value, ok = json::as_i64(json::member(obj, key));
    if !ok { abort(str("Expected integer JSON field: ", key)); }
    return value;
}
fn parse_document(path: u8[:], limit: i64, raw: u8[>..]&, nodes: json::Node[>..]&, decoded: u8[>..]&) -> json::Node& {
    read_bounded(path, limit, raw);
    if !source::valid_utf8(raw) { abort("Invalid UTF-8 JSON input"); }
    let root, error = json::parse(raw, nodes, decoded);
    guard root else { abort(str("Invalid JSON: ", path)); }
    return root;
}
fn with_snapshots<F>(paths: u8[:][:]) {
    if paths.len < 1 || paths.len > 4096 { abort("Expected 1 to 4096 API snapshots"); }
    var raw = str(""); var snapshots: const u8[:][>..] = [];
    for path in paths {
        let start = raw.len;
        read_bounded(path, min(MAX_SNAPSHOT, MAX_BATCH - start), raw);
        snapshots.push(raw[start..]);
    }
    F(snapshots[..]);
}
fn context(args: u8[:][:]) {
    let limit = bounded_number(args[1], 256, 16 * 1024 * 1024);
    var retrieval = str(""); read_bounded(args[0], maintainer::max_fact_bytes, retrieval);
    var out = str("");
    with_snapshots(args[2..]) { snapshots =>
        if !maintainer::pack_context(retrieval, snapshots, limit, out) { abort("Invalid retrieval or source snapshots"); }
    };
    if out.len > limit { abort("Context exceeds byte budget"); }
    write_stdout(out);
}
fn prose(args: u8[:][:]) {
    let limit = bounded_number(args[2], 1, 1000); let bytes = bounded_number(args[3], 256, 16 * 1024 * 1024);
    if args[1].len == 0 || args[1].len > 256 { abort("Expected a nonempty QUERY of at most 256 bytes"); }
    var retrieval = str("");
    if args[0] != "-" { read_bounded(args[0], maintainer::max_fact_bytes, retrieval); }
    var out = str("");
    with_snapshots(args[4..]) { snapshots =>
        if !maintainer::search_prose(snapshots, args[1], retrieval, limit, bytes, out) { abort("Invalid prose search inputs"); }
    };
    if out.len > bytes { abort("Prose search exceeds byte budget"); }
    write_stdout(out);
}
fn read_retrieval_inputs(args: u8[:][:], game: u8[>..]&, wiki: u8[>..]&, evidence: u8[>..]&) {
    read_bounded(args[0], maintainer::max_fact_bytes, game);
    read_bounded(args[1], maintainer::max_fact_bytes - game.len, wiki);
    read_bounded(args[2], maintainer::max_fact_bytes, evidence);
}
fn query_batch(args: u8[:][:]) {
    var raw = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let requests .= parse_document(args[3], 256 * 1024, raw, nodes, decoded);
    if !profiling::snapshot_array(requests) { abort("Expected JSON array of query requests"); }
    var queries: maintainer::RetrievalQuery[>..] = [];
    json::each(requests) { row =>
        if queries.len >= maintainer::max_queries || !json_fields(row, ["query", "limit"], 2) {
            abort("Expected 1 to 100 query objects with query and limit fields");
        }
        queries.push(maintainer::RetrievalQuery { json_string(row, "query"), json_int(row, "limit") });
    };
    if queries.len == 0 { abort("Expected at least one query request"); }
    var game = str(""); var wiki = str(""); var evidence = str("");
    read_retrieval_inputs(args, game, wiki, evidence);
    var line = str("");
    // The native API validates the shared corpus and aggregate row allowance
    // before invoking any callback. Individual query failures remain local.
    let ok = maintainer::retrieve_many(game, wiki, evidence, queries) { i, valid, result =>
        line.clear();
        format(line, "{\"index\":", i+1, ",\"query\":"); json::format_string(line, queries[i].query);
        format(line, ",\"limit\":", queries[i].limit, ",\"ok\":", if valid { "true" } else { "false" }, ",\"tsv\":");
        if valid { json::format_string(line, result); } else { line.append("null"); }
        line.append("}\n"); write_stdout(line);
    };
    if !ok { abort("Invalid batch retrieval corpus or aggregate limit"); }
}
fn load_corpus(c: maintainer::Corpus&, path: u8[:], prior: maintainer::Corpus? = null) {
    var spec = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let root .= parse_document(path, 4 * 1024 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["site", "batches", "inventory"], 2) { abort("Invalid corpus specification"); }
    let site = json_string(root, "site");
    let batches = json::member(root, "batches"); guard batches else { abort("Expected corpus batches array"); }
    if !profiling::snapshot_array(batches) { abort("Expected corpus batches array"); }
    var count = 0;
    json::each(batches) { batch =>
        count++; if count > maintainer::corpus_max_batches || !json_fields(batch, ["path", "format"], 2) { abort("Invalid corpus batch"); }
        let name = json_string(batch, "path"); let kind = json_string(batch, "format");
        if name.len == 0 || contains(name, 0) { abort("Invalid corpus batch path"); }
        let format = if kind == "api" { maintainer::CorpusFormat.Api } else if kind == "jsonl" { maintainer::CorpusFormat.JsonLines }
                     else { abort("Unsupported corpus batch format"); };
        var raw = str(""); read_bounded(name, maintainer::corpus_max_batch, raw);
        let result = maintainer::corpus_add(c, site, raw, format, prior);
        if result != maintainer::CorpusResult.Added && result != maintainer::CorpusResult.Reused { abort(str("Corpus batch rejected: ", result, " (", name, ")")); }
    };
    if count == 0 { abort("Expected at least one corpus batch"); }
    let inventory = json::member(root, "inventory");
    if inventory {
        if !json_fields(inventory, ["path", "complete_namespaces"], 2) { abort("Invalid inventory specification"); }
        let name = json_string(inventory, "path");
        if name.len == 0 || contains(name, 0) { abort("Invalid inventory path"); }
        let scope = json::member(inventory, "complete_namespaces"); guard scope else { abort("Invalid complete namespace list"); }
        if !profiling::snapshot_array(scope) { abort("Invalid complete namespace list"); }
        var namespaces: i64[>..] = [];
        json::each(scope) { n =>
            let id, ok = json::as_i64(n);
            if !ok || namespaces.len >= 128 { abort("Invalid complete namespace ID"); }
            namespaces.push(id);
        };
        var raw = str(""); read_bounded(name, maintainer::corpus_max_batch, raw);
        let result = maintainer::corpus_verify_inventory(c, site, raw, namespaces);
        if result != maintainer::CorpusResult.Complete && result != maintainer::CorpusResult.Incomplete { abort(str("Inventory rejected: ", result)); }
    }
}
fn corpus(args: u8[:][:]) {
    var before = maintainer::Corpus {};
    load_corpus(before, args[0]); var out = str("");
    if args.len == 2 {
        var after = maintainer::Corpus {};
        load_corpus(after, args[1], before);
        maintainer::corpus_delta(before, after, out);
    } else { maintainer::corpus_manifest(before, out); }
    write_stdout(out);
}
fn observe(args: u8[:][:]) {
    var spec = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let root .= parse_document(args[0], 64 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["title", "ns", "pageid", "revid", "captured_at", "sha256", "site"], 7) { abort("Invalid parse capture metadata"); }
    let capture = maintainer::ParseCapture {
        title: json_string(root, "title"), ns: json_int(root, "ns"), pageid: json_int(root, "pageid"),
        revid: json_int(root, "revid"), captured_at: json_string(root, "captured_at"),
        sha256: json_string(root, "sha256"), site: json_string(root, "site"),
    };
    var raw = str(""); var wiki = str(""); var evidence = str("");
    read_bounded(args[1], MAX_SNAPSHOT, raw); read_bounded(args[2], MAX_TSV, wiki); read_bounded(args[3], MAX_TSV, evidence);
    var observations = str(""); var coverage = str(""); var comparison = str("");
    if !maintainer::compare_observed(raw, capture, wiki, evidence, observations, coverage, comparison, source::sha256_hex) {
        abort("Invalid parse capture or static index");
    }
    fn save(suffix: u8[:], bytes: u8[:]) {
        let path = str(args[4], suffix);
        if contains(args[..4], path[..]) || !write_file_atomic(path, bytes) { abort(str("Cannot save ", path)); }
    }
    if args[4].len == 0 { abort("Expected nonempty observed output prefix"); }
    // Validate all output paths before replacing any file.
    for suffix in [".observed.tsv", ".coverage.tsv", ".comparison.tsv"] {
        if contains(args[..4], str(args[4], suffix)[..]) { abort("Input and output paths overlap"); }
    }
    save(".observed.tsv", observations); save(".coverage.tsv", coverage); save(".comparison.tsv", comparison);
}
fn main() {
    let a = args();
    if a.len >= 4 && a[1] == "index" { index(a[2..]); return; }
    if a.len >= 5 && a[1] == "context" { context(a[2..]); return; }
    if a.len >= 7 && a[1] == "prose" { prose(a[2..]); return; }
    if a.len == 6 && a[1] == "query-batch" { query_batch(a[2..]); return; }
    if (a.len == 3 && a[1] == "corpus-manifest") || (a.len == 4 && a[1] == "corpus-delta") { corpus(a[2..]); return; }
    if a.len == 7 && a[1] == "observe" { observe(a[2..]); return; }
    if a.len == 7 && (a[1] == "query" || a[1] == "patch" || a[1] == "wiki-impact") {
        let limit = bounded_number(a[6], 1, 1000);
        var old = str(""); var game = str(""); var wiki = str(""); var evidence = str(""); var result = str("");
        if a[1] == "query" {
            if a[5].len == 0 || a[5].len > 256 { abort("Expected a nonempty QUERY of at most 256 bytes"); }
            read_retrieval_inputs(a[2..5], game, wiki, evidence);
            if !maintainer::retrieve(game, wiki, evidence, a[5], limit, result) { abort("Invalid retrieval inputs"); }
        } else {
            read_bounded(a[2], MAX_TSV, old); read_bounded(a[3], MAX_TSV, game);
            read_bounded(a[4], MAX_TSV, wiki); read_bounded(a[5], MAX_TSV, evidence);
            let ok = if a[1] == "patch" { maintainer::plan_patch(old, game, wiki, evidence, limit, result) }
                     else { maintainer::plan_wiki_change(old, game, wiki, evidence, limit, result) };
            if !ok { abort("Invalid change inputs"); }
        }
        write_stdout(result); return;
    }
    abort("maintainer index OUTPUT_PREFIX API_JSON... | maintainer query GAME_FACTS WIKI_FACTS EVIDENCE QUERY LIMIT | maintainer patch OLD_FACTS NEW_FACTS WIKI_FACTS EVIDENCE LIMIT | maintainer context RETRIEVAL_TSV BYTE_LIMIT API_JSON... | maintainer wiki-impact OLD_WIKI OLD_EVIDENCE NEW_WIKI NEW_EVIDENCE LIMIT | maintainer query-batch GAME_FACTS WIKI_FACTS EVIDENCE REQUESTS_JSON | maintainer prose TSV_OR_DASH QUERY LIMIT BYTE_LIMIT API_JSON... | maintainer corpus-manifest SPEC_JSON | maintainer corpus-delta OLD_SPEC NEW_SPEC | maintainer observe CAPTURE_JSON PARSE_JSON WIKI_FACTS WIKI_EVIDENCE OUTPUT_PREFIX");
}
