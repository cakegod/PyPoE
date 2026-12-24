import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import os;
import binary;
import game from "../game";
import storage from "../storage";
import formats from "../formats";
import gems from "../gems";
import release from "../release";
import source from "../source";
import main from "..";
import testing from "../../tools/vendor/goose-test/testing";

fn test_skill1_sparse_axes(t: Test&) {
    var a = [Skill1Point { 4, 41 }, Skill1Point { 1, 11 }]; var b = [Skill1Point { 2, 22 }, Skill1Point { 1, 12 }];
    var joined: Skill1Level[>..] = [];
    t.truth(skill1_join(a[..], b[..], joined));
    t.equal(joined.len, 3); t.equal(joined[1].number, 2); t.equal(joined[1].effect, 11); t.equal(joined[2].stats, 22);
    joined.clear(); b[0].number = 0;
    t.truth(!skill1_join(a[..], b[..], joined)); t.equal(joined.len, 0);
    b[0].number = b[1].number;
    t.truth(!skill1_join(a[..], b[..], joined)); t.equal(joined.len, 0);
}
fn test_pinned_skill1_axes(t: Test&) {
    var root = str(""); let patch = "3.30.0.9.2";
    if !env("PYPOE_TEST_POE1_CLIENT", root) || table_build(root, "") != patch { t.skip("set a complete pinned PoE 1 client"); return; }
    var bytes = str(""); var cols: game::Column[>..] = []; var ds: game::Table[>..] = [];
    wiki_tables(root, patch, "English", 1, ["GrantedEffects", "GrantedEffectStatSets", "GrantedEffectsPerLevel", "GrantedEffectStatSetsPerLevel"], 4, bytes, cols, ds);
    let effects = ds[0]; let sets = ds[1]; let levels = ds[2]; let stats = ds[3];
    var idx = Skill1Axes {}; init_skill1_axes(idx, effects, sets, levels, stats);
    var raw = str(""); var joined: Skill1Level[>..] = []; var n = 0;
    for i in effects.count {
        joined.clear();
        if !skill1_levels(idx, i, reference(effects, i, "StatSet1"), levels, stats, joined) { t.fail(str("missing or duplicate level for effect ", i)); }
        for lv in joined {
            for v in [i, lv.number, lv.effect, lv.stats] { binary::write_u32le(raw, v as u32); }
        }
        n += joined.len;
    }
    t.equal(effects.count, 13258); t.equal(n, 81453);
    t.equal(source::sha256_hex(raw)[..], "1cf559a69d87d8d1c170f25ac2dcf60783a38fd0d91e927d5b4e2f8f762bf639");
}
