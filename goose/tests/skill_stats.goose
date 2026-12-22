import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn expect(stat: game::Stat, id: u8[:], low: i64, high: i64) {
    if stat.id != id || stat.low != low || stat.high != high { print(stat); abort(id); }
}

fn main() {
    let ids:     u8[8] = [254, 254, 254, 254, 0, 0, 0, 0];
    let amounts: u8[2] = [77, 3];
    let reverse: u8[2] = [90, 241];
    let refs = game::Cells { ids, game::Kind.Ref, 2, 4, 4 };
    let flat = ["flat"];
    let penalty = ["penalty"];
    var pairs: game::Stat[>..] = [];
    let row = StatWindow { pairs, 0 };
    if !row.skill_pairs("FloatStats", refs, game::Cells { amounts, game::Kind.Signed, 2, 1, 4 }, flat) ||
       !row.skill_pairs("AdditionalStats", refs, game::Cells { reverse, game::Kind.Signed, 2, 1, 4 }, penalty) ||
       pairs.len != 2 { abort("null stat slots"); }
    expect(pairs[0], "flat", 3, 3);
    expect(pairs[1], "penalty", -15, -15);
    let partial = game::Cells { amounts, game::Kind.Signed, 1, 1, 4 };
    if row.skill_pairs("FloatStats", refs, partial, flat) { abort("uneven slot counts"); }
    var evidence = StatEvidence {};
    let next = StatWindow { pairs, pairs.len };
    if !next.skill_pairs("FloatStats", refs, game::Cells { amounts, game::Kind.Signed, 2, 1, 4 }, flat, evidence) ||
       !next.skill_pairs("AdditionalStats", refs, partial, flat, evidence) ||
       evidence.gaps.len != 2 || evidence.gaps[1].amounts != 1 || pairs.len != 3 { abort("sparse stat evidence"); }
    expect(pairs[0], "flat", 3, 3);
    expect(pairs[2], "flat", 3, 3);
    let none: game::Stat[:][0] = [];
    var a = [game::Stat { "min", 7, 7 }];
    let local = [a[..], a[..]];
    let inherited = [game::Stat { "min", 1, 1 }, game::Stat { "max", 15, 15 }, game::Stat { "min", 2, 2 }, game::Stat { "max", 20, 20 }];
    let parents = [inherited[..2], inherited[2..]];
    var combined: game::Stat[>..] = [];
    if section_ranges(local, parents, ["min"], combined) != 1 || combined.len != 2 { abort("companion tags"); }
    expect(combined[0], "min", 7, 7);
    expect(combined[1], "max", 15, 20);

    let samples = [game::Stat { "buff", 0, 0 }, game::Stat { "buff", 5, 5 }, game::Stat { "buff", 7, 7 }, game::Stat { "buff", 0, 0 }];
    let middle = [samples[..1], samples[1..2], samples[2..3], samples[3..]];
    var kept: game::Stat[>..] = [];
    if section_ranges(middle, none, [], kept) != 1 { abort("middle-only stat"); }
    expect(kept[0], "buff", 5, 7);

    let base = [game::Stat { "drain", -3, -3 }, game::Stat { "gain", 2, 2 }];
    let extra = [game::Stat { "drain", 3, 3 }, game::Stat { "gain", -2, -2 }, game::Stat { "drain", 9, 9 }, game::Stat { "gain", -2, -2 }];
    let origin = [base[..], base[..], base[..]];
    let inherits = [extra[..2], extra[2..], extra[3..]];
    var endpoint: game::Stat[>..] = [];
    if section_ranges(origin, inherits, [], endpoint) != 1 || endpoint.len != 1 { abort("cancelled stat"); }
    expect(endpoint[0], "drain", 0, -3);

    var book = game::Descriptions {};
    if !book.index_text("parent", "description\n2 low high\n1\n# # \"Deals {0} to {1}\"\ndescription\n1 duration\n1\n# \"Lasts {0}\"", "English") { abort("index parent"); }
    if !book.index_text("child", "include \"parent\"\ndescription\n1 penalty\n1\n# \"{0}% reduced\" negate 1", "English") { abort("index child"); }
    let inputs = [game::Stat { "penalty", -15, -15 }, game::Stat { "duration", 7, 7 }, game::Stat { "low", 1, 1 }, game::Stat { "high", 2, 2 }, game::Stat { "flag", 1, 1 }];
    var end = inputs;
    end[0].low = -10; end[0].high = -10;
    end[3].low = 9; end[3].high = 9;
    let rows = [inputs[..], end[..]];
    var sorted = SkillGroups {};
    skill_groups(book, 1, rows, sorted);
    if sorted.items.len != 4 || sorted.items[0].key != "flag" || sorted.items[1].key != "low__high" || sorted.items[2].key != "duration" || sorted.items[3].key != "penalty" { abort("client group order"); }
    if sorted.items[0].changing || !sorted.items[1].changing || sorted.items[2].changing || !sorted.items[3].changing { abort("compound changes"); }
    var ranges: game::Stat[>..] = [];
    if section_ranges(rows, none, [], ranges) != 5 { abort("stat endpoints"); }
    expect(ranges[0], "penalty", -15, -10);
    var err: u8[>..] = [];
    let lines = gem_stat_line(book, sorted.items[3].entry, ranges, err, false, true);
    if lines != "(15-10)% reduced" { abort(lines); }
    var page = SkillPage {};
    var links = game::Links {};
    let levels = GemLevels { count: 2, visible: 2 };
    page.progression.count = 2;
    if !primary_stats(page, book, 1, links, rows, levels) { abort(page.error); }
    if page.summary != "Deals 1 to (2-9)<br>Lasts 7<br>(15-10)% reduced" { abort(page.summary); }
    if !page.pack() { abort(page.error); }
    if gem_value(page.fields, "gem_stats") != "\nlevel; slot; value; stat_id\nstatic; 1; 1; flag\nstatic; 2; 7; duration\n1; 1; 1; low\n1; 2; 2; high\n1; 3; -15; penalty\n2; 1; 1; low\n2; 2; 9; high\n2; 3; -10; penalty" { abort("stat rows"); }
    if gem_value(page.fields, "gem_level_text") != "\nlevel; text\n1; Deals 1 to 2<br>15% reduced\n2; Deals 1 to 9<br>10% reduced" { abort("level text"); }
}
