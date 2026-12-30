import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import os;
import game from "../game";
import storage from "../storage";
import formats from "../formats";
import gems from "../gems";
import release from "../release";
import source from "../source";
import fixtures_dat from "./fixtures_dat";
import main from "..";
import testing;

fn shared_skill1_mechanical_fields_classify_all_levels_and_support(t: Test&) {
    var es = str(""); var ss = str("");
    for f in skill1_columns { if f.mode == 4 { continue; }
        let name = str(f.source, if f.mode == 2 { ":ref|list|int" } else if f.mode == 3 { ":ref|list|ref|out" } else { ":int" });
        if f.stats { format(ss, name, " "); } else { format(es, name, " "); }
    }
    let ec = game::layout(trim(es), 8); let sc = game::layout(trim(ss), 8);
    var e = Fake {}; var s = Fake {}; e.fake_init(ec[ec.len - 1].offset + ec[ec.len - 1].size); s.fake_init(sc[sc.len - 1].offset + sc[sc.len - 1].size);
    for i in 3 {
        e.fake_row(); s.fake_row();
        for c in ec { if c.name == "CostMultiplier" { e.fake_int(i, c.offset, 125); } if c.name == "Cooldown" && i == 2 { e.fake_int(i, c.offset, 300); } }
        for c in sc { if c.name == "SpellCritChance" { s.fake_int(i, c.offset, 500); } if c.name == "AttackCritChance" && i == 2 { s.fake_int(i, c.offset, 800); } }
    }
    e.fake_finish(); s.fake_finish();
    let effects = game::open_dat(e.data, ec, 8); let stats = game::open_dat(s.data, sc, 8);
    var m = Skill1Mechanics {}; let axis = [Skill1Level { 1, 0, 0 }, Skill1Level { 2, 1, 1 }, Skill1Level { 7, 2, 2 }];
    let dt: f64[3] = [0.0, 1500.0, 0.0]; var err = str(""); var out = str("");
    t.check(skill1_prepare_mechanics(m, axis, effects, stats, effects, dt, err)); t.equal(err, "");
    for i in 4 { skill1_mechanical_fields(m, true, i) { key, v => format(out, key, "=", v, "\n"); }; }
    t.check(find(out, "static_cost_multiplier=125\n") >= 0); t.check(find(out, "static_critical_strike_chance=5\n") >= 0);
    t.check(find(out, "level2_duration=1.5\n") >= 0); t.check(find(out, "level3_critical_strike_chance=8\n") >= 0); t.check(find(out, "level3_cooldown=0.3\n") >= 0);
    t.check(find(out, "static_cooldown") < 0 && find(out, "level1_duration") < 0 && find(out, "level7_") < 0);
    out.clear(); skill1_mechanical_fields(m, false, 0) { k, v => format(out, k, "=", v, "\n"); }; t.check(find(out, "cost_multiplier") < 0);
    t.equal(skill1_n(1000001.0), "1e+06"); t.equal(skill1_n(0.00001234567), "1.23457e-05");
}

// Oracle is the original pinned first 128 effects' ordered skill_id plus every
// static/level mechanical property (2,410 lines). No Python runtime is needed.
fn pinned_skill1_mechanical_fields(t: Test&) {
    let patch = "3.30.0.9.2"; var root = str(""); if !env("PYPOE_TEST_CLIENT", root) || table_build(root, "") != patch { t.omit(Omit.Skip, "set matching PoE 1 client cache"); return; }
    var data = str(""); var cols: game::Column[>..] = []; var tables: game::Table[>..] = [];
    wiki_tables(root, patch, "English", 1, ["GrantedEffects", "GrantedEffectStatSets", "GrantedEffectsPerLevel", "GrantedEffectStatSetsPerLevel", "CostTypes", "Stats"], 6, data, cols, tables);
    let eff = tables[0]; let sets = tables[1]; let el = tables[2]; let sl = tables[3]; let costs = tables[4]; let st = tables[5]; var idx = Skill1Axes {};
    init_skill1_axes(idx, eff, sets, el, sl); var duration = -1; for i in st.count { if text_at(st, i, "Id") == "base_skill_effect_duration" { duration = i; break; } }
    t.check(duration >= 0); var stream = str(""); var count = 0; var err = str("");
    fn sum(t: game::Table&, row: i64, ids: u8[:], amounts: u8[:]) -> f64 {
        let keys = list_at(t, row, ids); let values = list_at(t, row, amounts); var total = 0.0;
        for i in min(keys.count, values.count) { if !keys.missing(i) && keys.integer(i) == duration { total += values.integer(i); } } return total;
    }
    for i in 128 {
        let id = text_at(eff, i, "Id"); let set = reference(eff, i, "StatSet1"); var axis: Skill1Level[>..] = [];
        if !skill1_levels(idx, i, set, el, sl, axis) { t.check(false, id); return; }
        let sustain = list_at(sets, set, "ImplicitStats"); var base = 0.0;
        for j in sustain.count { if !sustain.missing(j) && sustain.integer(j) == duration { base = 1.0; break; } }
        base += sum(sets, set, "ConstantStats", "ConstantStatsValues");
        var dt: f64[>..] = []; for lv in axis { dt.push(base + sum(sl, lv.stats, "FloatStats", "BaseResolvedValues") + sum(sl, lv.stats, "AdditionalStats", "AdditionalStatsValues")); }
        var m = Skill1Mechanics {}; if !skill1_prepare_mechanics(m, axis, el, sl, costs, dt, err) { t.check(false, err); return; }
        format(stream, id, "\n"); let support = reference(eff, i, "IsSupport") != 0;
        for step in axis.len + 1 { skill1_mechanical_fields(m, support, step) { k, v => format(stream, k, "=", v, "\n"); count++; }; }
    }
    t.equal(count, 2410); t.equal(source::sha256_hex(stream)[..], "ff1a590ce13e7609661f070f02c210b7d7739981b372db6c284905f0ea090476");
}
