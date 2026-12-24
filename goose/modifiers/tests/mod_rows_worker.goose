import std;
import os;
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";
import client_test from "../../tests/client_test";

fn test_explicit_worker_preserves_order_duplicates_and_review(t: Test&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    let dir = t.sandbox();
    let prefix = str("mod-rows-worker|", root, "|3.30.0.9.2|English|template");
    let out, err = capture_at(t, dir, str(prefix, "|7690|0|7690|4153"), 0, "", 60000);
    t.equal(err.len, 0);
    var rows = split(trim(out), '\n'); t.equal(rows.len, 4);
    t.starts_with(rows[0], "[7690,\"MonsterArchnemesisArcaneEnchanted\",");
    t.contains(rows[0], "Multiple granted buffs cannot share one wiki field");
    t.contains(rows[0], "monster_aura_energy_shield");
    t.starts_with(rows[1], "[0,\"Strength1\","); t.contains(rows[1], "Alteration Shard");
    t.equal(rows[2], rows[0]);
    t.starts_with(rows[3], "[4153,\"MapPinnacleBossBonusRarity\",");
    let bad, reason = capture_at(t, dir, str(prefix, "|4154"), 1, "", 60000);
    t.equal(bad.len, 0); t.contains(reason, "Conflicting amounts for monster_dropped_item_rarity_+% in MapEndgameBossBonusRarity");
    let missing, bounds = capture_at(t, dir, str(prefix, "|0|41345"), 1, "", 60000);
    t.equal(missing.len, 0); t.contains(bounds, "Modifier row out of range: 41345");
    let lua, lua_err = capture_at(t, dir, str("mod-rows-worker|", root, "|3.30.0.9.2|English|lua|0"), 0, "", 60000);
    t.equal(lua_err.len, 0); t.starts_with(lua, "[0,\"Strength1\",\"return {");
}

fn test_explicit_worker_rejects_bad_requests_before_data_access(t: Test&) {
    let dir = t.sandbox();
    for suffix in ["template", "template|-1", "template|a", "xml|0"] {
        let out, err = capture_at(t, dir, str("mod-rows-worker|missing|3.30.0.9.2|English|", suffix), 1);
        t.equal(out.len, 0); t.contains(err, if suffix == "xml|0" { "Invalid draft format" } else if suffix == "template" { "Select between 1 and 250" } else { "Invalid modifier row" });
    }
}
