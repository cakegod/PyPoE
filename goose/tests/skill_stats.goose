import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn check_stat<T>(t: T&, stat: game::Stat, id: u8[:], low: i64, high: i64, file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(stat.id, id, file, line);
    t.equal(stat.low, low, file, line);
    t.equal(stat.high, high, file, line);
}

fn test_skill_pairs(t: Test&) {
    let ids:     u8[8] = [254, 254, 254, 254, 0, 0, 0, 0];
    let amounts: u8[2] = [77, 3];
    let reverse: u8[2] = [90, 241];
    let refs = game::Cells { ids, game::Kind.Ref, 2, 4, 4 };
    let flat = ["flat"];
    let penalty = ["penalty"];
    var pairs: game::Stat[>..] = [];
    let row = StatWindow { pairs, 0 };
    t.equal(row.skill_pairs("FloatStats", refs, game::Cells { amounts, game::Kind.Signed, 2, 1, 4 }, flat), true);
    t.equal(row.skill_pairs("AdditionalStats", refs, game::Cells { reverse, game::Kind.Signed, 2, 1, 4 }, penalty), true);
    t.equal(pairs.len, 2);
    check_stat(t, pairs[0], "flat", 3, 3);
    check_stat(t, pairs[1], "penalty", -15, -15);
    let partial = game::Cells { amounts, game::Kind.Signed, 1, 1, 4 };
    t.equal(row.skill_pairs("FloatStats", refs, partial, flat), false);
    var evidence = StatEvidence {};
    let next = StatWindow { pairs, pairs.len };
    t.equal(next.skill_pairs("FloatStats", refs, game::Cells { amounts, game::Kind.Signed, 2, 1, 4 }, flat, evidence), true);
    t.equal(next.skill_pairs("AdditionalStats", refs, partial, flat, evidence), true);
    t.equal(evidence.gaps.len, 2);
    t.equal(evidence.gaps[1].amounts, 1);
    t.equal(pairs.len, 3);
    check_stat(t, pairs[0], "flat", 3, 3);
    check_stat(t, pairs[2], "flat", 3, 3);
    let none: game::Stat[:][0] = [];
    var a = [game::Stat { "min", 7, 7 }];
    let local = [a[..], a[..]];
    let inherited = [game::Stat { "min", 1, 1 }, game::Stat { "max", 15, 15 }, game::Stat { "min", 2, 2 }, game::Stat { "max", 20, 20 }];
    let parents = [inherited[..2], inherited[2..]];
    var combined: game::Stat[>..] = [];
    t.equal(section_ranges(local, parents, ["min"], combined), 1);
    t.equal(combined.len, 2);
    check_stat(t, combined[0], "min", 7, 7);
    check_stat(t, combined[1], "max", 15, 20);

    let samples = [game::Stat { "buff", 0, 0 }, game::Stat { "buff", 5, 5 }, game::Stat { "buff", 7, 7 }, game::Stat { "buff", 0, 0 }];
    let middle = [samples[..1], samples[1..2], samples[2..3], samples[3..]];
    var kept: game::Stat[>..] = [];
    t.equal(section_ranges(middle, none, [], kept), 1);
    check_stat(t, kept[0], "buff", 5, 7);

    let base = [game::Stat { "drain", -3, -3 }, game::Stat { "gain", 2, 2 }];
    let extra = [game::Stat { "drain", 3, 3 }, game::Stat { "gain", -2, -2 }, game::Stat { "drain", 9, 9 }, game::Stat { "gain", -2, -2 }];
    let origin = [base[..], base[..], base[..]];
    let inherits = [extra[..2], extra[2..], extra[3..]];
    var endpoint: game::Stat[>..] = [];
    t.equal(section_ranges(origin, inherits, [], endpoint), 1);
    t.equal(endpoint.len, 1);
    check_stat(t, endpoint[0], "drain", 0, -3);
}

fn test_skill_groups(t: Test&) {
    var book = game::Descriptions {};
    if !book.index_text("parent", "description\n2 low high\n1\n# # \"Deals {0} to {1}\"\ndescription\n1 duration\n1\n# \"Lasts {0}\"", "English") { t.fail("index parent"); }
    if !book.index_text("child", "include \"parent\"\ndescription\n1 penalty\n1\n# \"{0}% reduced\" negate 1", "English") { t.fail("index child"); }
    let inputs = [game::Stat { "penalty", -15, -15 }, game::Stat { "duration", 7, 7 }, game::Stat { "low", 1, 1 }, game::Stat { "high", 2, 2 }, game::Stat { "flag", 1, 1 }];
    var end = inputs;
    end[0].low = -10; end[0].high = -10;
    end[3].low = 9; end[3].high = 9;
    let rows = [inputs[..], end[..]];
    var sorted = SkillGroups {};
    skill_groups(book, 1, rows, sorted);
    t.equal(sorted.items.len, 4);
    t.equal(sorted.items[0].key, "flag");
    t.equal(sorted.items[1].key, "low__high");
    t.equal(sorted.items[2].key, "duration");
    t.equal(sorted.items[3].key, "penalty");
    t.equal(sorted.items[0].changing, false);
    t.equal(sorted.items[1].changing, true);
    t.equal(sorted.items[2].changing, false);
    t.equal(sorted.items[3].changing, true);
    let none: game::Stat[:][0] = [];
    var ranges: game::Stat[>..] = [];
    t.equal(section_ranges(rows, none, [], ranges), 5);
    check_stat(t, ranges[0], "penalty", -15, -10);
    var err: u8[>..] = [];
    let lines = gem_stat_line(book, sorted.items[3].entry, ranges, err, false, true);
    t.equal(lines, "(15-10)% reduced");
    var page = SkillPage {};
    var links = game::Links {};
    let levels = GemLevels { count: 2, visible: 2 };
    page.progression.count = 2;
    if !primary_stats(page, book, 1, links, rows, levels) { t.fail(page.error); }
    t.equal(page.summary, "Deals 1 to (2-9)<br>Lasts 7<br>(15-10)% reduced");
    if !page.pack() { t.fail(page.error); }
    t.equal(gem_value(page.fields, "gem_stats"), "\nlevel; slot; value; stat_id\nstatic; 1; 1; flag\nstatic; 2; 7; duration\n1; 1; 1; low\n1; 2; 2; high\n1; 3; -15; penalty\n2; 1; 1; low\n2; 2; 9; high\n2; 3; -10; penalty");
    t.equal(gem_value(page.fields, "gem_level_text"), "\nlevel; text\n1; Deals 1 to 2<br>15% reduced\n2; Deals 1 to 9<br>10% reduced");
}
