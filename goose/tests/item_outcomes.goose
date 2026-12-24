import knowledge from "../knowledge";
import profiling from "../profiling";
import game from "../game";
import storage from "../storage";
import formats from "../formats";
import gems from "../gems";
import release from "../release";
import source from "../source";
import main from "..";
import fixtures_dat from "./fixtures_dat";
import testing from "../../tools/vendor/goose-test/testing";
import std;
import os;

fn test_group_all_jewels_only_if_both_slots_match_even_for_diamond(t: Test&) {
    let same = [1, -1, 1, -1, 1, -1, 1, -1];
    let last_missing = [1, -1, 1, -1, 1, -1, -1, -1];
    let other_slot = [1, 2, 1, 2, 2, 1, 1, 2];
    t.equal(outcome_pair_groups(same), 1); t.equal(outcome_pair_groups(last_missing), 4);
    t.equal(outcome_pair_groups(other_slot), 4);
}

// A missing or ambiguous jewel-outcome row must not replace the ordinary
// item description. The count survives without a network or cache fixture.
fn test_incomplete_liquid_keeps_description_and_reviews_count(t: Test&) {
    var f = Fake {}; f.fake_init(8); f.fake_row(); f.fake_text(0, 0, "use_liquid_emotion"); f.fake_finish();
    let schema = game::layout("Action:ref|string", 8); let table = game::open_dat(f.data, schema, 8);
    var s = ItemOutcomes {}; s.tables.push(table);
    for i in 6 { s.rows.push(-1); s.counts.push(0); }
    for count in [0, 2] {
        s.counts[5] = count as i32;
        var hold = str(""); var writes = 0;
        item_outcome_fields(s, "", "", "English", table, 0, table, 0, "keep me", hold) { key, value => writes++; };
        t.equal(writes, 0); t.equal(hold, str("Incomplete liquid emotion outcomes: expected one LiquidEmotionOutcomes row, found ", count));
    }
}

// Inputs include conditional physical damage, two-slot fractured outcomes,
// radius text on Time-Lost jewels, plus each of the level-bearing currencies.
fn test_selected_poe2_item_outcomes_match_legacy_fields(t: Test&) {
    var root: u8[>..] = []; let build = "1.0.1.2.2";
    if !env("PYPOE_TEST_POE2_CLIENT", root) || table_build(root, "") != build { t.skip("set the matching pinned PoE 2 client cache"); return; }
    let ids = [
        "Metadata/Items/Currency/CurrencyEssenceLife", "Metadata/Items/Currency/CurrencyLesserEssencePhysical",
        "Metadata/Items/Currency/DistilledEmotion1", "Metadata/Items/Currency/DistilledEmotion10",
        "Metadata/Items/Currency/DistilledEmotionTimeLost1", "Metadata/Items/Currency/EndgameDistilledEmotion3",
        "Metadata/Items/Currency/CurrencyRerollRare2", "Metadata/Items/Currency/AbyssalBenchTicketWeaponLow",
        "Metadata/Items/Currency/ConquerorsReforgeWeaponLow"];
    let keys = ["description", "essence_monster_modifier_ids", "liquid_emotion_mod", "liquid_emotion_tier", "crafting_mod_level_min", "crafting_item_level_max"];
    let empty: const u8[:][] = []; let request = WikiRequest { "item", 2, empty, ids, empty, empty, "", false };
    var filter = item_filter("", "test"); var art = Drafts { [], [] }; var seen = 0; var signature = str("");
    equipment_rows(root, build, "English", request, false, [], false, art, filter, filter) { name, kind, id, body, hold, mapping =>
        t.equal(hold, "", id); t.equal(id, ids[seen]); seen++; signature.append(id);
        for key in keys {
            signature.push('\t'); let prefix = str("|", key, " = ");
            for line in split(body, '\n') { if starts_with(line, prefix) { signature.append(line[prefix.len..]); break; } }
        }
        signature.push('\n');
    };
    t.equal(seen, ids.len);
    t.equal(source::sha256_hex(signature)[..], "699efa7744c0a4b56054c3e9d8e7c329da9d91cdd015fc3d80741b2bc292a16f");
}
