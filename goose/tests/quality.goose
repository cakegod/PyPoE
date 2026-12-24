import std;
import storage from "../storage";
import game from "../game";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn check_text<T>(t: T&, actual: u8[:], wanted: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, wanted, file, line);
}

fn test_quality_lines(t: Test&) {
    var book = game::Descriptions {};
    let text = "description\n1 damage\n2\n1|# gem_quality \"{0}% more Damage per Charge\"\n0 \"No bonus\"\ndescription\n1 save\n1\n# \"{0}% chance to not remove Charges\"\ndescription\n2 recovery duration\n1\n# # \"Recovers {0}% over {1} seconds\"\ndescription\n1 small\n2\n1 gem_quality \"One\"\n# \"{0} seconds\"";
    if !book.index_text("root", text, "English") { t.fail("quality dictionary"); }
    var page = SkillPage {};
    var lines = SkillLines {};
    let charge = [game::Stat { "damage", 0, 1000 }, game::Stat { "save", 0, 1000 }];
    quality_lines(page, book, 0, charge, [], lines);
    check_text(t, lines.joined(), "(1-20)% more Damage per Charge<br>(1-20)% chance to not remove Charges");
    var alternate = SkillLines {}; quality_lines(page, book, 0, charge, [], alternate, false);
    check_text(t, alternate.joined(), "(0-20)% more Damage per Charge<br>(0-20)% chance to not remove Charges");
    let base = [game::Stat { "duration", 4, 4 }, game::Stat { "recovery", 300, 300 }];
    var more = SkillLines {};
    quality_lines(page, book, 0, [game::Stat { "recovery", 0, 1500 }], base, more);
    check_text(t, more.joined(), "Recovers (1.5-30)% over 4 seconds");
    var tiny = SkillLines {};
    quality_lines(page, book, 0, [game::Stat { "small", 0, 1 }], [], tiny);
    check_text(t, tiny.joined(), "(0.001-0.02) seconds");
    if !book.index_text("time", "description\n1 delay\n1\n# gem_quality \"{0} seconds\" milliseconds_to_seconds_2dp_if_required 1", "English") { t.fail("time"); }
    if !book.index_text("radius", "description\n1 radius\n1\n# gem_quality \"{0} metres\" locations_to_metres_1dp_if_required 1", "English") { t.fail("metres"); }
    var metres = SkillLines {};
    quality_lines(page, book, 2, [game::Stat { "radius", 0, 200 }], [], metres);
    check_text(t, metres.joined(), "(0.02-0.4) metres");
    var negative = SkillLines {};
    quality_lines(page, book, 1, [game::Stat { "delay", 0, -5000 }], [], negative);
    check_text(t, negative.joined(), "-(0.005-0.1) seconds");
}

fn test_quality_fallbacks(t: Test&) {
    let husks = [game::Stat { "base_number_of_husks_allowed", 0, 100 }];
    let radius = [game::Stat { "active_skill_base_area_of_effect_radius", 0, 200 }];
    let duration = [game::Stat { "base_skill_effect_duration", 0, 100000 }];
    check_text(t, quality_fallback("RaiseHuskPlayer", husks, "English"), "+(0.1-2) to maximum number of Husks");
    check_text(t, quality_fallback("ChayulaCloneBodySwapPlayer", radius, "English"), "+(0.02-0.4) metres to Explosion radius");
    check_text(t, quality_fallback("TriggeredSandDiskBloodGroundPlayer", duration, "English"), "+(0.1-2) seconds to Blood Ground duration");
    check_text(t, quality_fallback("RaiseHuskPlayer", husks, "French"), "");
    check_text(t, quality_fallback("Other", husks, "English"), "");
    check_text(t, quality_fallback("RaiseHuskPlayer", [husks[0], radius[0]], "English"), "");
}

fn test_quality_fields(t: Test&) {
    let husks = [game::Stat { "base_number_of_husks_allowed", 0, 100 }];
    let radius = [game::Stat { "active_skill_base_area_of_effect_radius", 0, 200 }];
    let duration = [game::Stat { "base_skill_effect_duration", 0, 100000 }];
    var page = SkillPage {};
    let values = [husks[0], radius[0], duration[0], game::Stat { "extra", 0, -750 }];
    append_quality(page, values);
    if !page.pack() { t.fail(page.error); }
    check_text(t, gem_value(page.fields, "quality_type1_breakpoints"), "1.3333333333333333,5.0,10.0");
    check_text(t, gem_value(page.fields, "gem_quality_stats"), "\nquality_type; slot; value; stat_id\n1; 1; 100; base_number_of_husks_allowed\n1; 2; 200; active_skill_base_area_of_effect_radius\n1; 3; 100000; base_skill_effect_duration\n1; 4; -750; extra");
    var book = game::Descriptions {};
    if !book.index_text("root", "description\n1 damage\n2\n1|# gem_quality \"{0}% more Damage per Charge\"\n0 \"No bonus\"\ndescription\n1 save\n1\n# \"{0}% chance to not remove Charges\"\ndescription\n2 recovery duration\n1\n# # \"Recovers {0}% over {1} seconds\"\ndescription\n1 small\n2\n1 gem_quality \"One\"\n# \"{0} seconds\"", "English") { t.fail("quality dictionary"); }
    if !book.index_text("time", "description\n1 delay\n1\n# gem_quality \"{0} seconds\" milliseconds_to_seconds_2dp_if_required 1", "English") { t.fail("time"); }
    var dummy = GemData { "", "", "English" };
    var index = SkillIndex {};
    let client = skill_data(dummy, index);
    if !book.index_text("custom", "description\n1 base_number_of_husks_allowed\n1\n# gem_quality \"Official bonus\"", "English") { t.fail("client bonus"); }
    var official = SkillLines {};
    bonus_lines(page, client, 0, 2, book, husks, [], true, official);
    check_text(t, official.joined(), "Official bonus");
    let names = ["bonus", "other"];
    let dup:     u8[2] = [0, 0];
    let refs:    u8[2] = [0, 1];
    let raw:     u8[2] = [10, 0];
    let missing: u8[4] = [254, 254, 254, 254];
    let ids = game::Cells { refs, game::Kind.Ref, 2, 1, 1 };
    let both = game::Cells { dup, game::Kind.Ref, 2, 1, 1 };
    let absent = game::Cells { missing, game::Kind.Ref, 1, 4, 4 };
    let numbers = game::Cells { raw, game::Kind.Signed, 2, 1, 1 };
    let one = game::Cells { raw, game::Kind.Signed, 1, 1, 1 };
    var out: game::Stat[>..] = [];
    let single = game::Cells { refs, game::Kind.Ref, 1, 1, 1 };
    let null_amount = game::Cells { missing, game::Kind.Signed, 1, 4, 4 };
    check_text(t, quality_pairs(single, numbers, names, out), "IDs and values have different lengths: 1, 2");
    check_text(t, quality_pairs(single, null_amount, names, out), "expected integer amount for bonus at slot 0");
    check_text(t, quality_pairs(ids, one, names, out), "IDs and values have different lengths: 2, 1");
    check_text(t, quality_pairs(absent, one, names, out), "missing or duplicate stat ID at slot 0: None");
    check_text(t, quality_pairs(both, numbers, names, out), "missing or duplicate stat ID at slot 1: 'bonus'");
    t.equal(out.len, 0);
    check_text(t, quality_pairs(ids, numbers, names, out), "");
    t.equal(out.len, 1);
    t.equal(out[0].high, 10);
    check_text(t, quality_pairs(ids, numbers, names, out), "ambiguous quality stat 'bonus'");
    t.equal(out.len, 1);
}
