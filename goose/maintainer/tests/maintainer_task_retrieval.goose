import maintainer from "..";
import game from "../../game";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import source from "../../source";
import profiling from "../../profiling";
import json;
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_task_exact_path_high_degree_and_budget(t: Test&) {
    var game = str("Item:A\tgrants\tSkill:Target\nSkill:Target\tValue\t=12\n");
    // The target edge is deliberately oldest (ordinary capped adjacency may
    // omit it); no target-name or role-specific special cases in task mode.
    for i in 512 { format(game, "Item:A\tgrants\tSkill:Other", i, "\n"); }
    let steps = [maintainer::TaskStep { relation: "grants", target: "Skill:Target", origin: maintainer::TaskOrigin.Game }, maintainer::TaskStep { relation: "Value", target: "=12" }];
    let reverse = [maintainer::TaskStep { relation: "grants", direction: maintainer::TaskDirection.In, target: "Item:A" }];
    let reqs = [maintainer::TaskRequirement { "forward", "Item:A", steps[..], 1 }, maintainer::TaskRequirement { "reverse", "Skill:Target", reverse[..], 1 }];
    let empty: const u8[:][0] = []; var out = str("");
    t.truth(maintainer::task_retrieve(game, "", "", empty[..], reqs, 3, 8192, out));
    t.truth(find(out, "\"target\":\"=12\"") >= 0); t.truth(find(out, "\"reverse\":true") >= 0); t.truth(find(out, "Skill:Other") < 0);
    t.truth(find(out, "\"retained_paths\":1") >= 0); t.truth(find(out, "\"enumeration_truncated\":false") >= 0);
    let old = str(out); out.clear(); t.truth(maintainer::task_retrieve(game, "", "", empty[..], reqs, 3, 8192, out)); t.equal(out[..], old[..]);
    out.clear(); t.truth(maintainer::task_retrieve(game, "", "", empty[..], reqs, 2, 8192, out));
    t.truth(find(out, "\"omitted_by_row_budget\":1") >= 0); t.truth(find(out, "\"reverse\":true") < 0);
    var unknown = str(""); let miss = [maintainer::TaskRequirement { "missing", "Item:Unknown", steps[..], 1 }];
    t.truth(maintainer::task_retrieve(game, "", "", empty[..], miss, 10, 8192, unknown)); t.truth(find(unknown, "no_indexed_match") >= 0); t.truth(find(unknown, "\"anchor_found\":false") >= 0);
}
fn test_task_wiki_replay_and_unavailable_source(t: Test&) {
    let wiki = "Page:Owner\trevision\t=17\nPage:Owner\ttranscludes\tPage:Template:Foo\nPage:Template:Foo\trevision\t=18\nPage:Template:Foo\ttranscludes\tPage:Template:Bar\n";
    let evidence = "Page:Owner\trevision\t=17\tOwner\t17\t0\tdirect\nPage:Owner\ttranscludes\tPage:Template:Foo\tOwner\t17\t1\tdirect\nPage:Template:Foo\trevision\t=18\tTemplate:Foo\t18\t0\tdirect\nPage:Template:Foo\ttranscludes\tPage:Template:Bar\tTemplate:Foo\t18\t1\tdirect\n";
    let raw = "{\"query\":{\"pages\":[{\"ns\":0,\"title\":\"Owner\",\"revisions\":[{\"revid\":17,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{Foo}}\"}}}]},{\"ns\":10,\"title\":\"Template:Foo\",\"revisions\":[{\"revid\":18,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{Bar}}\"}}}]}]}}";
    let snapshots: const u8[:][1] = [raw]; let empty: const u8[:][0] = [];
    let steps = [maintainer::TaskStep { relation: "transcludes", target: "Page:Template:Foo", origin: maintainer::TaskOrigin.Wiki, verified_direct: true }, maintainer::TaskStep { relation: "transcludes", target: "Page:Template:Bar", origin: maintainer::TaskOrigin.Wiki, verified_direct: true }];
    let reqs = [maintainer::TaskRequirement { "schema", "Page:Owner", steps[..], 1 }]; var out = str("");
    t.truth(maintainer::task_retrieve("", wiki, evidence, snapshots[..], reqs, 10, 8192, out));
    t.truth(find(out, "\"snapshot_status\":\"matched_source\"") >= 0); t.truth(find(out, "{{Bar}}") >= 0); t.truth(find(out, "\"retained_paths\":1") >= 0);
    out.clear(); t.truth(maintainer::task_retrieve("", wiki, evidence, empty[..], reqs, 10, 8192, out));
    t.truth(find(out, "\"snapshot_status\":\"missing_snapshot\"") >= 0); t.truth(find(out, "\"confidence\":\"unresolved\"") >= 0);
    out.clear(); out.append("kept"); t.is_false(maintainer::task_retrieve("", wiki, "invalid", snapshots[..], reqs, 10, 8192, out)); t.equal(out[..], "kept");
}
