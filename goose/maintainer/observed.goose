namespace maintainer;
import .api_title;
import std;
import json;
import dictionary;
import profiling;
import source from "../source";

// The caller declares site, capture time and expected revision. A SHA-256
// match authenticates the supplied bytes against the supplied digest, not
// their server origin. Parsing oldid does NOT pin transcluded revisions.
struct ParseCapture {
    title:       const u8[:], ns: i64, pageid: i64, revid: i64,
    captured_at: const u8[:], sha256: const u8[:], site: const u8[:],
}
let observed_header = "site\tpage\tnamespace\tpageid\tpage_revision\tcaptured_at\tresponse_sha256\tproperty\ttarget\texistence\toccurrences\n";
let observed_coverage_header = "site\tpage\tnamespace\tpageid\tpage_revision\tcaptured_at\tresponse_sha256\tproperty\tcoverage\tlisted\tunique\tresponse_status\tscope\n";
let observed_comparison_header = "site\tpage\tnamespace\tpageid\tpage_revision\tcaptured_at\tresponse_sha256\tgroup\ttarget\tstatus\tstatic_direct\tstatic_candidate\tobserved_occurrences\tobserved_properties\tobserved_coverage\tstatic_scope\tscope\n";
let observation_properties: const u8[:][6] = ["templates", "links", "categories", "modules", "modulescripts", "modulestyles"];
let observation_scope = "captured_parse_page_revision_only_transcluded_versions_unknown";
let observation_max = 64 * 1024 * 1024;
let observation_tsv_max = 256 * 1024 * 1024;

