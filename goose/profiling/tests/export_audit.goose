import profiling from "..";
import game from "../../game";
import fixtures_dat from "../../tests/fixtures_dat";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_exact_units(t: Test&) {
    t.truth(profiling::matches_number("12.0", 12000, 1000));
    t.truth(profiling::matches_number("-0.05", -5, 100));
    t.is_false(profiling::matches_number("12.001", 12000, 1000));
    t.is_false(profiling::matches_number("12000", 12000, 1000));
    for bad in ["", "-", ".5", "1.", "0x1", "1.2.3", "999999999999999999999"] {
        t.is_false(profiling::matches_number(bad, 1, 1));
    }
}

fn test_source_cells(t: Test&) {
    var f = Fake {}; f.fake_init(4); f.fake_row(); f.fake_int(0, 0, 700); f.fake_finish();
    let cols = game::layout("Speed:int", 8); let table = game::open_dat(f.data, cols, 8);
    t.truth(profiling::matches_cell("1.43", table, 0, cols[0], 0, -1));
    t.is_false(profiling::matches_cell("1.42", table, 0, cols[0], 0, -1));
    t.is_false(profiling::matches_cell("0", table, 1, cols[0], 0, 1));
    t.is_false(profiling::matches_cell("0", table, 0, cols[0], 1, 1));
}

fn test_buff_slot(t: Test&) {
    var f = Fake {}; f.fake_init(32); f.fake_row();
    f.fake_ref(0, 0, 1); f.fake_ref(0, 8, 8);
    f.fake_ref(0, 16, 1); f.fake_ref(0, 24, 8);
    for i in 16 { f.payload.push(0); }
    f.fake_finish();
    let cols = game::layout("Stats:ref|list|ref|out PassiveSkillBuffs:ref|list|ref|out", 8);
    let p = game::open_dat(f.data, cols, 8);
    let bc = game::layout("Buff_StatValues:ref|list|int Other:ref|list|ref|out", 8);
    let b = game::open_dat(f.data, bc, 8);
    let owner, index = profiling::buff_slot(p, b, 0, 1);
    t.equal(owner, 0); t.equal(index, 0);
    let missing, unused = profiling::buff_slot(p, b, 0, 2);
    t.equal(missing, -1);
}

fn test_level_values(t: Test&) {
    var f = Fake {}; f.fake_init(16); f.fake_row();
    f.fake_ref(0, 0, 2); f.fake_ref(0, 8, 8);
    for i in [3, 5] { f.payload.push(i as u8); for j in 3 { f.payload.push(0); } }
    f.fake_finish();
    let cols = game::layout("CostAmounts:ref|list|int", 8);
    let table = game::open_dat(f.data, cols, 8);
    let cells, ok = table.list(0, cols[0]); t.truth(ok);
    t.truth(profiling::level_numbers("3,5", cells, 1, 0));
    for bad in ["5,3", "3", "3,5,0"] { t.is_false(profiling::level_numbers(bad, cells, 1, 0)); }
    t.truth(profiling::level_numbers("100.03,100.05", cells, 100, 10000));
}

fn test_reverse_slots(t: Test&) {
    var f = profiling::DraftFields {};
    t.truth(f.parse_fields("{{Mod\n|stat1_id = damage\n|stat1_min = 1\n|stat1_max = 4\n|stat2_id = other\n}}"));
    t.equal(profiling::identity_status(f, 1, "damage"), "matched");
    t.equal(profiling::identity_status(f, 2, "damage"), "wrong_stat");
    t.equal(profiling::identity_status(f, 3, "damage"), "missing_stat");
    t.equal(profiling::amount_status(f, 1, "_min", 1), "present");
    t.equal(profiling::amount_status(f, 2, "_max", 0), "omitted_zero");
    t.equal(profiling::amount_status(f, 2, "_value", -5), "missing_value");
    t.truth(profiling::excluded_passive("[DNT] Test"));
    t.truth(profiling::excluded_passive(""));
    t.is_false(profiling::excluded_passive("Primal Bounty"));
}

fn test_alternate_range(t: Test&) {
    var f = Fake {}; f.fake_init(24); f.fake_row();
    f.fake_ref(0, 0, 1); f.fake_ref(0, 8, 8);
    for i in 16 { f.payload.push(0); }
    f.fake_int(0, 16, 2); f.fake_int(0, 20, 4); f.fake_finish();
    var s = Fake {}; s.fake_init(9); s.fake_row(); s.fake_text(0, 0, "damage"); s.data[12] = 1; s.fake_finish();
    let links = game::layout("Stats:ref|list|ref|out Stat1Min:int Stat1Max:int", 8);
    let names = game::layout("Id:ref|string IsPublic:bool", 8);
    let tables = [game::open_dat(f.data, links, 8), game::open_dat(s.data, names, 8)];
    var draft = profiling::DraftFields {};
    t.truth(draft.parse_fields("{{Passive skill\n|stat1_id = damage\n|stat1_min = 2\n}}"));
    var counts = profiling::StatCoverage {};
    counts.check_slots("alternate", tables, 0, "test", draft);
    t.equal(counts.matched, 1); t.equal(counts.present, 1); t.equal(counts.gaps, 1);
    t.equal(counts.no_text, 1);
    t.is_false(profiling::excluded_alternate("kalguur_notable1"));
    t.truth(profiling::excluded_alternate("vaal_test"));
}

