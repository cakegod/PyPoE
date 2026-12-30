import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing;
import .maintainer_investigate_helpers;
fn investigation_exact_witness_routes_and_source(t: Test&) {
    let a = "A rare ward shields the player.\n\n{{Other}}\n[[B]]\n"; let b = "A different ward.\n\n[[A]]\n";
    let p = investigation_snapshot("A", 17, a); let q = investigation_snapshot("B", 18, b);
    let inputs: const u8[:][2] = [p[..], q[..]];
    var f = profiling::Facts {}; var ev = str("");
    for text, i in [a, b] {
        let title = if i == 0 { "A" } else { "B" }; let rev = 17 + i; let at = f.rows.len;
        f.note("Page", title, "revision", str(rev)); format(ev, f.rows[at..f.rows.len - 1], "\t", title, "\t", rev, "\t0\tdirect\n");
        t.check(maintainer::extract_wiki_page(f, ev, title, 0, rev, "wikitext", text));
    }
    let requests = [maintainer::InvestigationQuery { "Page:A | links", 12, "rare ward", 2 },
                    maintainer::InvestigationQuery { "Page:B | links", 12 },
                    maintainer::InvestigationQuery { "Page:A | links", 12 },
                    maintainer::InvestigationQuery { "", 5 }];
    var out = str(""); t.check(maintainer::investigate("", f.rows, ev, inputs, requests, 50, 65536, out));
    var nodes: json::Node[>..] = []; var decoded = str(""); let root, err = json::parse(out, nodes, decoded);
    let traces = json::member(root, "trace"); let evidence = json::member(root, "evidence"); let passages = json::member(root, "passages");
    guard traces && evidence && passages else { t.check(false); return; }
    var evidence_rows: const json::Node&[>..] = []; json::each(evidence) { r => evidence_rows.push(r); };
    var psg:           const json::Node&[>..] = []; json::each(passages) { r => psg.push(r); };
    let cov = json::member(root, "coverage");
    t.check(inv_int(cov, "retrieved_rows") > evidence_rows.len);
    t.equal(inv_int(cov, "included_evidence"), evidence_rows.len);
    t.equal(inv_int(cov, "omitted_evidence"), 0); t.equal(inv_int(cov, "first_rank_retained_queries"), 3);
    for req, i in requests[..3] {
        var ranked = str(""); t.check(maintainer::retrieve("", f.rows, ev, req.query, req.limit, ranked));
        let rows = split(ranked[maintainer::retrieval_header.len..ranked.len - 1], '\n');
        var count = 0;
        json::each(traces) { trace =>
            if inv_int(trace, "query") == i + 1 {
                let rank = inv_int(trace, "rank"); let id = inv_int(trace, "evidence"); let fields = split(rows[count], '\t'); count++;
                t.equal(rank, count); t.check(id > 0 && id <= evidence_rows.len);
                let witness .= evidence_rows[id - 1];
                t.equal(inv_text(witness, "source"), fields[5]); t.equal(inv_text(witness, "predicate"), fields[6]); t.equal(inv_text(witness, "target"), fields[7]);
                t.equal(inv_text(trace, "matched_entity"), fields[2]);
                let pass = inv_int(witness, "passage");
                if pass > 0 {
                    let quote .= psg[pass - 1]; t.equal(inv_text(quote, "page"), inv_text(witness, "page"));
                    t.check(inv_int(quote, "first_line") <= inv_int(witness, "line") && inv_int(quote, "last_line") >= inv_int(witness, "line"));
                    t.check(find(if inv_text(quote, "page") == "A" { a } else { b }, inv_text(quote, "text")) >= 0);
                }
            }
        };
        t.equal(count, rows.len);
    }
    t.check(find(out, "\"status\":\"included\"") >= 0); t.check(find(out, "rare ward shields") >= 0);
    t.check(find(out, "\"coverage\":\"invalid_query\"") >= 0);
    var again = str(""); t.check(maintainer::investigate("", f.rows, ev, inputs, requests, 50, 65536, again)); t.equal(out[..], again[..]);
}
fn investigation_rank_major_bounded_prefixes(t: Test&) {
    var game_facts = str(""); var queries = str(""); var requests: maintainer::InvestigationQuery[>..] = [];
    for i in 10 {
        let at = queries.len; format(queries, "Skill:X", i); requests.push(maintainer::InvestigationQuery { queries[at..], 20 });
        for j in 10 { format(game_facts, "Skill:X", i, "\tname\t=Value-", i, "-", j, "\n"); }
    }
    var roomy = str(""); t.check(maintainer::investigate(game_facts, "", "", [], requests, 200, 65536, roomy));
    for budget in [256, 4096, 8192, 16384, 32768, 65536] {
        var out = str("keep"); let ok = maintainer::investigate(game_facts, "", "", [], requests, 200, budget, out);
        if !ok { t.equal(out[..], "keep"); continue; }
        t.check(out.len - 4 <= budget);
        var ns: json::Node[>..] = []; var dec = str(""); let root, e = json::parse(out[4..], ns, dec);
        let cov = json::member(root, "coverage"); let traces = json::member(root, "trace");
        guard cov && traces else { t.check(false); return; }
        var counts: i64[10] = [0; 10];
        json::each(traces) { r =>
            let id = inv_int(r, "query"); let evidence = inv_int(r, "evidence");
            t.check(id >= 1 && id <= 10); counts[id - 1]++;
            t.equal(inv_int(r, "rank"), counts[id - 1]);
            t.check(evidence > 0 && evidence <= inv_int(cov, "included_evidence"));
        };
        if budget >= 16384 {
            t.equal(inv_int(cov, "first_rank_retained_queries"), 10);
            for count in counts { t.check(count > 0); }
        }
        t.equal(inv_int(cov, "included_evidence") + inv_int(cov, "omitted_evidence"), inv_int(cov, "unique_evidence"));
    }
}
fn investigation_invalid_corpus_and_budget_atomic(t: Test&) {
    let p = investigation_snapshot("A", 17, "[[B]]");
    let snapshots: const u8[:][2] = [p[..], p[..]];
    let q = [maintainer::InvestigationQuery { "Skill:X", 12 }]; var keep = str("keep");
    t.check(!(maintainer::investigate("Skill:X\tname\t=X\n", "", "", snapshots, q, 12, 4096, keep)));
    t.check(!(maintainer::investigate("Skill:X\tname\t=X\n", "", "", [], q, 11, 4096, keep)));
    t.check(!(maintainer::investigate("bad\n", "", "", [], q, 12, 4096, keep)));
    t.equal(keep[..], "keep");
}