fn observed_decimal(raw: u8[:]) -> i64 {
    if raw.len == 0 { return -1; }
    for c in raw { if c < '0' || c > '9' { return -1; } }
    let n, ok = parse_int(raw);
    return if ok && n >= 0 { n } else { -1 };
}
fn observed_timestamp(raw: u8[:]) -> bool {
    if raw.len != 20 || raw[4] != '-' || raw[7] != '-' || raw[10] != 'T' || raw[13] != ':' || raw[16] != ':' || raw[19] != 'Z' { return false; }
    let year = observed_decimal(raw[..4]); let month = observed_decimal(raw[5..7]); let day = observed_decimal(raw[8..10]);
    let hour = observed_decimal(raw[11..13]); let minute = observed_decimal(raw[14..16]); let second = observed_decimal(raw[17..19]);
    if year < 1 || month < 1 || month > 12 || day < 1 || hour < 0 || hour > 23 || minute < 0 || minute > 59 || second < 0 || second > 59 { return false; }
    let days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    return day <= days[month - 1] + (if month == 2 && leap { 1 } else { 0 });
}
fn observed_digest(raw: u8[:]) -> bool {
    if raw.len != 64 { return false; }
    for c in raw { if (c < '0' || c > '9') && (c < 'a' || c > 'f') { return false; } }
    return true;
}
fn observed_capture(c: ParseCapture) -> bool {
    return c.site == "https://www.poe2wiki.net" && c.pageid > 0 && c.revid > 0 && c.ns >= 0 &&
           source::valid_utf8(c.title) && wiki_api_title(c.ns, c.title) && wiki_title(c.title) == c.title &&
           observed_timestamp(c.captured_at) && observed_digest(c.sha256);
}
fn observation_prefix(out: u8[>..]&, c: ParseCapture) {
    format(out, c.site, "\t", c.title, "\t", c.ns, "\t", c.pageid, "\t", c.revid, "\t", c.captured_at, "\t", c.sha256, "\t");
}
fn observed_namespace(ns: i64, title: u8[:]) -> bool {
    // Special/Media can be link targets but never the captured positive page.
    if ns == -1 || ns == -2 {
        let prefix = if ns == -1 { "Special:" } else { "Media:" };
        return wiki_api_title_chars(title) && starts_with(title, prefix) && title.len > prefix.len;
    }
    return wiki_api_title(ns, title);
}
fn observed_rl(name: u8[:]) -> bool {
    if name.len == 0 || name.len > 255 { return false; }
    for c in name {
        if !(c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '_' || c == '-' || c == '.') { return false; }
    }
    return name != "." && name != "..";
}
enum ObservedExistence { Unknown, Exists, Missing, NotApplicable }
fn observed_existence(state: ObservedExistence) -> const u8[:] {
    return match state { Unknown => "unknown", Exists => "exists", Missing => "missing", NotApplicable => "not_applicable" };
}
struct Observation { property: i32, target: const u8[:], state: ObservedExistence, count: i64 = 1 }
struct ObservedCoverage { provided: bool = false, listed: i64 = 0, unique: i64 = 0 }
root struct ObservedSet {
    arena:     u8[>..]             = [],
    rows:      Observation[>..]    = [],
    coverage:  ObservedCoverage[6] = [ObservedCoverage {}; 6],
    warned:    bool                = false,
    continued: bool                = false,
}
fn collect_observation(o: ObservedSet&, ix: dictionary<const u8[:], i64>&, property: i64, target: u8[:], state: ObservedExistence) -> bool {
    o.coverage[property].listed++;
    let hit = ix.get(target);
    if hit {
        // Distinct existence assertions for one target are contradictory.
        if o.rows[hit].state != state { return false; }
        o.rows[hit].count++;
        return true;
    }
    if o.rows.len >= 1048576 { return false; }
    let start = o.arena.len;
    o.arena.append(target);
    ix.insert(o.arena[start..], o.rows.len);
    o.rows.push(Observation { property as i32, o.arena[start..], state });
    o.coverage[property].unique++;
    return true;
}
fn observed_parse(raw: u8[:], c: ParseCapture, o: ObservedSet&) -> bool {
    if raw.len == 0 || raw.len > observation_max || !source::valid_utf8(raw) || !observed_capture(c) { return false; }
    var nodes: json::Node[>..] = []; var decoded: u8[>..] = [];
    let root, error = json::parse(raw, nodes, decoded);
    if !profiling::snapshot_visible(root) || json::member(root, "error") || json::member(root, "errors") { return false; }
    let parse = json::member(root, "parse");
    if !profiling::snapshot_visible(parse) { return false; }
    let title, title_ok = json::as_string(json::member(parse, "title"));
    let pageid, page_ok = json::as_i64(json::member(parse, "pageid"));
    let revision, revision_ok = json::as_i64(json::member(parse, "revid"));
    if !title_ok || !page_ok || !revision_ok || title != c.title || pageid != c.pageid || revision != c.revid { return false; }
    if json::member(parse, "ns") {
        let ns, ok = json::as_i64(json::member(parse, "ns"));
        if !ok || ns != c.ns { return false; }
    }
    let warnings = json::member(root, "warnings");
    if warnings {
        if !profiling::snapshot_object(warnings) && !profiling::snapshot_array(warnings) { return false; }
        o.warned = true;
    }
    // MediaWiki parsewarnings and parsewarningshtml are response properties,
    // not necessarily top-level API warnings. Keep positive observations.
    for name in ["parsewarnings", "parsewarningshtml"] {
        let nested = json::member(parse, name);
        if !nested { continue; }
        if profiling::snapshot_array(nested) {
            if nested.first { o.warned = true; }
        } else {
            let warning, ok = json::as_string(nested);
            if !ok { return false; }
            if warning.len > 0 { o.warned = true; }
        }
    }
    let continuation = json::member(root, "continue");
    if continuation {
        if !profiling::snapshot_object(continuation) { return false; }
        o.continued = true;
    }
    for name, property in observation_properties {
        let list = json::member(parse, name);
        if !list { continue; }
        if !profiling::snapshot_array(list) { return false; }
        o.coverage[property].provided = true;
        var index = dictionary<const u8[:], i64> {};
        json::each(list) { entry =>
            if property >= 3 {
                let module, ok = json::as_string(entry);
                if !ok || !observed_rl(module) { return false; }
                if !collect_observation(o, index, property, str("ResourceLoader:", module), ObservedExistence.NotApplicable) { return false; }
            } else {
                if !profiling::snapshot_visible(entry) { return false; }
                if property == 2 {
                    let category, found = json::as_string(json::member(entry, "category"));
                    if !found || !wiki_api_title_chars(category) || !source::valid_utf8(category) { return false; }
                    let canonical = wiki_title(str("Category:", category));
                    if !observed_namespace(14, canonical) { return false; }
                    if !collect_observation(o, index, property, str("Page:", canonical), ObservedExistence.Unknown) { return false; }
                } else {
                    let raw_title, found = json::as_string(json::member(entry, "title"));
                    let ns, present = json::as_i64(json::member(entry, "ns"));
                    if !found || !present || !wiki_api_title_chars(raw_title) || !source::valid_utf8(raw_title) { return false; }
                    let canonical = wiki_title(raw_title);
                    if !observed_namespace(ns, canonical) { return false; }
                    var state = ObservedExistence.Unknown;
                    if json::member(entry, "exists") {
                        let exists, ok = json::as_bool(json::member(entry, "exists"));
                        if !ok { return false; }
                        state = if exists { ObservedExistence.Exists } else { ObservedExistence.Missing };
                    }
                    if !collect_observation(o, index, property, str("Page:", canonical), state) { return false; }
                }
            }
        };
    }
    return true;
}
fn response_status(o: ObservedSet&) -> const u8[:] {
    return if o.warned && o.continued { "warned_continued" } else if o.warned { "warned" } else if o.continued { "continued" } else { "no_reported_warning" };
}
fn observed_rows(c: ParseCapture, o: ObservedSet&, observations: u8[>..]&, coverage: u8[>..]&) {
    observations.append(observed_header);
    coverage.append(observed_coverage_header);
    for row in o.rows {
        observation_prefix(observations, c);
        format(observations, observation_properties[row.property], "\t", row.target, "\t", observed_existence(row.state), "\t", row.count, "\n");
    }
    for name, i in observation_properties {
        let property = o.coverage[i];
        let status = if !property.provided { "missing" } else if o.warned || o.continued { "provided_positive_only" } else { "provided" };
        observation_prefix(coverage, c);
        format(coverage, name, "\t", status, "\t", property.listed, "\t", property.unique, "\t", response_status(o), "\t", observation_scope, "\n");
    }
}
enum ObservationGroup { Transclusion, Link, ResourceLoader, Unsupported }
fn observed_group(property: i64) -> ObservationGroup {
    return if property == 0 { ObservationGroup.Transclusion } else if property < 3 { ObservationGroup.Link } else { ObservationGroup.ResourceLoader };
}
fn observed_group_name(group: ObservationGroup) -> const u8[:] {
    return match group { Transclusion => "transclusion", Link => "link_or_category", ResourceLoader => "resource_loader", Unsupported => "unsupported" };
}
fn static_group(relation: u8[:], target: u8[:]) -> ObservationGroup {
    if (relation == "transcludes" || relation == "invokes") && starts_with(target, "Page:") { return ObservationGroup.Transclusion; }
    if (relation == "links" || relation == "redirects") && starts_with(target, "Page:") { return ObservationGroup.Link; }
    if relation == "loads_module" && starts_with(target, "ResourceLoader:") { return ObservationGroup.ResourceLoader; }
    return ObservationGroup.Unsupported;
}
struct CompareObservation { group: ObservationGroup, target: const u8[:], direct: i64 = 0, candidate: i64 = 0, seen: i64 = 0, properties: u8 = 0 }
root struct ObservedComparison {
    arena:            u8[>..]                      = [],
    rows:             CompareObservation[>..]      = [],
    ids:              dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    static_available: bool                         = false,
    static_partial:   bool                         = false,
}
fn compare_group(g: ObservedComparison&, group: ObservationGroup, target: u8[:]) -> i64 {
    let key = str(observed_group_name(group), "\t", target);
    let known = g.ids.get(key);
    if known { return known; }
    let id = g.rows.len;
    let start = g.arena.len; g.arena.append(key);
    let saved = g.arena[start..];
    g.ids.insert(saved, id);
    g.rows.push(CompareObservation { group, saved[saved.len - target.len..] });
    return id;
}
fn compare_runtime(g: ObservedComparison&, o: ObservedSet&) {
    for row in o.rows {
        let id = compare_group(g, observed_group(row.property), row.target);
        g.rows[id].seen += row.count;
        g.rows[id].properties |= 1 as u8 << row.property;
    }
}
fn compare_triple(row: u8[:]) -> const u8[:], const u8[:], const u8[:], bool {
    let from, rest, ok = split_once(row, '\t');
    let relation, to, found = split_once(rest, '\t');
    let a = find(from, ":"); let b = find(to, ":");
    return from, relation, to, ok && found && a > 0 && a < from.len - 1 && relation.len > 0 && to.len > 1 &&
        (to[0] == '=' || b > 0 && b < to.len - 1) && !contains(to, '\t') && !contains(row, '\r') && !contains(row, 0);
}
fn comparable_target(group: ObservationGroup, target: u8[:]) -> bool {
    if group == ObservationGroup.ResourceLoader { return observed_rl(target[15..]); }
    let title = target[5..];
    return wiki_api_title_chars(title) && wiki_title(title) == title;
}

