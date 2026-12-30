import formats from "../../formats";
import maintainer from "..";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing;
import .maintainer_field_edits_helpers;
fn field_exact_spans_holds(t: Test&) {
    let p = fe_snapshot("Ring", 17, article, 7); let inputs: const u8[:][1] = [p[..]]; var out = str("");
    t.check(maintainer::plan_field_edits("item", item_old, item_new, inputs, 10, 8192, out));
    var nodes: json::Node[>..] = []; var decoded = str(""); let n, e = json::parse(out, nodes, decoded);
    let r = fe_row(n, "required_level"); t.equal(fe_s(r, "status"), "stale_exact"); t.equal(fe_s(r, "snapshot_freshness"), "latest_unknown");
    let proposal = json::member(r, "proposal"); let start = fe_i(proposal, "start_byte"); let end = fe_i(proposal, "end_byte");
    if start < 3 || end > article.len - 3 || start >= end { t.check(false); return; }
    t.equal(article[start..end], "5"); t.equal(article[start - 3..start], "   "); t.equal(article[end..end + 3], "   "); t.equal(fe_s(proposal, "replacement"), "8");
    t.equal(fe_s(fe_row(n, "required_strength"), "status"), "current"); t.equal(fe_s(fe_row(n, "required_dexterity"), "status"), "conflict");
    let h = fe_snapshot("Ring", 17, article, 7, 18); let historical: const u8[:][1] = [h[..]]; out.clear();
    t.check(maintainer::plan_field_edits("item", item_old, item_new, historical, 10, 8192, out));
    t.check(find(out, "\"status\":\"held\"") >= 0); t.check(find(out, "\"snapshot_freshness\":\"historical\"") >= 0); t.check(find(out, "\"replacement\"") < 0);
    let q = fe_snapshot("Another ring", 19, article, 8); let dup: const u8[:][2] = [p[..], q[..]]; out.clear();
    t.check(maintainer::plan_field_edits("item", item_old, item_new, dup, 10, 8192, out)); t.check(find(out, "\"identity_matches\":2") >= 0); t.check(find(out, "\"replacement\"") < 0);
}
fn draft_angle_scope_and_variant(t: Test&) {
    var a = maintainer::FieldArgs {}; t.check(maintainer::field_args(item_old, "item", a, true));
    t.equal(maintainer::field_value(a, item_old, "flavour_text").value, "On the edge <<Whispers>>");
    var ordinary = maintainer::FieldArgs {}; t.check(!(maintainer::field_args(item_old, "item", ordinary)));
    for bad in ["<<X|id=Fake>>", "<<X>>>", "<<X", "<<<<X>>>>"] {
        let at = find(item_old, "<<Whispers>>"); let text = str(item_old[..at], bad, item_old[at + 12..]); var fields = maintainer::FieldArgs {}; t.check(!(maintainer::field_args(text, "item", fields, true)));
    }
    let before = "{{Item\n|metadata_id = Metadata/Items/Gems/Fireball\n|gem_effect_id = FireballEffect\n|class_id = Active Skill Gem\n|skill_id = FireballPlayer\n|cast_time = 1.0\n}}";
    let after = "{{Item\n|metadata_id = Metadata/Items/Gems/Fireball\n|gem_effect_id = FireballEffect\n|class_id = Active Skill Gem\n|skill_id = FireballPlayer\n|cast_time = 0.8\n}}";
    let partial = "{{Item\n|metadata_id = Metadata/Items/Gems/Fireball\n|class_id = Active Skill Gem\n|skill_id = FireballPlayer\n|cast_time = 1.0\n}}";
    let p = fe_snapshot("Fireball", 20, partial, 8); let snapshots: const u8[:][1] = [p[..]]; var out = str("");
    t.check(maintainer::plan_field_edits("gem", before, after, snapshots, 10, 8192, out)); t.check(find(out, "\"partial_identity_matches\":1") >= 0); t.check(find(out, "\"replacement\"") < 0);
}
fn active_staged_field_last_source_failure(t: Test&) {
    let raw = fe_jsonl("Ring", 7, 17, article); let second = fe_jsonl("Unrelated", 8, 18, "[[Unrelated]]\n"); let sha1 = source::sha256_hex(raw); let sha2 = source::sha256_hex(second);
    var c = maintainer::Corpus {}; var g = maintainer::ActiveGeneration { active: c };
    t.check(maintainer::generation_add_source(g, raw, maintainer::CorpusFormat.JsonLines, sha1)); t.check(maintainer::generation_add_source(g, second, maintainer::CorpusFormat.JsonLines, sha2)); t.check(maintainer::generation_seal(g));
    var manifest = str(""); t.check(maintainer::generation_manifest(g, manifest));
    let p = fe_snapshot("Ring", 17, article, 7); let q = fe_snapshot("Unrelated", 18, "[[Unrelated]]\n", 8); let snapshots: const u8[:][2] = [p[..], q[..]];
    var expected = str(""); t.check(maintainer::plan_field_edits("item", item_old, item_new, snapshots, 10, 8192, expected));
    t.check(fe_replay(manifest, raw, second, expected, false));
    t.check(fe_replay(manifest, raw, second, expected, true));
}

fn locator_reproduces_context_and_rejects_mutation(t: Test&) { t.check(fe_locator_check()); }
