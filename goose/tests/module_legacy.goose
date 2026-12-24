import knowledge from "../knowledge";
import profiling from "../profiling";
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import fixtures_dat from "./fixtures_dat";
import testing from "../../tools/vendor/goose-test/testing";
import std;
import os;

fn test_harvest_tags_are_nested_and_linked_based_on_game_records(t: Test&) {
    var links = HarvestLinks {};
    links.base.insert("Orb", 1); links.base.insert("Ambiguous", 2);
    links.categories.insert("Amulet", true); links.words.insert("Relic", true);
    t.equal(harvest_tags("<size:20>{A <currencyitem>{3x Orb}}", links), "A {{c|currency|3x {{iil|Orb}}}}");
    t.equal(harvest_tags("<white>{Orb} <whiteitem>{Ambiguous}", links), "{{c|white|Orb}} {{c|white|[[Ambiguous]]}}");
    t.equal(harvest_tags("<uniqueitem>{Relic} <rareitem>{Amulet}", links), "{{c|unique|{{iil|Relic}}}} {{c|rare|[[Amulet]]}}");
    t.equal(harvest_tags("plain <<rune>>", links), "plain <<rune>>");
}

fn test_delved_table_does_not_create_stats_for_unidentified_dynamite_amount(t: Test&) {
    var upgrade = Fake {}; upgrade.fake_init(44); upgrade.fake_row();
    upgrade.fake_int(0, 0, 1); upgrade.fake_int(0, 4, 2); upgrade.fake_int(0, 8, 110);
    let links: i64[] = [0]; let values: i64[] = [25, 1];
    fn put_list(at: i64, data: i64[:], refs: bool) {
        upgrade.fake_ref(0, at, data.len); upgrade.fake_ref(0, at + 8, upgrade.payload.len);
        for n in data { put(upgrade.payload, n); if refs { for j in 12 { upgrade.payload.push(0); } } }
    }
    put_list(12, links, true); put_list(28, values, false); upgrade.fake_finish();
    let schema = game::layout("DelveUpgradeTypeKey:int UpgradeLevel:int Cost:int StatsKeys:ref|list|ref|out StatValues:ref|list|int", 8);
    var stat = Fake {}; stat.fake_init(8); stat.fake_row(); stat.fake_text(0, 0, "delve_dynamite_radius_+%"); stat.fake_finish();
    let id = game::layout("Id:ref|string", 8); var blank = Fake {}; blank.fake_init(8); blank.fake_finish(); let empty = game::open_dat(blank.data, id, 8);
    let tables = [empty, empty, game::open_dat(upgrade.data, schema, 8), empty, game::open_dat(stat.data, id, 8), empty, empty, empty, empty];
    var out = Drafts { [], [] }; delve_module(tables[..], out);
    t.equal(out.pages.len, 6); t.equal(out.pages[2].out, "Module:Delve/delve_upgrades");
    t.contains(out.pages[2].body, "cost = 110"); t.contains(out.pages[3].body, "value = 25");
    t.equal(find(out.pages[3].body, "cost"), -1); t.equal(find(out.pages[3].body, "value = 1"), -1);
}

fn test_poe1_quoted_values_and_pack_descriptions(t: Test&) {
    t.equal(first_quote("a\r\n\"b\"\\c", true), "\"a<br>\\\"b\\\"\\\\c\"");
    t.equal(first_quote("a\r\nb"), "\"a\\nb\"");
    t.equal(pack_markup("<White>{top}\n<Red>{A\nB}"), "{{c|white|top}}\n{{c|red|A}}\n{{c|red|B}}");
    t.equal(first_key("return"), "[\"return\"]");
    t.equal(first_key("a\r\nb"), "[\"a\\r\\nb\"]");
}

fn test_pinned_poe1_league_modules_match_retained_outputs(t: Test&) {
    let build = "3.30.0.9.2"; var root = str("");
    if !env("PYPOE_TEST_CLIENT", root) || table_build(root, "") != build { t.skip("set PYPOE_TEST_CLIENT to the matching PoE 1 cache"); }
    let hash = [
        "b56597bc28f9e2b35d8790817efbac99e64737e07ef38fa0307e8a965789708e", "6dd402e1728388a5fcb810e7e63cc361ac966ed7295b913a057a75f9e922cd02", "5159421a4c3b29428d8b4176a750692043858f5272fdc7eeaf19fb449a8e9d8f",
        "a272143fa68e4e17c4b9cf6082b4ad1d77ef2faf16f84b333afdcec8aadd97ef", "debd6ea227b252e987207952e39912022f8e222fff77905ea0b493bee7774b8a",
        "bcc542e3e9abcbdc994d42d4e066de48a5e84e60f53a1a798d489ecab9d7ba1f", "7c8e6267275ad1f2c02bb778af4490c1018cc3d0844ce3417fafdccb77658bc3", "d306df71bf9da355a4abceac1965c28d88e20efe1da5f96edbdef11264f15bbc",
    ];
    var idx = 0;
    for topic in ["packs", "synthesis", "blight"] {
        var out = Drafts { [], [] };
        t.equal(module_drafts(root, build, "English", 1, topic, out), 0);
        for p in out.pages { t.equal(source::sha256_hex(p.body)[..], hash[idx]); idx++; }
    }
    t.equal(idx, hash.len);
}
