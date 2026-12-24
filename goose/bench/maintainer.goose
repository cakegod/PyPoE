import gems from "../gems";
import formats from "../formats";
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
// Local artifact generations are immutable. Publish a completion marker last
// after staging all members; existing paths are never replaced. Exclusive
// ownership of the prefix is required (Goose rename overwrites if raced).
struct OutputPart { suffix: const u8[:], data: const u8[:] }
fn path_parent(path: u8[:]) -> u8[>..] {
    var slash = -1;
    for ch, i in path { if ch == '/' { slash = i; } }
    if slash < 0 { return str("."); }
    if slash == 0 { return str("/"); }
    return str(path[..slash]);
}
fn path_leaf(path: u8[:]) -> const u8[:] {
    var at = 0;
    for ch, i in path { if ch == '/' { at = i + 1; } }
    return path[at..];
}
fn path_free(path: u8[:]) -> bool {
    if path.len == 0 || path_leaf(path).len == 0 { return false; }
    for ch in path { if ch < 32 || ch == 127 { return false; } }
    var entries = str("");
    let parent = path_parent(path);
    if !list_dir(parent, entries) { return false; }
    return !contains(split(entries, '\n'), path_leaf(path));
}
fn publish_staged(prefix: u8[:], parts: OutputPart[:]) -> bool {
    if prefix.len == 0 || parts.len == 0 { return false; }
    let completion = str(prefix, ".complete.json");
    if !path_free(completion) { return false; }
    for part in parts {
        let destination = str(prefix, part.suffix);
        if !path_free(destination) { return false; }
    }
    let stage = str(prefix, ".stage-", time_ns(), "-", random_seed());
    if !path_free(stage) || !make_dir(stage) { return false; }
    var installed = 0;
    var done = false;
    defer {
        for part, i in parts {
            delete_file(str(stage, "/", i));
            if !done && i < installed { delete_file(str(prefix, part.suffix)); }
        }
        delete_file(str(stage, "/complete"));
        delete_dir(stage);
    }
    var marker = str("{\"format\":\"maintainer.output.v1\",\"files\":[");
    for part, i in parts {
        if !write_file_atomic(str(stage, "/", i), part.data) { return false; }
        if i > 0 { marker.push(','); }
        marker.append("{\"suffix\":"); json::format_string(marker, part.suffix);
        format(marker, ",\"bytes\":", part.data.len, "}");
    }
    marker.append("]}\n");
    if !write_file_atomic(str(stage, "/complete"), marker) { return false; }
    for part, i in parts {
        let destination = str(prefix, part.suffix);
        if !path_free(destination) || !rename_file(str(stage, "/", i), destination) { return false; }
        installed++;
    }
    if !path_free(completion) || !rename_file(str(stage, "/complete"), completion) { return false; }
    done = true;
    return true;
}
fn publish(prefix: u8[:], parts: OutputPart[:]) {
    if !publish_staged(prefix, parts) { abort(str("Cannot publish fresh output generation: ", prefix)); }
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
    publish(prefix, [OutputPart { ".facts.tsv", facts.rows }, OutputPart { ".evidence.tsv", evidence }]);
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
fn query_batch(args: u8[:][:], cited: bool = false) {
    var raw = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let requests .= parse_document(args[if cited { 2 } else { 3 }], 256 * 1024, raw, nodes, decoded);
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
    if cited { read_bounded(args[0], maintainer::max_fact_bytes, game); read_bounded(args[1], maintainer::max_fact_bytes, evidence); } else { read_retrieval_inputs(args, game, wiki, evidence); }
    var line = str("");
    // The native API validates the shared corpus and aggregate row allowance
    // before invoking any callback. Individual query failures remain local.
    let ok = maintainer::retrieve_many(game, wiki, evidence, queries, cited) { i, valid, result =>
        line.clear();
        format(line, "{\"index\":", i + 1, ",\"query\":"); json::format_string(line, queries[i].query);
        format(line, ",\"limit\":", queries[i].limit, ",\"ok\":", if valid { "true" } else { "false" }, ",\"tsv\":");
        if valid { json::format_string(line, result); } else { line.append("null"); }
        line.append("}\n"); write_stdout(line);
    };
    if !ok { abort("Invalid batch retrieval corpus or aggregate limit"); }
}
struct SourceBatch {
    path: const u8[:], kind: maintainer::CorpusFormat, digest: const u8[:] = "",
}
fn valid_digest(value: u8[:]) -> bool {
    if value.len != 64 { return false; }
    for ch in value { if !((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f')) { return false; } }
    return true;
}
fn read_pin(obj: json::Node&, key: u8[:], required: bool = true) -> const u8[:] {
    if !required && !json::member(obj, key) { return ""; }
    let pin = json_string(obj, key);
    if !valid_digest(pin) { abort(str("Invalid SHA256 pin: ", key)); }
    return pin;
}
fn with_source_spec<F>(path: u8[:]) {
    var raw = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let root .= parse_document(path, 4 * 1024 * 1024, raw, nodes, decoded);
    if !json_fields(root, ["site", "batches", "inventory"], 2) || json_string(root, "site") != maintainer::corpus_site { abort("Invalid corpus specification or site"); }
    let batches = json::member(root, "batches"); guard batches else { abort("Expected corpus batches array"); }
    if !profiling::snapshot_array(batches) { abort("Expected corpus batches array"); }
    var rows: SourceBatch[>..] = [];
    var paths = dictionary<const u8[:], bool> {};
    json::each(batches) { batch =>
        if rows.len >= maintainer::corpus_max_batches || !json_fields(batch, ["path", "format", "sha256"], 2) { abort("Invalid corpus batch"); }
        let name = json_string(batch, "path"); let kind = json_string(batch, "format");
        if name.len == 0 || contains(name, 0) || paths.contains(name) { abort("Invalid or repeated corpus batch path"); }
        paths.insert(name, true);
        let format = if kind == "api" { maintainer::CorpusFormat.Api } else if kind == "jsonl" { maintainer::CorpusFormat.JsonLines }
                     else { abort("Unsupported corpus batch format"); };
        rows.push(SourceBatch { name, format, read_pin(batch, "sha256", false) });
    };
    if rows.len == 0 { abort("Expected at least one corpus batch"); }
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
        F(rows[..], name, namespaces[..]);
    } else { let empty: i64[0] = []; F(rows[..], "", empty[..]); }
}
fn read_batch(batch: SourceBatch, out: u8[>..]&) {
    let at = out.len;
    read_bounded(batch.path, MAX_SNAPSHOT, out);
    if batch.digest.len > 0 && source::sha256_hex(out[at..]) != batch.digest { abort(str("Source SHA256 mismatch: ", batch.path)); }
}
fn load_corpus(c: maintainer::Corpus&, path: u8[:], prior: maintainer::Corpus? = null) {
    with_source_spec(path) { batches, inventory, namespaces =>
        var total = 0;
        for batch in batches {
            var raw = str(""); read_batch(batch, raw);
            total += raw.len; if total > 8 * 1024 * 1024 * 1024 { abort("Corpus input exceeds 8 GiB"); }
            let result = maintainer::corpus_add(c, maintainer::corpus_site, raw, batch.kind, prior);
            if result != maintainer::CorpusResult.Added && result != maintainer::CorpusResult.Reused { abort(str("Corpus batch rejected: ", result, " (", batch.path, ")")); }
        }
        if inventory.len > 0 {
            var raw = str(""); read_bounded(inventory, maintainer::corpus_max_batch, raw);
            let result = maintainer::corpus_verify_inventory(c, maintainer::corpus_site, raw, namespaces);
            if result != maintainer::CorpusResult.Complete && result != maintainer::CorpusResult.Incomplete { abort(str("Inventory rejected: ", result)); }
        }
    };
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
        title:  json_string(root, "title"), ns: json_int(root, "ns"), pageid: json_int(root, "pageid"),
        revid:  json_int(root, "revid"), captured_at: json_string(root, "captured_at"),
        sha256: json_string(root, "sha256"), site: json_string(root, "site"),
    };
    var raw = str(""); var wiki = str(""); var evidence = str("");
    read_bounded(args[1], MAX_SNAPSHOT, raw); read_bounded(args[2], MAX_TSV, wiki); read_bounded(args[3], MAX_TSV, evidence);
    var observations = str(""); var coverage = str(""); var comparison = str("");
    if !maintainer::compare_observed(raw, capture, wiki, evidence, observations, coverage, comparison, source::sha256_hex) {
        abort("Invalid parse capture or static index");
    }
    publish(args[4], [OutputPart { ".observed.tsv", observations }, OutputPart { ".coverage.tsv", coverage }, OutputPart { ".comparison.tsv", comparison }]);
}
// Source generation manifests select current rows from immutable historical
// artifacts. Pins must be explicit, and the supplied paths must describe the
// exact source set named in the manifest, not an ordinary corpus union.
// Completion is a local publication check, not an authenticity certificate.
// A separately supplied generation source spec may relocate raw artifacts,
// but the original manifest/sibling publication must have completed.
fn completed(prefix: u8[:], suffixes: const u8[:][:]) -> bool {
    var raw = str(""); let n = read_file(str(prefix, ".complete.json"), 0, 65537, raw);
    if n <= 0 || n > 65536 || !source::valid_utf8(raw) { return false; }
    var nodes: json::Node[>..] = []; var decoded = str(""); let root, error = json::parse(raw, nodes, decoded);
    if !json_fields(root, ["format", "files"], 2) { return false; }
    let name, ok = json::as_string(json::member(root, "format")); let files = json::member(root, "files");
    if !ok || name != "maintainer.output.v1" || !profiling::snapshot_array(files) { return false; }
    guard files else { return false; }
    var valid = true; var seen = dictionary<const u8[:], bool> {};
    json::each(files) { entry =>
        if valid {
            let suffix, yes = json::as_string(json::member(entry, "suffix")); let bytes, good = json::as_i64(json::member(entry, "bytes"));
            if !json_fields(entry, ["suffix", "bytes"], 2) || !yes || !good || bytes < 0 || bytes > MAX_TSV || !contains(suffixes, suffix) || !seen.insert(suffix, true) { valid = false; }
            else {
                var probe = str(""); let at = max(bytes - 1, 0);
                let expected = if bytes == 0 { 0 } else { 1 }; valid = read_file(str(prefix, suffix), at, 2, probe) == expected;
            }
        }
    };
    return valid && seen.count == suffixes.len;
}
fn ordered_generation(g: maintainer::ActiveGeneration&, batches: SourceBatch[:], ordered: SourceBatch[>..]&) {
    if batches.len != g.sources.len { abort("Generation source count mismatch"); }
    for a, i in g.sources {
        let batch = batches[i]; var pin = str(""); maintainer::corpus_digest_text(pin, a.digest);
        if batch.digest != pin || batch.kind != a.format || !starts_with(batch.path, "/") { abort("Generation requires exact ordered source pins and absolute paths"); }
        ordered.push(batch);
    }
}

fn with_generation<F>(manifest: u8[:], spec: u8[:], verify: bool = true) {
    if !ends_with(manifest, ".generation.bin") || !completed(manifest[..manifest.len - ".generation.bin".len], [".generation.bin", ".source-spec.json"]) { abort("Missing or invalid active generation completion marker"); }
    var data = str(""); read_bounded(manifest, maintainer::generation_max, data);
    var db = maintainer::Corpus {}; var g = maintainer::ActiveGeneration { active: db };
    if !maintainer::generation_load_manifest(g, data) { abort("Invalid generation manifest"); }
    with_source_spec(spec) { batches, inventory, namespaces =>
        if inventory.len > 0 { abort("Active generation does not establish inventory completeness"); }
        var ordered: SourceBatch[>..] = []; ordered_generation(g, batches, ordered);
        if verify {
            for batch, i in ordered {
                var raw = str(""); read_bounded(batch.path, g.sources[i].bytes, raw);
                if !maintainer::generation_verify_source(g, raw, batch.kind, batch.digest) { abort(str("Invalid generation source: ", batch.path)); }
            }
            if !maintainer::generation_seal(g) { abort("Cannot seal active generation"); }
        }
        F(g, ordered[..]);
        if !g.ready { abort("Active generation was not fully verified"); }
    };
}
fn collect_generation(g: maintainer::ActiveGeneration&, batches: SourceBatch[:], changed: bool = false) {
    for batch in batches {
        if batch.digest.len == 0 || !starts_with(batch.path, "/") { abort("Generation requires explicit SHA256 source pins and absolute source paths"); }
        var raw = str(""); read_bounded(batch.path, MAX_SNAPSHOT, raw);
        let ok = if changed { maintainer::generation_add_changed_source(g, raw, batch.kind, batch.digest) }
                 else { maintainer::generation_add_source(g, raw, batch.kind, batch.digest) };
        if !ok { abort(str("Invalid generation source: ", batch.path)); }
    }
    if !maintainer::generation_seal(g) { abort("Cannot seal generation"); }
}
fn generation_output(prefix: u8[:], g: maintainer::ActiveGeneration&, batches: SourceBatch[:]) {
    var manifest = str("");
    if !maintainer::generation_manifest(g, manifest) { abort("Cannot serialize generation"); }
    var spec = str("{\"site\":"); json::format_string(spec, maintainer::corpus_site); spec.append(",\"batches\":[");
    for a, i in g.sources {
        var pin = str(""); maintainer::corpus_digest_text(pin, a.digest);
        var found = -1;
        for b, j in batches { if b.digest == pin && b.kind == a.format { found = j; break; } }
        if found < 0 { abort("Generation output source unavailable"); }
        if i > 0 { spec.push(','); }
        spec.append("{\"path\":"); json::format_string(spec, batches[found].path);
        spec.append(",\"format\":"); json::format_string(spec, if a.format == maintainer::CorpusFormat.Api { "api" } else { "jsonl" });
        spec.append(",\"sha256\":"); json::format_string(spec, pin); spec.push('}');
    }
    spec.append("]}\n");
    publish(prefix, [OutputPart { ".generation.bin", manifest }, OutputPart { ".source-spec.json", spec }]);
}
fn generation_base(args: u8[:][:]) {
    with_source_spec(args[1]) { batches, inventory, namespaces =>
        if inventory.len > 0 { abort("Generation inventory unsupported"); }
        var db = maintainer::Corpus {}; var g = maintainer::ActiveGeneration { active: db };
        collect_generation(g, batches);
        generation_output(args[0], g, batches);
    };
}
fn generation_apply(args: u8[:][:]) {
    var plan = str(""); read_bounded(args[4], 16 * 1024 * 1024, plan);
    if !valid_digest(args[5]) { abort("Expected exact refresh-plan SHA256"); }
    with_generation(args[1], args[2], true) { prior, previous =>
        with_source_spec(args[3]) { changed, inventory, namespaces =>
            if inventory.len > 0 { abort("Changed source inventory unsupported"); }
            var db = maintainer::Corpus {}; var captured = maintainer::ActiveGeneration { active: db };
            var current = maintainer::Corpus {}; var next = maintainer::ActiveGeneration { active: current };
            collect_generation(captured, changed, true);
            if !maintainer::generation_apply(prior, captured, plan, args[5], next) { abort("Refresh plan or changed capture does not bind to prior generation"); }
            var sources: SourceBatch[>..] = []; sources.append(previous); sources.append(changed);
            generation_output(args[0], next, sources);
        };
    };
}
fn with_locator<F>(manifest: u8[:], spec: u8[:]) {
    var raw = str(""); read_bounded(manifest, maintainer::locator_max, raw);
    with_source_spec(spec) { batches, inventory, namespaces =>
        if inventory.len > 0 { abort("Locator does not consume inventory"); }
        var paths: const u8[:][>..] = []; var pins: const u8[:][>..] = [];
        for b in batches {
            if b.kind != maintainer::CorpusFormat.JsonLines { abort("Located source requires JSONL shards"); }
            paths.push(b.path); pins.push(b.digest);
        }
        var locator = maintainer::SourceLocator {};
        if !maintainer::load_source_locator(locator, raw, paths, pins) { abort("Invalid source locator"); }
        F(locator);
    };
}
fn source_locator(args: u8[:][:]) {
    with_source_spec(args[1]) { batches, inventory, namespaces =>
        if inventory.len > 0 { abort("Locator does not consume inventory"); }
        var paths: const u8[:][>..] = []; var pins: const u8[:][>..] = [];
        for b in batches {
            if b.kind != maintainer::CorpusFormat.JsonLines { abort("Located source requires JSONL shards"); }
            paths.push(b.path); pins.push(b.digest);
        }
        var out = str("");
        if !maintainer::build_source_locator(paths, out, pins) { abort("Cannot build source locator"); }
        publish(args[0], [OutputPart { ".source-locator.bin", out }]);
    };
}
fn generation_read(g: maintainer::ActiveGeneration&, paths: SourceBatch[:], i: i64, out: u8[>..]&) -> bool {
    let at = out.len;
    let n = read_file(paths[i].path, 0, g.sources[i].bytes + 1, out);
    return n == g.sources[i].bytes && out.len - at == n;
}
fn located_context(args: u8[:][:]) {
    let bytes = bounded_number(args[1], 256, 16 * 1024 * 1024);
    var retrieval = str(""); var out = str(""); read_bounded(args[0], maintainer::max_fact_bytes, retrieval);
    with_locator(args[2], args[3]) { locator =>
        if !maintainer::pack_located_context(retrieval, locator, bytes, out) { abort("Cannot pack located context"); }
    };
    write_stdout(out);
}
fn active_context(args: u8[:][:]) {
    let bytes = bounded_number(args[1], 256, 16 * 1024 * 1024);
    var retrieval = str(""); var out = str(""); read_bounded(args[0], maintainer::max_fact_bytes, retrieval);
    with_generation(args[3], args[4], true) { g, paths =>
        fn read(i: i64, raw: u8[>..]&) -> bool { return generation_read(g, paths, i, raw); }
        if !maintainer::pack_active_context(retrieval, g, bytes, out, read) { abort("Cannot pack active context"); }
    };
    write_stdout(out);
}
fn investigate(args: u8[:][:], located: bool = false) {
    let rows = bounded_number(args[4], 1, 1000); let bytes = bounded_number(args[5], 256, 16 * 1024 * 1024);
    var raw = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let requests .= parse_document(args[3], 256 * 1024, raw, nodes, decoded);
    if !profiling::snapshot_array(requests) { abort("Expected investigation requests array"); }
    var queries: maintainer::InvestigationQuery[>..] = [];
    json::each(requests) { row =>
        if queries.len >= 32 || !json_fields(row, ["query", "limit", "prose_query", "prose_limit"], 2) { abort("Invalid investigation request"); }
        let prose = json::member(row, "prose_query"); let count = json::member(row, "prose_limit");
        if (prose && !count) || (!prose && count) { abort("Optional prose fields must be paired"); }
        queries.push(maintainer::InvestigationQuery { query: json_string(row, "query"), limit: json_int(row, "limit"),
            prose_query: if prose { json_string(row, "prose_query") } else { "" }, prose_limit: if count { json_int(row, "prose_limit") } else { 0 } });
    };
    var game = str(""); var wiki = str(""); var evidence = str(""); var out = str(""); read_retrieval_inputs(args[..3], game, wiki, evidence);
    if located {
        if args.len != 8 { abort("Expected locator and source spec"); }
        with_locator(args[6], args[7]) { locator =>
            if !maintainer::investigate_located(game, wiki, evidence, locator, queries, rows, bytes, out) { abort("Invalid located investigation"); }
        };
    } else if args[6] == "--generation" {
        if args.len != 9 { abort("Expected --generation MANIFEST SOURCE_SPEC"); }
        with_generation(args[7], args[8], true) { g, paths =>
            fn read(i: i64, b: u8[>..]&) -> bool { return generation_read(g, paths, i, b); }
            if !maintainer::investigate_active(game, wiki, evidence, g, queries, rows, bytes, out, read) { abort("Invalid active investigation"); }
        };
    } else {
        with_snapshots(args[6..]) { snapshots =>
            if !maintainer::investigate(game, wiki, evidence, snapshots, queries, rows, bytes, out) { abort("Invalid investigation"); }
        };
    }
    write_stdout(out);
}
fn field_edits(args: u8[:][:]) {
    let limit = bounded_number(args[3], 1, 1000); let bytes = bounded_number(args[4], 256, 16 * 1024 * 1024);
    var old = str(""); var now = str(""); var out = str(""); read_bounded(args[1], MAX_TSV, old); read_bounded(args[2], MAX_TSV, now);
    if args[5] == "--generation" {
        if args.len != 8 { abort("Expected --generation MANIFEST SOURCE_SPEC"); }
        with_generation(args[6], args[7], false) { g, paths =>
            var last = -1;
            fn read(i: i64, b: u8[>..]&) -> bool { last = i; return generation_read(g, paths, i, b); }
            if !maintainer::plan_active_field_edits(args[0], old, now, g, limit, bytes, out, read) {
                if !g.ready && last >= 0 { abort(str("Invalid active field source: ", paths[last].path)); }
                abort("Invalid active field-edit request");
            }
        };
    } else {
        with_snapshots(args[5..]) { snapshots =>
            if !maintainer::plan_field_edits(args[0], old, now, snapshots, limit, bytes, out) { abort("Invalid field-edit request"); }
        };
    }
    write_stdout(out);
}
fn with_parse_capture<F>(args: u8[:][:]) {
    if args.len == 0 { let none: maintainer::ParseCapture? = null; F(none, ""); return; }
    if args.len != 2 { abort("Expected paired capture metadata and parse JSON"); }
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let root .= parse_document(args[0], 64 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["title", "ns", "pageid", "revid", "captured_at", "sha256", "site"], 7) { abort("Invalid parse capture metadata"); }
    let capture = maintainer::ParseCapture { title: json_string(root, "title"), ns: json_int(root, "ns"), pageid: json_int(root, "pageid"), revid: json_int(root, "revid"), captured_at: json_string(root, "captured_at"), sha256: read_pin(root, "sha256"), site: json_string(root, "site") };
    var raw = str(""); read_bounded(args[1], MAX_SNAPSHOT, raw);
    let present: maintainer::ParseCapture? = capture; F(present, raw[..]);
}
fn coverage(args: u8[:][:], verified: bool) {
    let active = args[0] == "--generation";
    let at = if active { 3 } else { 1 };
    if args.len != at + 4 && args.len != at + 6 { abort("Invalid coverage arguments"); }
    if active && !verified { abort("Active source coverage requires verification"); }
    let limit = bounded_number(args[at + 3], 0, 10000);
    var game = str(""); var wiki = str(""); var evidence = str(""); var out = str(""); read_retrieval_inputs(args[at..at + 3], game, wiki, evidence);
    with_parse_capture(args[at + 4..]) { capture, parse_raw =>
        if active {
            with_generation(args[1], args[2], false) { g, paths =>
                var v = maintainer::CoverageVerification {};
                if !maintainer::init_active_coverage_verification(v, g, wiki, evidence) { abort("Invalid active coverage index"); }
                for batch, i in paths {
                    var data = str("");
                    if !generation_read(g, paths, i, data) || !maintainer::verify_active_coverage_source(v, g, i, data) { abort(str("Invalid active coverage source: ", batch.path)); }
                }
                if !maintainer::generation_seal(g) || !maintainer::audit_verified_active_coverage(g, v, game, wiki, evidence, limit, out, capture, parse_raw) { abort("Invalid active coverage report"); }
            };
        } else {
            var c = maintainer::Corpus {}; load_corpus(c, args[0]);
            if verified {
                var v = maintainer::CoverageVerification {};
                if !maintainer::init_coverage_verification(v, c, wiki, evidence) { abort("Invalid coverage index"); }
                with_source_spec(args[0]) { batches, inventory, namespaces =>
                    for batch in batches {
                        var data = str(""); read_batch(batch, data);
                        if !maintainer::verify_coverage_batch(v, c, data, batch.kind) { abort(str("Invalid coverage source: ", batch.path)); }
                    }
                };
                if !maintainer::audit_verified_coverage(c, v, game, wiki, evidence, limit, out, capture, parse_raw) { abort("Invalid verified coverage report"); }
            } else if !maintainer::audit_coverage(c, game, wiki, evidence, limit, out, capture, parse_raw) { abort("Invalid coverage report"); }
        }
    };
    write_stdout(out);
}
fn recent_changes(args: u8[:][:], active: bool = false) {
    let at = if active { 3 } else { 2 }; let limit = bounded_number(args[at], 1, 100000); let bytes = bounded_number(args[at + 1], 512, 16 * 1024 * 1024);
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let root .= parse_document(args[0], 4 * 1024 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["site", "start", "end", "prior_cursor", "batches"], 5) { abort("Invalid RecentChanges specification"); }
    let cursor = json::member(root, "prior_cursor"); guard cursor else { abort("Expected prior cursor"); }
    if !json_fields(cursor, ["through", "rcid"], 2) { abort("Invalid prior cursor"); }
    let window = maintainer::ChangeWindow { site: json_string(root, "site"), start: json_string(root, "start"), end: json_string(root, "end"), prior: maintainer::ChangeCursor { json_string(cursor, "through"), json_int(cursor, "rcid") } };
    let entries = json::member(root, "batches"); guard entries else { abort("Expected capture array"); }
    if !profiling::snapshot_array(entries) { abort("Expected capture array"); }
    var raw = str(""); var batches: maintainer::ChangeBatch[>..] = [];
    json::each(entries) { row =>
        if batches.len >= 4096 || !json_fields(row, ["path", "request_continue", "request_rccontinue", "sha256"], 3) { abort("Invalid RC capture input"); }
        let path = json_string(row, "path"); let pin = read_pin(row, "sha256", false); let at = raw.len;
        read_bounded(path, min(MAX_SNAPSHOT, MAX_BATCH - at), raw);
        if pin.len > 0 && source::sha256_hex(raw[at..]) != pin { abort(str("RecentChanges capture SHA256 mismatch: ", path)); }
        batches.push(maintainer::ChangeBatch { raw[at..], json_string(row, "request_continue"), json_string(row, "request_rccontinue") });
    };
    var out = str("");
    fn plan(prior: maintainer::Corpus?) {
        if !maintainer::plan_recent_changes(prior, window, batches, limit, bytes, out) { abort("Invalid RecentChanges capture chain"); }
    }
    if active {
        with_generation(args[1], args[2], true) { g, paths => plan(g.active); };
    } else {
        var c = maintainer::Corpus {};
        if args[1] != "-" { load_corpus(c, args[1]); plan(c); } else { plan(null); }
    }
    write_stdout(out);
}
fn official_tree(args: u8[:][:]) {
    var raw = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let root .= parse_document(args[0], 64 * 1024, raw, nodes, decoded);
    if !json_fields(root, ["revision", "sha256"], 2) { abort("Invalid official tree capture"); }
    let c = maintainer::OfficialTreeCapture { json_string(root, "revision"), read_pin(root, "sha256") };
    var tree = str(""); read_bounded(args[1], maintainer::official_tree_max, tree);
    let valid = maintainer::with_official_tree(c, tree) { sources, rows => publish(args[2], [OutputPart { ".sources.tsv", sources }, OutputPart { ".tree.tsv", rows }]); };
    if !valid { abort("Invalid official passive tree artifact"); }
}
// Source-index paths use one validated page decoder and optional local
// scanner cache. A missing, incompatible or damaged prior cache is a cold
// extraction, never authority or an excuse to omit current source checks.
fn prior_cache(prior: maintainer::IndexCache&, prefix: u8[:], key: u8[:]) {
    if !maintainer::index_key_valid(key) { abort("Invalid scanner key"); }
    if prefix == "-" { return; }
    let manifest = str(prefix, ".index-cache.bin"); let evidence = str(prefix, ".evidence.tsv");
    var data = str("");
    if completed(prefix, [".facts.tsv", ".evidence.tsv", ".index-cache.bin"]) &&
       read_file(manifest, 0, maintainer::index_max + 1, data) > 0 && data.len <= maintainer::index_max && maintainer::index_cache_load_file(prior, data, evidence, key) { return; }
    write_stderr("Prior index cache unavailable or incompatible; extracting current sources.\n");
}
fn index_result(build: maintainer::IndexBuild&, prefix: u8[:], key: u8[:], hits: i64, scans: i64, cache: bool) {
    if cache {
        var manifest = str(""); if !maintainer::index_cache_manifest(build, key, manifest) { abort("Cannot serialize index cache"); }
        publish(prefix, [OutputPart { ".facts.tsv", build.facts.rows }, OutputPart { ".evidence.tsv", build.evidence }, OutputPart { ".index-cache.bin", manifest }]);
    } else { publish(prefix, [OutputPart { ".facts.tsv", build.facts.rows }, OutputPart { ".evidence.tsv", build.evidence }]); }
    write_stderr(str("Index: ", hits, " reused, ", scans, " extracted\n"));
}
fn source_index(prefix: u8[:], key: u8[:], previous: u8[:], paths: u8[:][:], cache: bool, spec: bool = false) {
    var prior = maintainer::IndexCache {}; var build = maintainer::IndexBuild {}; prior_cache(prior, previous, key);
    var hits = 0; var scans = 0;
    fn add(title: u8[:], ns: i64, pageid: i64, revision: i64, model: u8[:], content: u8[:]) {
        let canonical = maintainer::wiki_title(title);
        if !maintainer::wiki_api_title_chars(title) { abort("Invalid page title"); }
        let result = maintainer::index_page(build, prior, key, canonical, ns, pageid, revision, model, content);
        if result == maintainer::IndexResult.Invalid { abort(str("Invalid or repeated page: ", title)); }
        if result == maintainer::IndexResult.Hit { hits++; } else { scans++; }
    }
    if spec || (paths.len == 2 && paths[0] == "--source-spec") {
        with_source_spec(paths[paths.len - 1]) { batches, inventory, namespaces =>
            // Inventory and complete namespace scopes are separate audit
            // inputs; extraction does not establish their completeness.
            var total = 0;
            for b in batches {
                var raw = str(""); read_batch(b, raw); total += raw.len; if total > 8 * 1024 * 1024 * 1024 { abort("Corpus input exceeds 8 GiB"); }
                let valid = maintainer::corpus_pages(raw, b.kind) { title, ns, id, latest, revision, model, content, offset, length => add(title, ns, id, revision, model, content); };
                if !valid { abort(str("Invalid source batch: ", b.path)); }
            }
        };
    } else {
        if paths.len < 1 || paths.len > 4096 { abort("Expected API snapshots or --source-spec SPEC_JSON"); }
        var total = 0;
        for path in paths {
            var raw = str(""); read_bounded(path, MAX_SNAPSHOT, raw); total += raw.len; if total > MAX_BATCH { abort("Snapshot batch exceeds 512 MiB"); }
            let valid = profiling::wiki_snapshot_pages_ids(raw, true) { title, ns, id, latest, revision, model, content =>
                if latest < 0 || (latest > 0 && latest < revision) { abort(str("Invalid captured latest revision: ", title)); }
                add(title, ns, id, revision, model, content);
            };
            if !valid { abort(str("Invalid API source: ", path)); }
        }
    }
    index_result(build, prefix, key, hits, scans, cache);
}
fn index_generation(args: u8[:][:]) {
    var prior = maintainer::IndexCache {}; var build = maintainer::IndexBuild {}; prior_cache(prior, args[2], args[1]);
    var hits = 0; var scans = 0;
    with_generation(args[3], args[4], false) { g, paths =>
        var accepted = true; let selected: bool[0] = [];
        fn read(i: i64, raw: u8[>..]&) -> bool { return generation_read(g, paths, i, raw); }
        let ok = maintainer::generation_active_pages(g, selected[..], read) { i, title, ns, pageid, latest, revision, model, content, offset, length =>
            if accepted {
                let result = maintainer::index_page(build, prior, args[1], title, ns, pageid, revision, model, content);
                if result == maintainer::IndexResult.Invalid { accepted = false; }
                else if result == maintainer::IndexResult.Hit { hits++; } else { scans++; }
            }
        };
        if !ok || !accepted { abort("Invalid active generation or index source"); }
    };
    index_result(build, args[0], args[1], hits, scans, true);
}
fn raw_lineage(args: u8[:][:], kind: u8[:]) {
    var specs = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let root .= parse_document(args[0], 1024 * 1024, specs, nodes, decoded);
    if !json_fields(root, ["build", "layout_sha256", "language", "tables"], 4) { abort("Invalid raw lineage source specification"); }
    let c = maintainer::WorldLineageCapture { json_string(root, "build"), read_pin(root, "layout_sha256"), json_string(root, "language") };
    var bytes = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    read_raw_sources(json::member(root, "tables"), bytes, inputs, 32);
    var ok = false;
    if kind == "world-lineage" {
        ok = maintainer::with_world_lineage(c, inputs) { sources, rows => publish(args[1], [OutputPart { ".sources.tsv", sources }, OutputPart { ".world.tsv", rows }]); };
    } else if kind == "crafting-lineage" {
        ok = maintainer::with_crafting_lineage(c, inputs) { sources, rows => publish(args[1], [OutputPart { ".sources.tsv", sources }, OutputPart { ".crafting.tsv", rows }]); };
    } else {
        ok = maintainer::with_quest_lineage(c, inputs) { sources, rows, index =>
            if args.len > 2 {
                var authored = str(maintainer::quest_authored_header); quest_authored(index, args[2..], authored);
                publish(args[1], [OutputPart { ".sources.tsv", sources }, OutputPart { ".quest.tsv", rows }, OutputPart { ".authored.tsv", authored }]);
            } else { publish(args[1], [OutputPart { ".sources.tsv", sources }, OutputPart { ".quest.tsv", rows }]); }
        };
    }
    if !ok { abort("Invalid raw source lineage input"); }
}
fn invalidation(args: u8[:][:]) {
    let limit = bounded_number(args[7], 0, 10000);
    var before = maintainer::Corpus {}; var after = maintainer::Corpus {}; load_corpus(before, args[0]); load_corpus(after, args[1]);
    var old = str(""); var oldev = str(""); var now = str(""); var nowev = str(""); var out = str("");
    read_bounded(args[2], MAX_TSV, old); read_bounded(args[3], MAX_TSV, oldev); read_bounded(args[4], MAX_TSV, now); read_bounded(args[5], MAX_TSV, nowev);
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = []; let root .= parse_document(args[6], 4 * 1024 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["changes", "captures"], 1) { abort("Invalid invalidation specification"); }
    let changed = json::member(root, "changes"); guard changed else { abort("Expected changed page records"); }
    if !profiling::snapshot_array(changed) { abort("Expected changed page records"); }
    var changes: maintainer::InvalidationChange[>..] = []; var raw = str("");
    json::each(changed) { row =>
        if changes.len >= 10000 || !json_fields(row, ["pageid", "old_revision", "new_revision", "observed_at", "source_capture_sha256", "source_capture"], 3) { abort("Invalid changed page record"); }
        let timed = json::member(row, "observed_at"); let pin = json::member(row, "source_capture_sha256"); let path = json::member(row, "source_capture");
        if (timed && (!pin || !path)) || (!timed && (pin || path)) { abort("Timestamp witnesses must be paired with exact capture bytes and SHA256"); }
        let at = raw.len;
        if path { read_bounded(json_string(row, "source_capture"), MAX_SNAPSHOT - at, raw); }
        changes.push(maintainer::InvalidationChange { pageid: json_int(row, "pageid"), old_revision: json_int(row, "old_revision"), new_revision: json_int(row, "new_revision"), observed_at: if timed { json_string(row, "observed_at") } else { "" }, source_capture_sha256: if pin { read_pin(row, "source_capture_sha256") } else { "" }, source_capture_raw: raw[at..] });
    };
    var captures: maintainer::InvalidationCapture[>..] = []; var capture_raw = str("");
    let captured = json::member(root, "captures");
    if captured {
        if !profiling::snapshot_array(captured) { abort("Invalid captured parse list"); }
        json::each(captured) { row =>
            if captures.len >= 256 || !json_fields(row, ["path", "site", "title", "ns", "pageid", "revid", "captured_at", "sha256"], 8) { abort("Invalid parse capture entry"); }
            let at = capture_raw.len; read_bounded(json_string(row, "path"), MAX_SNAPSHOT - at, capture_raw);
            let c = maintainer::ParseCapture { title: json_string(row, "title"), ns: json_int(row, "ns"), pageid: json_int(row, "pageid"), revid: json_int(row, "revid"), captured_at: json_string(row, "captured_at"), sha256: read_pin(row, "sha256"), site: json_string(row, "site") };
            captures.push(maintainer::InvalidationCapture { c, capture_raw[at..] });
        };
    }
    if !maintainer::invalidate_sources(before, after, old, oldev, now, nowev, changes, captures, limit, out) { abort("Invalid source invalidation inputs"); }
    write_stdout(out);
}
fn read_raw_sources(rows: json::Node?, bytes: u8[>..]&, inputs: maintainer::PassiveTopologyInput[>..]&, limit: i64) {
    if !profiling::snapshot_array(rows) { abort("Expected raw source array"); }
    guard rows else { abort("Missing raw source array"); }
    json::each(rows) { row =>
        if inputs.len >= limit || !json_fields(row, ["name", "path", "sha256"], 3) { abort("Invalid raw source entry"); }
        let at = bytes.len; read_bounded(json_string(row, "path"), min(MAX_SNAPSHOT, MAX_BATCH - at), bytes);
        inputs.push(maintainer::PassiveTopologyInput { json_string(row, "name"), read_pin(row, "sha256"), bytes[at..] });
    };
}
fn passive_topology(args: u8[:][:]) {
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let root .= parse_document(args[0], 1024 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["build", "layout_sha256", "tables", "graphs"], 4) { abort("Invalid topology source specification"); }
    let c = maintainer::PassiveTopologyCapture { json_string(root, "build"), read_pin(root, "layout_sha256") };
    var bytes = str(""); var tables: maintainer::PassiveTopologyInput[>..] = []; var graphs: maintainer::PassiveTopologyInput[>..] = [];
    read_raw_sources(json::member(root, "tables"), bytes, tables, 32); read_raw_sources(json::member(root, "graphs"), bytes, graphs, 256);
    let ok = maintainer::with_passive_topology(c, tables, graphs) { sources, rows => publish(args[1], [OutputPart { ".sources.tsv", sources }, OutputPart { ".topology.tsv", rows }]); };
    if !ok { abort("Invalid passive topology sources"); }
}
fn cargo_observed(args: u8[:][:]) {
    let limit = bounded_number(args[6], 0, 10000);
    var c = maintainer::Corpus {}; load_corpus(c, args[0]);
    var spec = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let root .= parse_document(args[3], 64 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["site", "captured_at", "request_sha256", "response_sha256"], 4) { abort("Invalid Cargo capture metadata"); }
    let capture = maintainer::CargoCapture { json_string(root, "site"), json_string(root, "captured_at"), read_pin(root, "request_sha256"), read_pin(root, "response_sha256") };
    var request = str(""); var response = str(""); var wiki = str(""); var evidence = str(""); var out = str("");
    read_bounded(args[4], 64 * 1024, request); read_bounded(args[5], 16 * 1024 * 1024, response); read_bounded(args[1], MAX_TSV, wiki); read_bounded(args[2], MAX_TSV, evidence);
    if !maintainer::audit_cargo_capture(c, request, response, capture, wiki, evidence, limit, out) { abort("Invalid Cargo capture or index"); }
    write_stdout(out);
}
fn patch_triage(args: u8[:][:], bound: bool = false) {
    let limit = bounded_number(args[5], 1, 1000); let bytes = bounded_number(args[6], 1024, 16 * 1024 * 1024);
    var spec = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let root .= parse_document(args[0], 64 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["old_build", "new_build", "old_sha256", "new_sha256", "wiki_sha256", "evidence_sha256", "generation_sha256"], 6) { abort("Invalid triage capture metadata"); }
    let capture = maintainer::TriageCapture { old_build: json_string(root, "old_build"), new_build: json_string(root, "new_build"), old_sha256: read_pin(root, "old_sha256"), new_sha256: read_pin(root, "new_sha256"), wiki_sha256: read_pin(root, "wiki_sha256"), evidence_sha256: read_pin(root, "evidence_sha256"), generation_sha256: read_pin(root, "generation_sha256", false) };
    var old = str(""); var now = str(""); var wiki = str(""); var evidence = str(""); var out = str("");
    read_bounded(args[1], maintainer::max_fact_bytes, old); read_bounded(args[2], maintainer::max_fact_bytes, now); read_bounded(args[3], maintainer::max_fact_bytes, wiki); read_bounded(args[4], maintainer::max_fact_bytes, evidence);
    if bound {
        with_variant_audit(args[7], args[8], args[9], args[10], args[11..], true) { audit =>
            if !maintainer::plan_triage(capture, old, now, wiki, evidence, limit, bytes, out, audit) { abort("Invalid or over-budget bound patch triage"); }
        };
    } else if !maintainer::plan_triage(capture, old, now, wiki, evidence, limit, bytes, out) { abort("Invalid or over-budget patch triage"); }
    write_stdout(out);
}
fn draft_capture(root: json::Node&) -> maintainer::DraftCapture {
    if !json_fields(root, ["topic", "build", "sha256", "records"], 4) { abort("Invalid draft capture metadata"); }
    return maintainer::DraftCapture { topic: json_string(root, "topic"), build: json_string(root, "build"), sha256: read_pin(root, "sha256"), records: json_int(root, "records") };
}
fn project_drafts(args: u8[:][:]) {
    var spec = str(""); var nodes: json::Node[>..] = []; var decoded = str("");
    let root .= parse_document(args[0], 64 * 1024, spec, nodes, decoded); let capture = draft_capture(root);
    var raw = str(""); var fields = str(""); var facts = profiling::Facts {}; read_bounded(args[1], MAX_TSV, raw);
    if !maintainer::project_drafts(raw, capture, facts, fields, source::sha256_hex) { abort("Invalid draft stream or capture pin"); }
    publish(args[2], [OutputPart { ".facts.tsv", facts.rows }, OutputPart { ".fields.tsv", fields }]);
}
fn read_variant(index: maintainer::VariantIndex&, capture_path: u8[:], draft_path: u8[:]) {
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let root .= parse_document(capture_path, 64 * 1024, spec, nodes, decoded); let cap = draft_capture(root);
    var raw = str(""); read_bounded(draft_path, MAX_TSV, raw);
    if !maintainer::variant_index(index, raw, cap, source::sha256_hex) { abort("Invalid pinned gem draft variant index"); }
}
fn with_variant_audit<F>(old_capture: u8[:], old_drafts: u8[:], new_capture: u8[:], new_drafts: u8[:], paths: u8[:][:], spec: bool = false) {
    var old = maintainer::VariantIndex {}; var now = maintainer::VariantIndex {};
    read_variant(old, old_capture, old_drafts); read_variant(now, new_capture, new_drafts);
    var audit = maintainer::VariantAudit { old: old, now: now };
    if old.build == now.build { abort("Variant binding needs distinct exact declared game builds"); }
    fn add(title: u8[:], ns: i64, id: i64, latest: i64, revision: i64, model: u8[:], content: u8[:]) {
        if !maintainer::variant_page(audit, title, ns, id, latest, revision, model, content) { abort(str("Invalid variant-binding source: ", title)); }
    }
    if spec || (paths.len == 2 && paths[0] == "--source-spec") {
        with_source_spec(paths[paths.len - 1]) { batches, inventory, namespaces =>
            var total = 0;
            for b in batches {
                var raw = str(""); read_batch(b, raw); total += raw.len; if total > 8 * 1024 * 1024 * 1024 { abort("Variant source exceeds 8 GiB"); }
                let valid = maintainer::corpus_pages(raw, b.kind) { title, ns, id, latest, revision, model, content, offset, length => add(title, ns, id, latest, revision, model, content); };
                if !valid { abort(str("Invalid variant source: ", b.path)); }
            }
        };
    } else {
        if paths.len < 1 || paths.len > 4096 { abort("Expected API snapshots or --source-spec SPEC_JSON"); }
        var total = 0;
        for path in paths {
            var raw = str(""); read_bounded(path, MAX_SNAPSHOT, raw); total += raw.len; if total > MAX_BATCH { abort("Variant source batch exceeds 512 MiB"); }
            let valid = profiling::wiki_snapshot_pages_ids(raw, true) { title, ns, id, latest, revision, model, content => add(title, ns, id, latest, revision, model, content); };
            if !valid { abort(str("Invalid variant source: ", path)); }
        }
    }
    F(audit);
}
fn bind_variants(args: u8[:][:]) {
    with_variant_audit(args[0], args[1], args[2], args[3], args[5..]) { audit =>
        var rows = str(""); var facts = profiling::Facts {};
        if !maintainer::variant_report(audit, rows, facts) { abort("Cannot report variant-binding candidates"); }
        publish(args[4], [OutputPart { ".bindings.tsv", rows }, OutputPart { ".candidate.facts.tsv", facts.rows }]);
    };
}
fn query_cited(args: u8[:][:]) {
    let limit = bounded_number(args[3], 1, 1000); var game = str(""); var evidence = str(""); var out = str("");
    read_bounded(args[0], maintainer::max_fact_bytes, game); read_bounded(args[1], maintainer::max_fact_bytes, evidence);
    if !maintainer::retrieve_cited(game, evidence, args[2], limit, out) { abort("Invalid cited-only retrieval inputs"); }
    write_stdout(out);
}
fn field_lineage(args: u8[:][:]) {
    let rows = bounded_number(args[3], 1, 10000); let budget = bounded_number(args[4], 512, 16 * 1024 * 1024);
    var cap_raw = str(""); var cap_decoded = str(""); var cap_nodes: json::Node[>..] = [];
    let cap .= parse_document(args[0], 64 * 1024, cap_raw, cap_nodes, cap_decoded); let c = draft_capture(cap);
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = [];
    let root .= parse_document(args[2], 1024 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["language", "sources"], 2) { abort("Invalid field-lineage source specification"); }
    let files = json::member(root, "sources"); guard files else { abort("Expected field-lineage sources"); }
    if !profiling::snapshot_array(files) { abort("Expected field-lineage sources"); }
    var bytes = str(""); var sources: maintainer::LineageArtifact[>..] = [];
    json::each(files) { row =>
        if sources.len >= 10 || !json_fields(row, ["table", "logical_path", "path", "sha256"], 4) { abort("Invalid lineage artifact"); }
        let at = bytes.len; read_bounded(json_string(row, "path"), min(MAX_SNAPSHOT, 640 * 1024 * 1024 - at), bytes);
        sources.push(maintainer::LineageArtifact { json_string(row, "table"), json_string(row, "logical_path"), read_pin(row, "sha256"), bytes[at..] });
    };
    var drafts = str(""); var out = str(""); read_bounded(args[1], MAX_TSV, drafts);
    if !maintainer::field_lineage(c, drafts, json_string(root, "language"), sources, rows, budget, out) { abort("Invalid or unsupported field lineage inputs"); }
    write_stdout(out);
}
fn quest_authored(index: maintainer::QuestReviewIndex&, paths: u8[:][:], out: u8[>..]&) {
    var titles = dictionary<const u8[:], bool> {}; var ids = dictionary<i64, bool> {}; var revisions = dictionary<i64, bool> {}; var names = str(""); var total = 0;
    fn add(b: SourceBatch) {
        var raw = str(""); read_batch(b, raw); total += raw.len; if total > 8 * 1024 * 1024 * 1024 { abort("Authored quest input exceeds 8 GiB"); }
        let ok = maintainer::corpus_pages(raw, b.kind) { title, ns, id, latest, revision, model, content, offset, length =>
            if titles.count >= maintainer::corpus_max_pages || titles.contains(title) || !ids.insert(id, true) || !revisions.insert(revision, true) { abort(str("Repeated authored quest source: ", title)); }
            let at = names.len; names.append(title); titles.insert(names[at..], true);
            if !maintainer::quest_authored_page(index, title, ns, id, latest, revision, model, content, out) { abort(str("Invalid authored quest source: ", title)); }
        };
        if !ok { abort(str("Invalid authored quest source: ", b.path)); }
    }
    if paths.len == 2 && paths[0] == "--source-spec" {
        with_source_spec(paths[1]) { batches, inventory, namespaces => for b in batches { add(b); } };
    } else { for path in paths { add(SourceBatch { path, maintainer::CorpusFormat.Api }); } }
}
fn parse_task_requirements(root: json::Node?, steps: maintainer::TaskStep[>..]&, requests: maintainer::TaskRequirement[>..]&) {
    if !profiling::snapshot_array(root) { abort("Expected an array of typed relation requirements"); }
    guard root else { abort("Missing relation requirements"); }
    json::each(root) { r =>
        if requests.len >= maintainer::task_max_requirements || !json_fields(r, ["name", "anchor", "steps", "limit"], 4) { abort("Invalid task relation requirement"); }
        let path = json::member(r, "steps"); guard path else { abort("Missing task path steps"); }
        if !profiling::snapshot_array(path) { abort("Expected task path steps array"); }
        let at = steps.len;
        json::each(path) { step =>
            if steps.len - at >= 6 || !json_fields(step, ["relation", "direction", "target", "origin", "verified_direct"], 1) { abort("Invalid task path step"); }
            let direction = if json::member(step, "direction") { json_string(step, "direction") } else { "out" };
            let origin = if json::member(step, "origin") { json_string(step, "origin") } else { "any" };
            let dir = if direction == "out" { maintainer::TaskDirection.Out } else if direction == "in" { maintainer::TaskDirection.In } else if direction == "either" { maintainer::TaskDirection.Either } else { abort("Expected out/in/either direction"); };
            let kind = if origin == "any" { maintainer::TaskOrigin.Any } else if origin == "game" { maintainer::TaskOrigin.Game } else if origin == "wiki" { maintainer::TaskOrigin.Wiki } else { abort("Expected any/game/wiki origin"); };
            let flag = json::member(step, "verified_direct"); let direct, ok = json::as_bool(flag); if flag && !ok { abort("Expected boolean verified_direct"); }
            steps.push(maintainer::TaskStep { relation: json_string(step, "relation"), direction: dir, target: if json::member(step, "target") { json_string(step, "target") } else { "" }, origin: kind, verified_direct: if flag { direct } else { false } });
        };
        requests.push(maintainer::TaskRequirement { json_string(r, "name"), json_string(r, "anchor"), steps[at..], json_int(r, "limit") });
    };
}
fn task_retrieve_cli(args: u8[:][:]) {
    let rows = bounded_number(args[4], 1, 1000); let bytes = bounded_number(args[5], 1024, 16 * 1024 * 1024);
    var game = str(""); var wiki = str(""); var evidence = str(""); read_retrieval_inputs(args[..3], game, wiki, evidence);
    var raw = str(""); var decoded = str(""); var nodes: json::Node[>..] = []; let root .= parse_document(args[3], 256 * 1024, raw, nodes, decoded);
    var steps: maintainer::TaskStep[>..] = []; var requests: maintainer::TaskRequirement[>..] = []; parse_task_requirements(root, steps, requests);
    var out = str("");
    if args.len > 6 {
        with_snapshots(args[6..]) { snapshots => if !maintainer::task_retrieve(game, wiki, evidence, snapshots, requests, rows, bytes, out) { abort("Invalid or over-budget task retrieval"); } };
    } else {
        let empty: const u8[:][0] = []; if !maintainer::task_retrieve(game, wiki, evidence, empty[..], requests, rows, bytes, out) { abort("Invalid or over-budget task retrieval"); }
    }
    write_stdout(out);
}
fn with_captured_cargo<F>(capture_path: u8[:], request_path: u8[:], response_path: u8[:]) {
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = []; let root .= parse_document(capture_path, 64 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["site", "captured_at", "request_sha256", "response_sha256"], 4) { abort("Invalid Cargo capture metadata"); }
    let c = maintainer::CargoCapture { json_string(root, "site"), json_string(root, "captured_at"), read_pin(root, "request_sha256"), read_pin(root, "response_sha256") };
    var request = str(""); var response = str(""); read_bounded(request_path, 64 * 1024, request); read_bounded(response_path, 16 * 1024 * 1024, response);
    if !maintainer::cargo_capture_valid(c, request, response) { abort("Cargo capture pin mismatch"); }
    F(c, request[..], response[..]);
}
fn with_official_capture<F>(capture_path: u8[:], data_path: u8[:]) {
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = []; let root .= parse_document(capture_path, 64 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["revision", "sha256"], 2) { abort("Invalid official capture metadata"); }
    let c = maintainer::OfficialTreeCapture { json_string(root, "revision"), read_pin(root, "sha256") }; var raw = str(""); read_bounded(data_path, maintainer::official_tree_max, raw); F(c, raw[..]);
}
fn optional_string(row: json::Node&, key: u8[:]) -> const u8[:] { return if json::member(row, key) { json_string(row, key) } else { "" }; }
fn cargo_plan_cli(args: u8[:][:]) {
    var c = maintainer::Corpus {}; load_corpus(c, args[0]); var wiki = str(""); var evidence = str(""); var intent = str(""); var out = str("");
    read_bounded(args[1], MAX_TSV, wiki); read_bounded(args[2], MAX_TSV, evidence); read_bounded(args[3], 256 * 1024, intent);
    if args.len == 7 { with_captured_cargo(args[4], args[5], args[6]) { cap, request, response => if !maintainer::plan_cargo_query(c, intent, wiki, evidence, out, cap, request, response) { abort("Invalid Cargo plan/capture"); } }; }
    else if !maintainer::plan_cargo_query(c, intent, wiki, evidence, out) { abort("Invalid Cargo plan"); }
    write_stdout(out);
}
fn dependency_task(spec: u8[:], request_path: u8[:], depth: i64, limit: i64, bytes: i64, out: u8[>..]&) {
    var index = maintainer::DependencyIndex {};
    if spec != "-" {
        with_source_spec(spec) { batches, inventory, namespaces =>
            if inventory.len > 0 { abort("Dependency planning requires exact captured source batches, not inventory"); }
            var total = 0;
            for b in batches {
                if b.digest.len == 0 { abort("Dependency planning requires explicit source SHA256 pins"); }
                var raw = str(""); read_batch(b, raw); total += raw.len; if total > 8 * 1024 * 1024 * 1024 { abort("Dependency source budget exceeded"); }
                var valid = true; let parsed = maintainer::corpus_pages(raw, b.kind) { title, ns, id, latest, revision, model, content, offset, length =>
                    if valid && !maintainer::dependency_page(index, title, ns, id, latest, revision, model, content, b.digest) { valid = false; }
                };
                if !parsed || !valid { abort(str("Invalid dependency source: ", b.path)); }
            }
        };
    }
    var raw = str(""); var decoded = str(""); var nodes: json::Node[>..] = []; let root .= parse_document(request_path, 256 * 1024, raw, nodes, decoded);
    let rows: json::Node? = if profiling::snapshot_array(root) { root } else { json::member(root, "requests") };
    if !profiling::snapshot_array(rows) || (!profiling::snapshot_array(root) && !json_fields(root, ["requests", "excluded"], 1)) { abort("Invalid dependency request list"); }
    guard rows else { abort("Missing dependency requests"); }
    var requests: maintainer::DependencyQuery[>..] = []; var excluded: const u8[:][>..] = [];
    json::each(rows) { row =>
        if requests.len >= 32 || !json_fields(row, ["entity", "intent", "first_line", "last_line", "revision", "content_sha256"], 2) { abort("Invalid dependency query"); }
        let ranged = json::member(row, "first_line"); let last = json::member(row, "last_line"); let rev = json::member(row, "revision"); let pin = json::member(row, "content_sha256");
        if (ranged && (!last || !rev || !pin)) || (!ranged && (last || rev || pin)) { abort("Dependency source scope requires paired exact range, revision and content digest"); }
        requests.push(maintainer::DependencyQuery { entity: json_string(row, "entity"), intent: json_string(row, "intent"), first_line: if ranged { json_int(row, "first_line") } else { 0 }, last_line: if last { json_int(row, "last_line") } else { 0 }, revision: if rev { json_int(row, "revision") } else { 0 }, content_sha256: if pin { read_pin(row, "content_sha256") } else { "" } });
    };
    let omit = json::member(root, "excluded"); if omit { if !profiling::snapshot_array(omit) { abort("Invalid dependency exclusions"); } json::each(omit) { v => let x, ok = json::as_string(v); if !ok || excluded.len >= 10000 { abort("Invalid excluded target"); } excluded.push(x); }; }
    if !maintainer::plan_dependencies(index, requests, depth, limit, bytes, out, excluded) { abort("Invalid dependency plan or exceeded budget"); }
}
fn dependency_plan_cli(args: u8[:][:]) {
    var out = str(""); dependency_task(args[0], args[1], bounded_number(args[2], 0, 6), bounded_number(args[3], 1, 100), bounded_number(args[4], 1024, 16 * 1024 * 1024), out); write_stdout(out);
}
struct TaskCaptureWitness { revision: i64, title: const u8[:], digest: u8[32], pageid: i64, ns: i64, model: const u8[:] }
fn add_wiki_identity(ix: maintainer::IdentityIndex&, scope: u8[:], spec: u8[:], table_snapshot: u8[:] = "") {
    var pinned = dictionary<i64, TaskCaptureWitness> {}; var names = str("");
    if table_snapshot.len > 0 {
        var entries: TaskCaptureWitness[>..] = [];
        let parsed = profiling::wiki_snapshot_pages_ids(table_snapshot, true) { title, ns, id, latest, revision, model, content =>
            if entries.len >= 10000 { abort("Too many table-snapshot pages"); } let digest = source::sha256_bytes(content); let at = names.len; names.append(title); let mt = names.len; names.append(model); entries.push(TaskCaptureWitness { revision, names[at..mt], digest, id, ns, names[mt..] });
        };
        if !parsed { abort("Invalid pinned table snapshot"); }
        for entry in entries { if !pinned.insert(entry.revision, entry) { abort("Repeated revision in table snapshot"); } }
    }
    with_source_spec(spec) { batches, inventory, namespaces =>
        var total = 0; for b in batches {
            if b.digest.len == 0 { abort("Identity join requires explicit source pins"); } var raw = str(""); read_batch(b, raw); total += raw.len;
            if total > 8 * 1024 * 1024 * 1024 { abort("Wiki identity source budget exceeded"); }
            if table_snapshot.len > 0 {
                let valid = maintainer::corpus_pages(raw, b.kind) { title, ns, id, latest, revision, model, content, offset, length =>
                    let same = pinned.get(revision); if same && (same.title != title || same.ns != ns || same.model != model || (same.pageid > 0 && id > 0 && same.pageid != id) || same.digest != source::sha256_bytes(content)) { abort("Contradictory source metadata or bytes at a shared captured wiki revision"); }
                }; if !valid { abort(str("Invalid wiki source: ", b.path)); }
            }
            if !maintainer::identity_wiki(ix, scope, b.path, b.digest, raw, b.kind) { abort(str("Invalid wiki identity source: ", b.path)); }
        }
    };
}

fn identity_status(s: maintainer::IdentityStatus) -> const u8[:] { return match s { Unique => "unique", Missing => "missing_in_supplied_scope", Ambiguous => "ambiguous", Held => "held", Invalid => "invalid_scope_or_key" }; }
fn identity_owner_status(s: maintainer::IdentityOwnerStatus) -> const u8[:] { return match s { Agreement => "agreement", Conflict => "conflict", DistinctNamespaces => "distinct_namespaces", Unavailable => "unavailable", Invalid => "invalid" }; }
fn identity_result(out: u8[>..]&, ix: maintainer::IdentityIndex&, key: u8[:], scopes: const u8[:][:], record_limit: i64 = 32) {
    out.append("{\"key\":"); json::format_string(out, key); out.append(",\"scopes\":["); var unique: i32[..32] = [];
    for scope, i in scopes {
        if i > 0 { out.push(','); } let m = maintainer::identity_lookup(ix, scope, key); out.append("{\"scope\":"); json::format_string(out, scope);
        maintainer::context_field(out, "status", identity_status(m.status)); format(out, ",\"count\":", m.count, ",\"records\":["); var emitted = 0;
        let ok = maintainer::identity_records(ix, scope, key) { at =>
            if emitted < record_limit {
                if emitted > 0 { out.push(','); } emitted++; let r = ix.records[at]; let src = ix.sources[r.source]; out.append("{\"record\":"); json::format_string(out, r.record);
                maintainer::context_field(out, "owner", r.owner); maintainer::context_field(out, "artifact", src.artifact); maintainer::context_field(out, "sha256", src.sha256); format(out, ",\"ordinal\":", r.ordinal, ",\"held\":", if r.held { "true" } else { "false" }, ",\"locators\":["); var n = 0;
                let found = maintainer::identity_evidence(ix, at) { w => if n < 32 { if n > 0 { out.push(','); } json::format_string(out, w.locator); n++; } };
                if !found { abort("Invalid identity evidence chain"); } out.append("]}");
            }
        };
        if !ok && m.status != maintainer::IdentityStatus.Missing && m.status != maintainer::IdentityStatus.Invalid { abort("Invalid identity match chain"); }
        format(out, "],\"omitted_records\":", m.count - emitted, "}"); unique.push(if m.status == maintainer::IdentityStatus.Unique { m.record } else { -1 });
    }
    out.append("],\"owner_comparisons\":["); var n = 0; for a, i in unique { for j in i + 1..unique.len { if a >= 0 && unique[j] >= 0 { if n > 0 { out.push(','); } n++; out.append("{\"left\":"); json::format_string(out, scopes[i]); maintainer::context_field(out, "right", scopes[j]); maintainer::context_field(out, "status", identity_owner_status(maintainer::identity_compare(ix, a, unique[j]))); out.push('}'); } } } out.append("]}");
}
fn identity_join_cli(args: u8[:][:]) {
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = []; let root .= parse_document(args[0], 4 * 1024 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["sources", "keys", "scopes", "limit", "byte_limit"], 5) { abort("Invalid identity join specification"); }
    let limit = json_int(root, "limit"); let budget = json_int(root, "byte_limit"); if limit < 1 || limit > 1000 || budget < 1024 || budget > 16 * 1024 * 1024 { abort("Invalid identity output budget"); }
    var ix = maintainer::IdentityIndex {}; let sources = json::member(root, "sources"); guard sources else { abort("Missing identity sources"); } if !profiling::snapshot_array(sources) { abort("Invalid identity sources"); }
    var count = 0;
    json::each(sources) { row =>
        count++; if count > 128 || !json_fields(row, ["kind", "scope", "artifact", "source_spec", "capture", "data", "request", "response", "key_kind", "key_field", "map"], 2) { abort("Invalid identity source"); }
        let kind = json_string(row, "kind"); let scope = json_string(row, "scope");
        if kind == "wiki" { add_wiki_identity(ix, scope, json_string(row, "source_spec")); }
        else if kind == "official_tree" { with_official_capture(json_string(row, "capture"), json_string(row, "data")) { cap, raw => if !maintainer::identity_official(ix, scope, json_string(row, "artifact"), cap, raw, json_string(row, "key_kind"), if json::member(row, "map") { json_string(row, "map") } else { "nodes" }) { abort("Invalid official identity source"); } }; }
        else if kind == "cargo" { with_captured_cargo(json_string(row, "capture"), json_string(row, "request"), json_string(row, "response")) { cap, request, response => if !maintainer::identity_cargo(ix, scope, json_string(row, "artifact"), request, response, cap, json_string(row, "key_field"), json_string(row, "key_kind")) { abort("Invalid Cargo identity source"); } }; }
        else { abort("Unsupported identity source kind"); }
    };
    let keys = json::member(root, "keys"); let scope_list = json::member(root, "scopes"); guard keys && scope_list else { abort("Missing identity keys/scopes"); }
    if !profiling::snapshot_array(keys) || !profiling::snapshot_array(scope_list) { abort("Invalid identity keys/scopes"); }
    var scopes: const u8[:][>..] = []; json::each(scope_list) { n => let v, ok = json::as_string(n); if !ok || scopes.len >= 32 || !ix.scopes.contains(v) || contains(scopes, v) { abort("Unknown or repeated identity scope"); } scopes.push(v); };
    if scopes.len == 0 { abort("Expected at least one identity scope"); }
    var out = str("{\"format\":\"maintainer.identity_join.v1\",\"policy\":\"review_only\",\"keys\":["); var total = 0; var included = 0;
    json::each(keys) { n => let key, ok = json::as_string(n); if !ok || !maintainer::identity_key_valid(key) || total >= 10000 { abort("Invalid identity key"); } total++;
        if included < limit { var row = str(""); identity_result(row, ix, key, scopes); if out.len + row.len + 128 < budget { if included > 0 { out.push(','); } out.append(row); included++; } }
    };
    format(out, "],\"keys_seen\":", total, ",\"included\":", included, ",\"omitted\":", total - included, "}\n"); if out.len > budget { abort("Identity output budget exceeded"); } write_stdout(out);
}
fn lineage_predicate(node: json::Node?) -> maintainer::LineagePredicate {
    if !node { return maintainer::LineagePredicate { "", "" }; }
    if !json_fields(node, ["relation", "value"], 2) { abort("Invalid lineage predicate"); }
    return maintainer::LineagePredicate { json_string(node, "relation"), json_string(node, "value") };
}
fn task_cargo_binding(row: json::Node&, binding: maintainer::TaskBindings&, ix: maintainer::IdentityIndex&) {
    if !json_fields(row, ["scope", "artifact", "capture", "request", "response", "key_kind", "key_field", "columns", "edge_field", "root_field", "root_true", "root_false"], 8) { abort("Invalid task Cargo binding"); }
    let cols = json::member(row, "columns"); guard cols else { abort("Missing Cargo columns"); } if !profiling::snapshot_array(cols) { abort("Invalid Cargo columns"); }
    var mappings: maintainer::TaskCargoColumn[>..] = []; json::each(cols) { col => if mappings.len >= 128 || !json_fields(col, ["column", "field"], 2) { abort("Invalid Cargo column mapping"); } mappings.push(maintainer::TaskCargoColumn { json_string(col, "column"), json_string(col, "field") }); };
    with_captured_cargo(json_string(row, "capture"), json_string(row, "request"), json_string(row, "response")) { cap, request, response =>
        if !maintainer::task_bind_cargo(binding, ix, json_string(row, "scope"), json_string(row, "artifact"), cap, request, response, json_string(row, "key_kind"), json_string(row, "key_field"), mappings, optional_string(row, "edge_field"), optional_string(row, "root_field"), optional_string(row, "root_true"), optional_string(row, "root_false")) { abort("Invalid Cargo binding source or requested fields"); }
    };
}
fn task_official_binding(row: json::Node&, binding: maintainer::TaskBindings&, ix: maintainer::IdentityIndex&) {
    if !json_fields(row, ["scope", "artifact", "capture", "data", "key_kind", "selector", "label_relation", "columns"], 8) { abort("Invalid official graph binding"); }
    let select = json::member(row, "selector"); guard select else { abort("Missing graph selector"); }
    if !json_fields(select, ["source", "kind", "membership", "root", "mark", "edge", "mode", "reverse"], 6) { abort("Invalid graph selector"); }
    let mode = json_string(select, "mode"); let reverse = json::member(select, "reverse"); let rev, ok = json::as_bool(reverse); if reverse && !ok { abort("Invalid reverse graph selector"); }
    let selector = maintainer::DeriveLineageSelector { source: json_int(select, "source"), kind: json_string(select, "kind"), membership: lineage_predicate(json::member(select, "membership")), root: lineage_predicate(json::member(select, "root")), mark: lineage_predicate(json::member(select, "mark")), edge: json_string(select, "edge"), mode: if mode == "directed" { maintainer::DeriveMode.Directed } else if mode == "undirected" { maintainer::DeriveMode.Undirected } else { abort("Expected directed/undirected graph mode"); }, reverse: if reverse { rev } else { false } };
    let cols = json::member(row, "columns"); guard cols else { abort("Missing graph columns"); } if !profiling::snapshot_array(cols) { abort("Invalid graph columns"); }
    var mappings: maintainer::TaskGraphColumn[>..] = []; json::each(cols) { col => if mappings.len >= 32 || !json_fields(col, ["column", "mode", "render", "empty"], 3) { abort("Invalid graph column mapping"); } mappings.push(maintainer::TaskGraphColumn { json_string(col, "column"), json_string(col, "mode"), json_string(col, "render"), optional_string(col, "empty") }); };
    with_official_capture(json_string(row, "capture"), json_string(row, "data")) { cap, raw =>
        if !maintainer::task_bind_official(binding, ix, json_string(row, "scope"), json_string(row, "artifact"), cap, raw, json_string(row, "key_kind"), selector, json_string(row, "label_relation"), mappings) { abort("Invalid official graph source or declared derivation"); }
    };
}
fn table_review_cli(args: u8[:][:]) {
    let limit = bounded_number(args[2], 1, 1000); let bytes = bounded_number(args[3], 256, 16 * 1024 * 1024);
    var source_bytes = str(""); var request = str(""); var out = str(""); read_bounded(args[0], MAX_SNAPSHOT, source_bytes); read_bounded(args[1], 4 * 1024 * 1024, request);
    if !maintainer::review_tables(source_bytes, request, limit, bytes, out) { abort("Invalid table review source or request"); } write_stdout(out);
}
fn maintenance_task(args: u8[:][:]) {
    var spec = str(""); var decoded = str(""); var nodes: json::Node[>..] = []; let root .= parse_document(args[0], 4 * 1024 * 1024, spec, nodes, decoded);
    if !json_fields(root, ["table", "source_spec", "wiki_scope", "cargo", "official", "retrieval", "dependencies", "cargo_plan", "byte_limit", "identity_limit"], 2) { abort("Invalid maintenance task specification"); }
    let budget = json_int(root, "byte_limit"); if budget < 4096 || budget > 16 * 1024 * 1024 { abort("Invalid task byte budget"); }
    let table = json::member(root, "table"); guard table else { abort("Expected a table review task"); }
    if !json_fields(table, ["snapshot", "request", "limit", "byte_limit"], 4) { abort("Invalid table review task"); }
    let spec_path = optional_string(root, "source_spec"); let wiki_scope = optional_string(root, "wiki_scope");
    if (spec_path.len > 0) != (wiki_scope.len > 0) { abort("Pair source_spec with its declared wiki_scope"); }
    var ix = maintainer::IdentityIndex {}; var bindings = maintainer::TaskBindings {};
    var snapshot = str(""); var request = str(""); var report = str(""); read_bounded(json_string(table, "snapshot"), MAX_SNAPSHOT, snapshot); read_bounded(json_string(table, "request"), 4 * 1024 * 1024, request);
    let cargo = json::member(root, "cargo"); let official = json::member(root, "official");
    let cargo_scope = if cargo { json_string(cargo, "scope") } else { "" }; let official_scope = if official { json_string(official, "scope") } else { "" };
    if (cargo_scope.len > 0 && cargo_scope == wiki_scope) || (official_scope.len > 0 && (official_scope == wiki_scope || official_scope == cargo_scope)) { abort("Task roles require distinct identity scopes"); }
    if spec_path.len > 0 { add_wiki_identity(ix, wiki_scope, spec_path, snapshot); }
    if cargo { task_cargo_binding(cargo, bindings, ix); }
    if official { task_official_binding(official, bindings, ix); }
    var owner_conflicts = 0;
    if wiki_scope.len > 0 && cargo_scope.len > 0 {
        for &cell in bindings.cells {
            if !cell.observed { continue; }
            let a = maintainer::identity_lookup(ix, wiki_scope, cell.key); let b = maintainer::identity_lookup(ix, cargo_scope, cell.key);
            if a.status == maintainer::IdentityStatus.Unique && b.status == maintainer::IdentityStatus.Unique && maintainer::identity_compare(ix, a.record, b.record) == maintainer::IdentityOwnerStatus.Conflict { cell.held = true; cell.hold_reason = "conflicting_exact_wiki_cargo_page_owner"; owner_conflicts++; }
        }
    }
    if !maintainer::review_tables(snapshot, request, json_int(table, "limit"), json_int(table, "byte_limit"), report, bindings.cells) { abort("Invalid table source, contract, candidate or binding"); }
    var out = str("{\"format\":\"maintainer.maintenance_task.v1\",\"policy\":\"review_only\",\"publish_authorized\":false,\"untrusted_data\":true,\"table\":", trim(report));
    format(out, ",\"cargo_owner_conflict_cells_held\":", owner_conflicts);
    out.append(",\"graph\":"); out.append(if bindings.graph_report.len > 0 { bindings.graph_report[..] } else { "null" });
    out.append(",\"identities\":["); var identity_keys = dictionary<const u8[:], bool> {}; var scopes: const u8[:][>..] = [];
    if wiki_scope.len > 0 { scopes.push(wiki_scope); } if cargo { scopes.push(json_string(cargo, "scope")); } if official { scopes.push(json_string(official, "scope")); }
    let identity_limit = if json::member(root, "identity_limit") { json_int(root, "identity_limit") } else { 100 }; if identity_limit < 0 || identity_limit > 1000 { abort("Invalid identity review limit"); }
    var identity_count = 0; var identity_seen = 0;
    for cell in bindings.cells {
        if identity_keys.insert(cell.key, true) { identity_seen++; if identity_count < identity_limit { if identity_count > 0 { out.push(','); } identity_result(out, ix, cell.key, scopes); identity_count++; } }
        if out.len > budget { abort("Task identity report exceeds byte budget"); }
    }
    format(out, "],\"identity_keys_seen\":", identity_seen, ",\"identity_keys_omitted\":", identity_seen - identity_count);
    let deps = json::member(root, "dependencies"); if deps {
        if spec_path.len == 0 || !json_fields(deps, ["requests", "depth", "page_limit", "byte_limit"], 4) { abort("Invalid task dependency configuration"); }
        var plan = str(""); dependency_task(spec_path, json_string(deps, "requests"), json_int(deps, "depth"), json_int(deps, "page_limit"), json_int(deps, "byte_limit"), plan); out.append(",\"dependencies\":"); out.append(trim(plan));
    }
    let retrieval = json::member(root, "retrieval"); if retrieval {
        if spec_path.len == 0 || !json_fields(retrieval, ["game_facts", "wiki_facts", "evidence", "requests", "rows", "byte_limit"], 6) { abort("Invalid task retrieval configuration"); }
        var game = str(""); var wiki = str(""); var evidence = str(""); read_bounded(json_string(retrieval, "game_facts"), maintainer::max_fact_bytes, game); read_bounded(json_string(retrieval, "wiki_facts"), maintainer::max_fact_bytes - game.len, wiki); read_bounded(json_string(retrieval, "evidence"), maintainer::max_fact_bytes, evidence);
        var q = str(""); var qdecoded = str(""); var qnodes: json::Node[>..] = []; let qr .= parse_document(json_string(retrieval, "requests"), 256 * 1024, q, qnodes, qdecoded);
        var steps: maintainer::TaskStep[>..] = []; var requests: maintainer::TaskRequirement[>..] = []; parse_task_requirements(qr, steps, requests);
        var plan = str(""); with_source_spec(spec_path) { batches, inventory, namespaces =>
            var raw = str(""); var snapshots: const u8[:][>..] = [];
            for b in batches { if b.kind != maintainer::CorpusFormat.Api || b.digest.len == 0 { abort("Task retrieval source replay requires pinned API snapshots"); } let at = raw.len; read_batch(b, raw); if raw.len > MAX_BATCH { abort("Task retrieval source budget exceeded"); } snapshots.push(raw[at..]); }
            if !maintainer::task_retrieve(game, wiki, evidence, snapshots, requests, json_int(retrieval, "rows"), json_int(retrieval, "byte_limit"), plan) { abort("Invalid task retrieval"); }
        }; out.append(",\"retrieval\":"); out.append(trim(plan));
    }
    let planned = json::member(root, "cargo_plan"); if planned {
        if spec_path.len == 0 || !json_fields(planned, ["intent", "wiki_facts", "evidence"], 3) { abort("Invalid task Cargo plan configuration"); }
        var c = maintainer::Corpus {}; load_corpus(c, spec_path); var intent = str(""); var wiki = str(""); var evidence = str(""); var plan = str(""); read_bounded(json_string(planned, "intent"), 256 * 1024, intent); read_bounded(json_string(planned, "wiki_facts"), MAX_TSV, wiki); read_bounded(json_string(planned, "evidence"), MAX_TSV, evidence);
        if cargo { with_captured_cargo(json_string(cargo, "capture"), json_string(cargo, "request"), json_string(cargo, "response")) { cap, raw, response => if !maintainer::plan_cargo_query(c, intent, wiki, evidence, plan, cap, raw, response) { abort("Invalid task Cargo plan"); } }; }
        else if !maintainer::plan_cargo_query(c, intent, wiki, evidence, plan) { abort("Invalid task Cargo plan"); }
        out.append(",\"cargo_plan\":"); out.append(trim(plan));
    }
    out.append("}\n"); if out.len > budget { abort("Task packet exceeds byte budget"); } write_stdout(out);
}
fn main() {
    let a = args();
    if a.len == 3 && a[1] == "maintenance-task" { maintenance_task(a[2..]); return; }
    if a.len == 3 && a[1] == "identity-join" { identity_join_cli(a[2..]); return; }
    if a.len == 6 && a[1] == "table-review" { table_review_cli(a[2..]); return; }
    if (a.len == 6 || a.len == 9) && a[1] == "cargo-plan" { cargo_plan_cli(a[2..]); return; }
    if a.len == 7 && a[1] == "dependency-plan" { dependency_plan_cli(a[2..]); return; }
    if a.len >= 8 && a[1] == "task-retrieve" { task_retrieve_cli(a[2..]); return; }
    if a.len >= 4 && a[1] == "index" { index(a[2..]); return; }
    if a.len == 4 && (a[1] == "index-source" || a[1] == "index-spec") { source_index(a[2], "uncached", "-", a[3..], false, true); return; }
    if a.len >= 6 && a[1] == "index-incremental" { source_index(a[2], a[3], a[4], a[5..], true); return; }
    if a.len == 7 && a[1] == "index-generation" { index_generation(a[2..]); return; }
    if (a.len == 4 && contains(["world-lineage", "crafting-lineage"], a[1])) || (a.len >= 4 && a[1] == "quest-lineage") { raw_lineage(a[2..], a[1]); return; }
    if a.len == 10 && a[1] == "invalidate" { invalidation(a[2..]); return; }
    if a.len == 4 && a[1] == "passive-topology" { passive_topology(a[2..]); return; }
    if a.len == 9 && a[1] == "cargo-observed" { cargo_observed(a[2..]); return; }
    if a.len == 9 && a[1] == "patch-triage" { patch_triage(a[2..]); return; }
    if a.len == 14 && a[1] == "patch-triage-bound" { patch_triage(a[2..], true); return; }
    if a.len == 5 && a[1] == "project-drafts" { project_drafts(a[2..]); return; }
    if a.len >= 8 && a[1] == "bind-variants" { bind_variants(a[2..]); return; }
    if a.len == 7 && a[1] == "field-lineage" { field_lineage(a[2..]); return; }
    if a.len == 6 && a[1] == "query-cited" { query_cited(a[2..]); return; }
    if a.len == 5 && a[1] == "query-batch-cited" { query_batch(a[2..], true); return; }
    if a.len == 7 && a[1] == "context" && a[4] == "--generation" { active_context(a[2..]); return; }
    if a.len >= 5 && a[1] == "context" { context(a[2..]); return; }
    if a.len == 6 && a[1] == "context-located" { located_context(a[2..]); return; }
    if a.len == 4 && a[1] == "source-locator" { source_locator(a[2..]); return; }
    if a.len >= 9 && (a[1] == "investigate" || a[1] == "investigate-located") { investigate(a[2..], a[1] == "investigate-located"); return; }
    if a.len >= 8 && a[1] == "field-edits" { field_edits(a[2..]); return; }
    if a.len >= 7 && (a[1] == "coverage" || a[1] == "coverage-verified") { coverage(a[2..], a[1] == "coverage-verified"); return; }
    if a.len == 6 && a[1] == "recent-changes" { recent_changes(a[2..]); return; }
    if a.len == 7 && a[1] == "recent-changes-generation" { recent_changes(a[2..], true); return; }
    if a.len == 4 && a[1] == "generation-base" { generation_base(a[2..]); return; }
    if a.len == 8 && a[1] == "generation-apply" { generation_apply(a[2..]); return; }
    if a.len == 5 && a[1] == "official-tree" { official_tree(a[2..]); return; }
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
    abort("Invalid command or arguments. See docs/guides/maintainer.md for offline maintainer commands and source specifications.");
}
