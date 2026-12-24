namespace maintainer;
import std;
import dictionary;
import profiling;
import source;

// Reproduce lexical evidence from every selected captured source partition.
// A digest pins exact supplied bytes, not the live wiki or parser expansion.
enum ReplayStatus { Pending, Reproduced, Mismatch, Unsupported, ExtractionFailed }
struct CoveragePartition {
    status:   ReplayStatus = ReplayStatus.Pending,
    expected: i64          = 0, reproduced: i64 = 0,
    conflict: bool         = false,
}
root struct CoverageVerification {
    binding:           u8[32]                       = [0; 32], wiki_sha: u8[32] = [0; 32], evidence_sha: u8[32] = [0; 32],
    pages:             CoveragePartition[>..]       = [],
    expected:          dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    checked:           bool[>..]                    = [],
    active_generation: bool                         = false, inactive_rows: i64 = 0, outside_source_evidence_rows: i64 = 0, ready: bool = false,
}
fn coverage_inputs(wiki: u8[:], evidence: u8[:]) -> bool {
    if wiki.len + evidence.len > 128 * 1024 * 1024 { return false; }
    for input_index in 2 {
        let text: const u8[:] = if input_index == 0 { wiki } else { evidence };
        if !plan_text(text, false) { return false; }
        var rest: const u8[:] = text;
        var count = 0;
        while rest.len > 0 {
            let row, tail, more = split_once(rest, '\n'); rest = tail;
            count++;
            if count > 2000000 || row.len > 65536 { return false; }
            let a, b, d, valid = plan_triple(if input_index == 0 { row } else {
                let fields = split(row, '\t');
                if fields.len != 7 { return false; }
                row[..fields[0].len + fields[1].len + fields[2].len + 2]
            });
            if !valid || a.len > 4096 || b.len > 4096 || (d[0] != '=' && d.len > 4096) { return false; }
        }
    }
    return true;
}
fn coverage_corpus_binding(c: Corpus&) -> u8[32] {
    if c.pages.len == 0 || c.batches.len == 0 { return [0; 32]; }
    var cursor = 0;
    for b, i in c.batches {
        if b.first != cursor || b.count <= 0 || b.count > c.pages.len - cursor { return [0; 32]; }
        for j in b.count {
            let p = c.pages[cursor + j];
            if p.batch != i || p.ordinal != j { return [0; 32]; }
        }
        cursor += b.count;
    }
    if cursor != c.pages.len { return [0; 32]; }
    var raw = str(""); corpus_manifest(c, raw);
    return source::sha256_bytes(raw);
}
fn init_coverage_index(v: CoverageVerification&, c: Corpus&, wiki: u8[:], evidence: u8[:], binding: u8[32], count: i64, active: bool) -> bool {
    if v.ready || binding == generation_zero || count <= 0 || !coverage_inputs(wiki, evidence) { return false; }
    var w = PlanWiki {};
    if !plan_load_wiki(w, wiki, evidence) { return false; }
    var conflicts: bool[>..] = []; conflicts.resize(c.pages.len, false);
    for fact in w.facts {
        var n = 0; var cursor = fact.evidence;
        while cursor >= 0 { n++; cursor = w.evidence[cursor].next; }
        if n == fact.count { continue; }
        // A multiplicity mismatch must have a captured owner that can be
        // held. An orphan typed fact cannot silently disappear from replay.
        var attributed = false;
        let src, role, dst, valid = plan_triple(fact.row);
        if starts_with(src, "Page:") {
            let p = c.titles.get(src[5..]); if p { conflicts[p] = true; attributed = true; }
        }
        if starts_with(dst, "Page:") && (role == "declared_by" || role == "populated_by") {
            let p = c.titles.get(dst[5..]); if p { conflicts[p] = true; attributed = true; }
        }
        cursor = fact.evidence;
        while cursor >= 0 {
            let p = c.titles.get(w.evidence[cursor].page);
            if p { conflicts[p] = true; attributed = true; }
            cursor = w.evidence[cursor].next;
        }
        if !attributed { return false; }
    }
    v.pages.resize(c.pages.len, CoveragePartition {});
    for bad, i in conflicts { v.pages[i].conflict = bad; }
    v.checked.resize(count, false);
    v.active_generation = active; v.binding = binding;
    v.wiki_sha = source::sha256_bytes(wiki); v.evidence_sha = source::sha256_bytes(evidence);
    var tail: const u8[:] = evidence;
    while tail.len > 0 {
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        let fields = split(row, '\t'); let owner = c.titles.get(fields[3]);
        if owner {
            v.pages[owner].expected++;
            let p = c.pages[owner];
            if plan_natural(fields[4]) != p.revision || plan_natural(fields[5]) > p.lines {
                v.pages[owner].conflict = true;
            }
        } else { v.outside_source_evidence_rows++; }
        let count: i64& = v.expected.get_or_insert(row, 0); count++;
    }
    v.ready = true;
    return true;
}
fn init_coverage_verification(v: CoverageVerification&, c: Corpus&, wiki: u8[:], evidence: u8[:]) -> bool {
    return init_coverage_index(v, c, wiki, evidence, coverage_corpus_binding(c), c.batches.len, false);
}
fn coverage_replay_page(v: CoverageVerification&, c: Corpus&, index: i32, content: u8[:]) -> CoveragePartition {
    var p = v.pages[index];
    let row = c.pages[index]; let title = c.corpus_title(row); let model = c.corpus_model(row);
    if !contains(["wikitext", "Scribunto", "javascript", "css"], model) {
        p.status = ReplayStatus.Unsupported; return p;
    }
    var facts = profiling::Facts {}; var ev = str("");
    facts.note("Page", title, "revision", str(row.revision));
    format(ev, facts.rows[..facts.rows.len - 1], "\t", title, "\t", row.revision, "\t0\tdirect\n");
    if !extract_wiki_page(facts, ev, title, row.ns, row.revision, model, content) {
        p.status = ReplayStatus.ExtractionFailed; return p;
    }
    var actual = dictionary<const u8[:], i64> {};
    var tail: const u8[:] = ev;
    var matched = !p.conflict;
    while tail.len > 0 {
        let claim, rest, more = split_once(tail, '\n'); tail = rest;
        p.reproduced++;
        let n: i64& = actual.get_or_insert(claim, 0); n++;
        let expected = v.expected.get(claim);
        if !expected || n > expected { matched = false; }
    }
    p.status = if matched && p.reproduced == p.expected { ReplayStatus.Reproduced } else { ReplayStatus.Mismatch };
    return p;
}
fn verify_coverage_batch(v: CoverageVerification&, c: Corpus&, raw: u8[:], format: CorpusFormat) -> bool {
    if !v.ready || v.active_generation || c.pages.len != v.pages.len || c.batches.len != v.checked.len { return false; }
    let digest = source::sha256_bytes(raw); let index = c.corpus_batch_at(digest);
    if index < 0 { return false; }
    let b = c.batches[index];
    if b.bytes != raw.len || b.format != format { return false; }
    if v.checked[index] { return true; }
    var staged: CoveragePartition[>..] = [];
    var valid = true;
    let ok = corpus_pages(raw, format) { title, ns, id, latest, revision, model, content, offset, length =>
        let at = staged.len;
        if at >= b.count { valid = false; }
        else {
            let p = c.pages[b.first + at];
            if p.id != id || p.revision != revision || p.latest != latest || p.ns != ns || c.corpus_title(p) != title ||
                c.corpus_model(p) != model || p.bytes != content.len || p.digest != source::sha256_bytes(content) {
                valid = false;
            }
            staged.push(if valid { coverage_replay_page(v, c, (b.first + at) as i32, content) } else { CoveragePartition {} });
        }
    };
    if !ok || !valid || staged.len != b.count { return false; }
    for row, i in staged { v.pages[b.first + i] = row; }
    v.checked[index] = true;
    return true;
}
fn coverage_binding_ok(v: CoverageVerification&, binding: u8[32], wiki: u8[:], evidence: u8[:]) -> bool {
    return v.ready && binding != generation_zero && binding == v.binding && v.wiki_sha == source::sha256_bytes(wiki) && v.evidence_sha == source::sha256_bytes(evidence);
}

