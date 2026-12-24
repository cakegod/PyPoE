import game from "../game";
import storage from "../storage";
import source from "../source";
import maintainer from "../maintainer";
import profiling from "../profiling";
import dictionary;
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
fn row_limit(raw: u8[:]) -> i64 {
    for ch in raw { if ch < '0' || ch > '9' { abort("Expected a decimal LIMIT from 1 to 1000"); } }
    let n, ok = parse_int(raw);
    if !ok || n <= 0 || n > 1000 { abort("Expected a decimal LIMIT from 1 to 1000"); }
    return n;
}
fn clean_title(title: u8[:]) -> bool {
    if title.len == 0 || title.len > 512 { return false; }
    for ch in title { if ch < 0x20 || ch == 0x7f || contains("#<>[]|{}", ch) { return false; } }
    return true;
}
fn namespace_title(ns: i64, title: u8[:]) -> bool {
    let prefix, rest, named = split_once(title, ':');
    if !named { return ns == 0; }
    // English MediaWiki titles and PoE2Wiki's repository-configured data
    // namespaces (pypoe/support/sites.py). Unknown namespace numbers require
    // site-specific metadata rather than guessing from a prefix.
    let standard = ["", "Talk", "User", "User talk", "Path of Exile 2 Wiki", "",
                    "File", "File talk", "MediaWiki", "MediaWiki talk", "Template", "Template talk",
                    "Help", "Help talk", "Category", "Category talk"];
    for name, id in standard {
        if name.len > 0 && prefix == name { return ns == id && rest.len > 0; }
    }
    let custom = ["Buff", "Passive Skill", "Modifier", "Monster", "Stat", "Skill", "Area", "Guide", "Map"];
    for name, offset in custom {
        if prefix == name { return ns == 10000 + 2 * offset && rest.len > 0; }
    }
    if prefix == "Widget" { return ns == 274 && rest.len > 0; }
    if prefix == "Module" { return ns == 828 && rest.len > 0; }
    if prefix == "Module talk" { return ns == 829 && rest.len > 0; }
    return ns == 0;
}
fn game_namespace(ns: i64) -> bool {
    return ns == 0 || ns == 10002 || ns == 10004 || ns == 10006 || ns == 10012;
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
            if !clean_title(title) || !clean_title(canonical) || !namespace_title(ns, canonical) ||
               content.len > MAX_PAGE || seen.contains(canonical) || revisions.contains(revision) {
                abort(str("Invalid or repeated page/revision: ", title));
            }
            let at = titles.len; titles.append(canonical);
            seen.insert(titles[at..], true); revisions.insert(revision, true);
            let f = facts.rows.len; let e = evidence.len;
            format(facts.rows, "Page:", canonical, "\trevision\t=", revision, "\n");
            format(evidence, facts.rows[f..facts.rows.len - 1], "\t", canonical, "\t", revision, "\t0\tdirect\n");
            if model == "wikitext" {
                if !maintainer::scan_wikitext(facts, evidence, canonical, revision, content) ||
                   !maintainer::scan_code(facts, evidence, canonical, revision, content, model) ||
                   (game_namespace(ns) && !maintainer::scan_game_page(facts, evidence, canonical, revision, content)) {
                    abort(str("Unable to index: ", canonical));
                }
            } else if model == "Scribunto" || model == "javascript" || model == "css" {
                if !maintainer::scan_code(facts, evidence, canonical, revision, content, model) { abort(str("Unable to index: ", canonical)); }
            } else { abort(str("Unsupported content model: ", model)); }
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
fn main() {
    let a = args();
    if a.len >= 4 && a[1] == "index" { index(a[2..]); return; }
    if a.len == 7 && (a[1] == "query" || a[1] == "patch") {
        let limit = row_limit(a[6]);
        var old = str(""); var game = str(""); var wiki = str(""); var evidence = str(""); var result = str("");
        if a[1] == "query" {
            if a[5].len == 0 || a[5].len > 256 { abort("Expected a nonempty QUERY of at most 256 bytes"); }
            read_bounded(a[2], maintainer::max_fact_bytes, game);
            read_bounded(a[3], maintainer::max_fact_bytes - game.len, wiki);
            read_bounded(a[4], maintainer::max_fact_bytes, evidence);
            if !maintainer::retrieve(game, wiki, evidence, a[5], limit, result) { abort("Invalid retrieval inputs"); }
        } else {
            read_bounded(a[2], MAX_TSV, old); read_bounded(a[3], MAX_TSV, game);
            read_bounded(a[4], MAX_TSV, wiki); read_bounded(a[5], MAX_TSV, evidence);
            if !maintainer::plan_patch(old, game, wiki, evidence, limit, result) { abort("Invalid patch inputs"); }
        }
        write_stdout(result); return;
    }
    abort("maintainer index OUTPUT_PREFIX API_JSON... | maintainer query GAME_FACTS WIKI_FACTS EVIDENCE QUERY LIMIT | maintainer patch OLD_FACTS NEW_FACTS WIKI_FACTS EVIDENCE LIMIT");
}
