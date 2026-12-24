import maintainer from "..";
import game from "../../game";
import storage from "../../storage";
import gems from "../../gems";
import formats from "../../formats";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing from "../../../tools/vendor/goose-test/testing";

fn triage_pin(old: u8[:], now: u8[:], wiki: u8[:], evidence: u8[:], out: u8[>..]&) -> bool {
    let a = source::sha256_hex(old); let b = source::sha256_hex(now); let c = source::sha256_hex(wiki); let d = source::sha256_hex(evidence);
    return maintainer::plan_triage(maintainer::TriageCapture { "1.0.0.1", "1.0.0.2", a, b, c, d }, old, now, wiki, evidence, 20, 65536, out);
}
fn triage_int(n: json::Node?, key: u8[:]) -> i64 {
    let v, ok = json::as_i64(json::member(n, key)); return if ok { v } else { -1 };
}
fn triage_string(n: json::Node?, key: u8[:]) -> const u8[:] {
    let v, ok = json::as_string(json::member(n, key)); return if ok { v } else { "" };
}
fn test_triage_exact_side_groups_and_direct_holds(t: Test&) {
    let old = "Skill:A\tname\t=Before\nSkill:A\tname\t=Before\n";
    let now = "Skill:A\tname\t=Before\nSkill:A\tname\t=After\n";
    let wiki = "Page:Alpha\trevision\t=10\nPage:Alpha\tgame identity\tSkill:A\nPage:Beta\trevision\t=11\nPage:Beta\tgame dependency skill_id\tSkill:A\nPage:Beta\tgame identity unresolved\t=variant absent\n";
    let e = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\nPage:Alpha\tgame identity\tSkill:A\tAlpha\t10\t1\tdirect\nPage:Beta\trevision\t=11\tBeta\t11\t0\tdirect\nPage:Beta\tgame dependency skill_id\tSkill:A\tBeta\t11\t1\tdirect\nPage:Beta\tgame identity unresolved\t=variant absent\tBeta\t11\t2\tunresolved\n";
    var out = str(""); t.truth(triage_pin(old, now, wiki, e, out));
    var nodes: json::Node[>..] = []; var dec = str(""); let root, error = json::parse(out, nodes, dec);
    let groups = json::member(root, "changed_groups"); let reviews = json::member(root, "reviews");
    guard groups && reviews else { t.truth(false); return; }
    let g = groups.first; guard g else { t.truth(false); return; }
    t.equal(triage_int(g, "removed_occurrences"), 1); t.equal(triage_int(g, "added_occurrences"), 1);
    t.equal(triage_int(g, "id"), 1); t.truth(!g.next);
    var n = 0;
    json::each(reviews) { review =>
        n++; let entity = triage_string(review, "entity"); let cls = triage_string(review, "classification");
        if entity == "Page:Alpha" { t.equal(cls, "direct_review"); }
        if entity == "Page:Beta" { t.equal(cls, "held_review"); }
        if entity == "Skill:A" { t.equal(cls, "changed_game_entity_review"); }
        let sides = json::member(review, "sides"); guard sides else { t.truth(false); return; }
        var side_count = 0;
        json::each(sides) { side =>
            side_count++; t.equal(triage_int(side, "group_id"), 1);
            let trigger = json::member(side, "trigger");
            t.equal(triage_int(trigger, "count"), 1);
            t.equal(triage_string(trigger, "target"), if triage_string(side, "side") == "removed" { "=Before" } else { "=After" });
        };
        t.equal(side_count, 2);
    };
    t.equal(n, 3);
    var again = str(""); t.truth(triage_pin(old, now, wiki, e, again)); t.equal(out[..], again[..]);
}
fn test_triage_large_group_synopsis_retains_review(t: Test&) {
    var old = str("Gem:Broad\tname\t=Broad\n"); var now = str("Gem:Broad\tname\t=Broad\n");
    for i in 1200 {
        format(old, "Gem:Broad\tadditional effect\tSkill:Removed", i, "-", "abcdefghijabcdefghijabcdefghij", "\n");
        format(now, "Gem:Broad\tadditional effect\tSkill:Added", i, "-", "abcdefghijabcdefghijabcdefghij", "\n");
    }
    let wiki = "Page:Alpha\trevision\t=10\nPage:Alpha\tgame identity\tGem:Broad\n";
    let evidence = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\nPage:Alpha\tgame identity\tGem:Broad\tAlpha\t10\t1\tdirect\n";
    var out = str(""); t.truth(triage_pin(old, now, wiki, evidence, out)); t.truth(out.len <= 65536);
    t.truth(find(out, "\"target_detail\":\"omitted_byte_budget\"") >= 0); t.truth(find(out, "\"removed\":null,\"added\":null") >= 0);
    t.truth(find(out, "\"removed_records\":1200,\"removed_occurrences\":1200") >= 0);
    t.truth(find(out, "\"added_records\":1200,\"added_occurrences\":1200") >= 0);
    t.truth(find(out, "\"entity\":\"Page:Alpha\",\"classification\":\"direct_review\"") >= 0);
    t.truth(find(out, "\"entity\":\"Gem:Broad\",\"classification\":\"changed_game_entity_review\"") >= 0);
    t.truth(find(out, "Skill:Removed0-") >= 0); t.truth(find(out, "Skill:Added0-") >= 0);
}
fn test_triage_pins_and_limits_atomic(t: Test&) {
    const old = "Skill:A\tname\t=X\n"; const now = "Skill:A\tname\t=Y\n";
    let a = source::sha256_hex(old); let b = source::sha256_hex(now); let z = source::sha256_hex("");
    var keep = str("keep");
    t.is_false(maintainer::plan_triage(maintainer::TriageCapture { "old", "new", b, b, z, z }, old, now, "", "", 20, 65536, keep));
    t.is_false(maintainer::plan_triage(maintainer::TriageCapture { "old", "new", a, b, z, z }, old, now, "", "", 20, 256, keep));
    t.is_false(maintainer::plan_triage(maintainer::TriageCapture { "old", "new", a, b, z, z }, old, now, "", "", 1001, 65536, keep));
    t.equal(keep[..], "keep");
}