fn coverage_generation_binding(g: ActiveGeneration&, staged: bool = false) -> u8[32] {
    if (!g.ready && !(staged && g.loaded)) || g.failed || g.active.pages.len == 0 ||
        g.active.batches.len != 0 || g.active.has_inventory || g.active.coverage.len != 0 ||
        g.active.pages.len != g.ranges.len || g.active.ids.count != g.active.pages.len ||
        g.active.revisions.count != g.active.pages.len || g.active.titles.count != g.active.pages.len ||
        g.slots.count != g.active.pages.len || g.source_ids.count != g.sources.len { return [0; 32]; }
    var selected: i32[>..] = []; selected.resize(g.sources.len, 0);
    for a, i in g.sources {
        let index = g.source_ids.get(a.digest);
        if !index || index != i || (!staged && !a.verified) { return [0; 32]; }
    }
    for p, i in g.active.pages {
        if p.batch < 0 || p.batch >= g.sources.len || p.ordinal < 0 || p.ordinal >= g.sources[p.batch].rows ||
            p.title_at < 0 || p.title_len <= 0 || p.title_len > g.active.names.len - p.title_at ||
            p.model_at < 0 || p.model_len <= 0 || p.model_len > g.active.names.len - p.model_at ||
            !generation_range_ok(g.sources[p.batch], g.ranges[i]) { return [0; 32]; }
        let id = g.active.ids.get(p.id); let rev = g.active.revisions.get(p.revision);
        let title = g.active.titles.get(g.active.corpus_title(p)); let slot = g.slots.get(generation_slot(p.batch, p.ordinal));
        if !id || id != i || !rev || rev != i || !title || title != i || !slot || slot != i { return [0; 32]; }
        selected[p.batch]++;
    }
    for a, i in g.sources { if selected[i] != a.selected || a.selected <= 0 { return [0; 32]; } }
    var raw = str("");
    return if generation_manifest_bytes(g, raw) { source::sha256_bytes(raw) } else { [0; 32] };
}
fn init_active_coverage_verification(v: CoverageVerification&, g: ActiveGeneration&, wiki: u8[:], evidence: u8[:]) -> bool {
    if !init_coverage_index(v, g.active, wiki, evidence, coverage_generation_binding(g, true), g.sources.len, true) { return false; }
    for a in g.sources { v.inactive_rows += a.rows - a.selected; }
    return true;
}
struct ActiveCoveragePartition { index: i32, result: CoveragePartition }
fn verify_active_coverage_source(v: CoverageVerification&, g: ActiveGeneration&, index: i64, raw: u8[:]) -> bool {
    if !v.ready || !v.active_generation || g.failed || (!g.ready && !g.loaded) || index < 0 ||
        index >= g.sources.len || v.checked.len != g.sources.len || v.pages.len != g.active.pages.len { return false; }
    let a = g.sources[index];
    if raw.len != a.bytes { return false; }
    var pin = str(""); corpus_digest_text(pin, a.digest);
    if v.checked[index] {
        return g.sources[index].verified && source::sha256_bytes(raw) == a.digest;
    }
    var rows: ActiveCoveragePartition[>..] = [];
    let found = generation_replay_source(g, raw, a.format, pin) { i, title, ns, id, latest, revision, model, content, offset, length =>
        rows.push(ActiveCoveragePartition { i, coverage_replay_page(v, g.active, i, content) });
    };
    if found != index || rows.len != a.selected { return false; }
    for row in rows { v.pages[row.index] = row.result; }
    v.checked[index] = true; g.sources[index].verified = true;
    return true;
}
fn audit_verified_active_coverage(g: ActiveGeneration&, v: CoverageVerification&, game: u8[:], wiki: u8[:], evidence: u8[:], limit: i64, out: u8[>..]&,
    capture: ParseCapture? = null, parse_raw: u8[:] = "") -> bool {
    return v.active_generation && coverage_binding_ok(v, coverage_generation_binding(g), wiki, evidence) &&
        coverage_audit(g.active, game, wiki, evidence, limit, out, capture, parse_raw, v);
}