fn test_primary_rule(t: Test&) {
    var book = game::Descriptions {};
    t.truth(book.index_text("x", "description\n1 damage\n1\n# \"Damage\"\nno_description hidden", "English"));
    let values = [game::Stat { "damage", 1, 1 }];
    t.equal(profiling::rule_status(book, 0, "damage", values), "matching_rule");
    t.equal(profiling::rule_status(book, 0, "hidden", values), "suppressed");
    t.equal(profiling::rule_status(book, 0, "other", values), "no_rule");
    t.equal(profiling::rule_status(book, -1, "hidden", values), "unchecked");
}

fn test_numbered_properties(t: Test&) {
    var f = profiling::DraftFields {};
    t.truth(f.parse_fields("{{Item\n|level1    = 11\n|level1_cost_amounts = 0,7\n|level1_stat1_id = damage\n|level1_stat_text = Burns\n}}"));
    var cells: profiling::LevelProperty[>..] = [];
    t.truth(f.level_properties(cells));
    t.equal(cells.len, 1);
    t.equal(cells[0].level, 11);
    t.equal(cells[0].key, "cost_amounts");
    t.equal(cells[0].value, "0,7");
    var broken = profiling::DraftFields {};
    t.truth(broken.parse_fields("{{Item\n|level1_cost_amounts = 12\n}}"));
    t.is_false(broken.level_properties(cells));
}

fn test_blank_rule_reasons(t: Test&) {
    var book = game::Descriptions {};
    t.truth(book.index_text("x", "description\n1 count\n2\n1 \"\"\n2 \"Pair\"", "English"));
    let one = [game::Stat { "count", 1, 1 }];
    let two = [game::Stat { "count", 2, 2 }];
    let three = [game::Stat { "count", 3, 3 }];
    t.equal(profiling::rule_status(book, 0, "count", one), "empty_template");
    t.equal(profiling::rule_status(book, 0, "count", two), "matching_rule");
    t.equal(profiling::rule_status(book, 0, "count", three), "unmatched_conditions");
}

fn test_failed_rule_inputs(t: Test&) {
    var book = game::Descriptions {};
    t.truth(book.index_text("x", "description\n2 count rarity\n1\n1|3 2 \"Pair\"", "English"));
    let inputs = [game::Stat { "rarity", 2, 2 }];
    var details: u8[>..] = [];
    t.equal(profiling::rule_status(book, 0, "rarity", inputs, details), "unmatched_conditions");
    t.equal(details, "count=missing:1..3");
}

fn test_partial_description(t: Test&) {
    var book = game::Descriptions {}; var links = game::Links {};
    t.truth(book.index_text("x", "description\n1 damage\n1\n# \"{0} damage\"", "English"));
    let inputs = [game::Stat { "damage", 5, 5 }];
    var details: u8[>..] = [];
    t.equal(profiling::rule_status(book, 0, "damage", inputs, details, links, "Armour<br>5 damage"), "matching_rule");
    t.equal(profiling::rule_status(book, 0, "damage", inputs, details, links, "Armour<br>15 damage"), "line_not_found");
    t.equal(details, "5 damage");
}

fn test_visible_description(t: Test&) {
    t.truth(profiling::has_description_line("[[Fire Rune]]", "<<ExpedRuneFire>> [[Fire Rune]]"));
    t.is_false(profiling::has_description_line("[[Cold Rune]]", "<<ExpedRuneFire>> [[Fire Rune]]"));
    let tooltip = "<span class=\"tooltip\" title=\"Hidden\">Visible</span>";
    t.truth(profiling::has_description_line(tooltip, "Visible"));
    t.is_false(profiling::has_description_line(tooltip, "Hidden"));
    t.truth(profiling::has_description_line("a{{!}}b", "a|b"));
}

fn test_gem_calculations(t: Test&) {
    t.equal(profiling::attribute_need(0, 100), 0);
    t.equal(profiling::attribute_need(3, 100), 9);
    t.equal(profiling::attribute_need(8, 100), 18);
    t.equal(profiling::attribute_need(3, 50), 0);
    t.equal(profiling::attribute_need(10, 50), 13);
}

fn test_reverse_gem(t: Test&) {
    var f = profiling::DraftFields {};
    t.truth(f.parse_fields("{{Item\n|static_stat1_id = fixed\n|static_stat1_value = 10\n|level1 = 11\n|level1_stat1_id = hit\n|level1_stat1_value = 4\n|quality_type1_stat1_id = hit\n|quality_type1_stat1_value = 200\n}}"));
    var slots: profiling::LevelProperty[>..] = [];
    t.truth(f.gem_slots(slots));
    t.equal(profiling::slot_result(slots, 11, "fixed", 10), "matched");
    t.equal(profiling::slot_result(slots, 11, "hit", 4), "matched");
    t.equal(profiling::slot_result(slots, 1, "hit", 4), "missing");
    t.equal(profiling::slot_result(slots, -1, "hit", 200), "matched");
    t.equal(profiling::slot_result(slots, -1, "hit", 4), "wrong");
}

fn test_missing_gem_amount(t: Test&) {
    var f = profiling::DraftFields {};
    t.truth(f.parse_fields("{{Item\n|static_stat1_id = fixed\n}}"));
    var slots: profiling::LevelProperty[>..] = [];
    t.truth(f.gem_slots(slots));
    t.equal(profiling::slot_result(slots, 1, "fixed", 10), "missing");
}