fn test_triage_variant_binding_and_competing_index(t: Test&) {
    let old = "{{Item\n|metadata_id=Metadata/Items/Gems/F\n|class_id=Active Skill Gem\n|skill_id=Fire\n|gem_effect_id=Variant\n|gem_tier=1\n}}";
    let now = "{{Item\n|metadata_id=Metadata/Items/Gems/F\n|class_id=Active Skill Gem\n|skill_id=Fire\n|gem_effect_id=Variant\n|gem_tier=2\n}}";
    let a = source::sha256_hex(old); let b = source::sha256_hex(now);
    let before = maintainer::DraftCapture { "gem", "1.0.0.1", a, 1 }; let after = maintainer::DraftCapture { "gem", "1.0.0.2", b, 1 };
    var old_index = maintainer::VariantIndex {}; var new_index = maintainer::VariantIndex {};
    t.truth(maintainer::variant_index(old_index, old, before, source::sha256_hex));
    t.truth(maintainer::variant_index(new_index, now, after, source::sha256_hex));
    var audit = maintainer::VariantAudit { old: old_index, now: new_index, .. };
    let text = "{{Item\n|class_id=Active Skill Gem\n|metadata_id=Metadata/Items/Gems/F\n|skill_id=Fire\n}}";
    t.truth(maintainer::variant_page(audit, "Fire", 0, 1, 1, 1, "wikitext", text));
    var wiki = profiling::Facts {}; var ev = str("Page:Fire\trevision\t=1\tFire\t1\t0\tdirect\n");
    wiki.rows.append("Page:Fire\trevision\t=1\n");
    t.truth(maintainer::scan_game_page(wiki, ev, "Fire", 1, text));
    var fields = str(""); var game_old = profiling::Facts {}; var game_new = profiling::Facts {};
    t.truth(maintainer::project_drafts(old, before, game_old, fields, source::sha256_hex));
    t.truth(maintainer::project_drafts(now, after, game_new, fields, source::sha256_hex));
    let nb = source::sha256_hex(game_new.rows);
    fn bound(w: u8[:], e: u8[:], old_facts: u8[:], want: bool) {
        let op = source::sha256_hex(old_facts); let wp = source::sha256_hex(w); let ep = source::sha256_hex(e);
        let cap = maintainer::TriageCapture { "1.0.0.1", "1.0.0.2", op, nb, wp, ep };
        var out = str(""); t.truth(maintainer::plan_triage(cap, old_facts, game_new.rows, w, e, 20, 65536, out, audit));
        t.equal(find(out, "\"variant_binding\":{") >= 0, want);
        if want {
            t.truth(find(out, "\"entity\":\"Page:Fire\",\"classification\":\"held_review\"") >= 0);
            t.truth(find(out, "\"relationship\":\"candidate_variant_binding\"") >= 0);
            t.truth(find(out, "\"variant_candidates\":1") >= 0);
            t.truth(find(out, str("\"old_draft_sha256\":\"", a, "\"")) >= 0);
        } else {
            t.truth(find(out, "\"variant_withheld_index_mismatch\":1") >= 0);
        }
    }
    bound(wiki.rows, ev, game_old.rows, true);
    bound(str(wiki.rows, "Page:Explicit\trevision\t=2\nPage:Explicit\tgame identity\tGem:Metadata/Items/Gems/F#Variant\n"),
        str(ev, "Page:Explicit\trevision\t=2\tExplicit\t2\t0\tdirect\nPage:Explicit\tgame identity\tGem:Metadata/Items/Gems/F#Variant\tExplicit\t2\t2\tdirect\n"), game_old.rows, false);
    bound(wiki.rows, ev, str(game_old.rows, "Gem:Metadata/Items/Gems/F#Variant\tdraft class_id\t=Support Skill Gem\n"), false);
    // Need the candidate relation even when no explicit wiki edge reaches the
    // changed opaque stat. The ordinary graph remains untouched.
    let edge = "Gem:Metadata/Items/Gems/F#Variant\tdraft static_stat1_id\tStat:Opaque\n";
    let one = str(game_old.rows, edge, "Stat:Opaque\tname\t=Before\n");
    let two = str(game_old.rows, edge, "Stat:Opaque\tname\t=After\n");
    let sa = source::sha256_hex(one); let sb = source::sha256_hex(two); let sw = source::sha256_hex(wiki.rows); let se = source::sha256_hex(ev);
    var result = str("");
    t.truth(maintainer::plan_triage(maintainer::TriageCapture { "1.0.0.1", "1.0.0.2", sa, sb, sw, se }, one, two, wiki.rows, ev, 20, 65536, result, audit));
    t.truth(find(result, "\"source\":\"Gem:Metadata/Items/Gems/F#Variant\",\"relation\":\"draft static_stat1_id\",\"target\":\"Stat:Opaque\"") >= 0);
    t.truth(find(result, "\"variant_binding\":{") >= 0);
}