// Static facts must be backed by the exact source-page revision witness and
// matching source-line citations. Other pages can be in the same static
// snapshot, but their different revisions are NOT transcluded runtime revs.
fn compare_static(g: ObservedComparison&, c: ParseCapture, facts: u8[:], evidence: u8[:]) -> bool {
    if facts.len == 0 && evidence.len == 0 { return true; }
    if facts.len == 0 || evidence.len == 0 || facts.len > observation_tsv_max || evidence.len > observation_tsv_max ||
       !ends_with(facts, "\n") || !ends_with(evidence, "\n") || !source::valid_utf8(facts) || !source::valid_utf8(evidence) { return false; }
    let page = str("Page:", c.title);
    let witness = str(page, "\trevision\t=", c.revid);
    var required = dictionary<const u8[:], i64> {};
    var remaining = 0;
    var tail: const u8[:] = facts;
    while tail.len > 0 {
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        let from, relation, target, valid = compare_triple(row);
        if !valid { return false; }
        if from != page { continue; }
        if relation == "revision" {
            if row != witness || required.contains(row) { return false; }
        } else {
            let group = static_group(relation, target);
            if group == ObservationGroup.Unsupported { continue; }
            if !comparable_target(group, target) { return false; }
        }
        required.update(row, 0) { count => count++; };
        remaining++;
    }
    if !required.contains(witness) { return false; }
    var evidence_tail: const u8[:] = evidence;
    while evidence_tail.len > 0 {
        let row, rest, more = split_once(evidence_tail, '\n'); evidence_tail = rest;
        if contains(row, 0) || contains(row, '\r') { return false; }
        let fields = split(row, '\t');
        if fields.len != 7 { return false; }
        let rev = observed_decimal(fields[4]); let line = observed_decimal(fields[5]);
        let certainty = fields[6];
        if rev <= 0 || line < 0 || (certainty != "direct" && certainty != "candidate" && certainty != "unresolved") { return false; }
        if fields[3] != c.title { continue; }
        if rev != c.revid { return false; }
        let triple = row[..fields[0].len + fields[1].len + fields[2].len + 2];
        let from, relation, target, valid = compare_triple(triple);
        if !valid { return false; }
        if from == page && certainty == "unresolved" { g.static_partial = true; }
        let group = static_group(relation, target);
        if line == 0 && (triple != witness || certainty != "direct") { return false; }
        if from != page || (group == ObservationGroup.Unsupported && triple != witness) { continue; }
        let count = required.get(triple);
        if !count || count <= 0 || certainty == "unresolved" || (triple == witness && line != 0) { return false; }
        count--; remaining--;
        if triple != witness {
            if line <= 0 { return false; }
            let id = compare_group(g, group, target);
            if certainty == "direct" { g.rows[id].direct++; } else { g.rows[id].candidate++; }
        }
    }
    g.static_available = remaining == 0;
    return g.static_available;
}
fn compare_coverage(o: ObservedSet&, row: CompareObservation) -> const u8[:] {
    if o.warned || o.continued { return "positive_only"; }
    if row.group == ObservationGroup.Transclusion { return if o.coverage[0].provided { "provided" } else { "missing" }; }
    if row.group == ObservationGroup.Link {
        let category = starts_with(row.target, "Page:Category:");
        if o.coverage[1].provided && (!category || o.coverage[2].provided) { return "provided"; }
        if o.coverage[1].provided || category && o.coverage[2].provided { return "partial"; }
        return "missing";
    }
    if o.coverage[3].provided && o.coverage[4].provided && o.coverage[5].provided { return "provided"; }
    if o.coverage[3].provided || o.coverage[4].provided || o.coverage[5].provided { return "partial"; }
    return "missing";
}
fn comparison_rows(c: ParseCapture, o: ObservedSet&, g: ObservedComparison&, out: u8[>..]&) {
    out.append(observed_comparison_header);
    for row in g.rows {
        let present = row.direct + row.candidate > 0;
        let coverage = compare_coverage(o, row);
        let status = if !g.static_available { "static_unavailable" }
                     else if present && row.seen > 0 { "both" }
                     else if row.seen > 0 { "observed_only" }
                     else if coverage == "provided" { "static_only" }
                     else { "static_unconfirmed" };
        observation_prefix(out, c);
        format(out, observed_group_name(row.group), "\t", row.target, "\t", status, "\t", row.direct, "\t", row.candidate, "\t", row.seen, "\t");
        var first = true;
        for property, i in observation_properties {
            if row.properties & (1 as u8 << i) == 0 { continue; }
            if !first { out.push(','); }
            out.append(property); first = false;
        }
        format(out, "\t", coverage, "\t", if !g.static_available { "unavailable" } else if g.static_partial { "lexical_with_unresolved" } else { "lexical_only" }, "\t", observation_scope, "\n");
    }
}

// Digest is supplied at the package root (the existing native SHA-256).
// Stage all rows so malformed/mixed snapshots never publish partial tables.
fn compare_observed<Digest>(raw: u8[:], capture: ParseCapture, static_facts: u8[:], static_evidence: u8[:],
    observations: u8[>..]&, coverage: u8[>..]&, comparison: u8[>..]&) -> bool {
    if raw.len == 0 || raw.len > observation_max || !observed_capture(capture) || Digest(raw) != capture.sha256 { return false; }
    var observed = ObservedSet {};
    if !observed_parse(raw, capture, observed) { return false; }
    var graph = ObservedComparison {};
    if !compare_static(graph, capture, static_facts, static_evidence) { return false; }
    compare_runtime(graph, observed);
    observed_rows(capture, observed, observations, coverage);
    comparison_rows(capture, observed, graph, comparison);
    return true;
}
