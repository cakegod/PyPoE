namespace maintainer;
import .generation;
import .passages;
import .investigate;
import dictionary;
import std;

// Borrow each pinned source only for this call. All-page staged consumers
// may verify a loaded generation in one pass; sparse queries require a seal.
// Results must be staged until the entire replay succeeds.
fn generation_active_pages<Read, Visit>(g: ActiveGeneration&, selected: bool[:]) -> bool {
    let pending = g.loaded && !g.ready && selected.len == 0;
    if (!g.ready && !pending) || g.failed || (selected.len > 0 && selected.len != g.sources.len) { return false; }
    for a, i in g.sources {
        if a.selected == 0 || (selected.len > 0 && !selected[i]) { continue; }
        var raw = str(""); var digest = str(""); corpus_digest_text(digest, a.digest);
        if !Read(i, raw) || raw.len != a.bytes || generation_replay_source(g, raw, a.format, digest, Visit) != i { return false; }
    }
    if pending {
        for &a in g.sources { a.verified = true; }
        return generation_seal(g);
    }
    return true;
}
fn prepare_active_context<Read>(g: ActiveGeneration&, hits: PassageHit[>..]&, by_page: dictionary<const u8[:], i32>&,
                                passages: Passage[>..]&, bytes: u8[>..]&) -> bool {
    if !g.ready || g.failed { return false; }
    var needed: bool[>..] = []; needed.resize(g.sources.len, false);
    by_page.each() { title, head =>
        let p = g.active.titles.get(title); if p { needed[g.active.pages[p].batch] = true; }
    };
    var accepted = true;
    let replay = generation_active_pages(g, needed, Read) { index, title, ns, pageid, latest, revision, model, content, offset, length =>
        let head = by_page.get(title);
        if accepted && head {
            if !contains(["wikitext", "Scribunto", "css", "javascript"], model) { accepted = false; }
            else { context_page(hits, head, ns, revision, model, content, passages, bytes); }
        }
    };
    if !replay || !accepted { return false; }
    review_context(hits); return true;
}
fn pack_active_context<Read>(retrieval: u8[:], g: ActiveGeneration&, limit: i64, out: u8[>..]&) -> bool {
    return pack_context_with(retrieval, limit, out) { hits, pages, passages, bytes =>
        prepare_active_context(g, hits, pages, passages, bytes, Read)
    };
}
fn investigate_active<Read>(game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], g: ActiveGeneration&,
                            requests: InvestigationQuery[:], row_budget: i64, byte_budget: i64, out: u8[>..]&) -> bool {
    for request in requests { if request.prose_query.len > 0 || request.prose_limit != 0 { return false; } }
    return investigate_with(game_facts, wiki_facts, evidence, [], requests, row_budget, byte_budget, out) { hits, pages, passages, bytes =>
        prepare_active_context(g, hits, pages, passages, bytes, Read)
    };
}
