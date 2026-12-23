import game from "../game";
import std;
import binary;
import testing from "../../tools/vendor/goose-test/testing";

fn test_language_records(t: Test&) {
    var data: u8[>..] = [];
    binary::write_u32le(data, 2);
    let records = [["French", "Français", "fr", ""], ["Japanese", "日本語", "ja-JP", "jp"]];
    for record, i in records {
        binary::write_u32le(data, i as u32);
        for value in record {
            each_utf8(value) { cp => binary::write_u16le(data, cp as u16); };
            binary::write_u16le(data, 0);
        }
        for n in [0, 1, 0] { binary::write_u32le(data, n as u32); }
    }
    var decoded: u8[>..] = [];
    for i in data.len {
        let short, ok = game::languages(data[..i], decoded);
        t.equal(ok, false);
    }
    let rows, ok = game::languages(data, decoded);
    t.equal(ok, true);
    t.equal(rows.len, 2);
    for row, i in rows {
        for value, j in row.strings { t.equal(value, records[i][j]); }
        t.equal(row.flags.len, 3);
        t.equal(row.flags[0], 0 as u32);
        t.equal(row.flags[1], 1 as u32);
        t.equal(row.flags[2], 0 as u32);
    }
    data[4] = 1;
    let wrong, good = game::languages(data, decoded);
    t.equal(good, false);
    data[4] = 0;
    data.push(0);
    let trailing, valid = game::languages(data, decoded);
    t.equal(valid, false);
}

fn test_gem_requirements_fixture(t: Test&) {
    let cases = split(trim(embed_file("../../tests/fixtures/gem_requirements.tsv")), '\n');
    t.equal(cases.len, 124);
    t.cases(cases.len - 1) { index =>
        let row = cases[index + 1];
        let fields = split(row, '\t');
        t.equal(fields.len, 6);
        if fields.len == 6 {
            let level, a = parse_int(fields[3]);
            let weight, b = parse_int(fields[4]);
            let expected, c = parse_int(fields[5]);
            t.truth(a);
            t.truth(b);
            t.truth(c);
            t.equal(game::requirement(1, level, weight, fields[1] == "support"), expected);
        }
    };
}

fn test_requirement_thresholds(t: Test&) {
    let levels = [2, 3, 8, 18];
    let expected = [0, 9, 18, 35];
    for level, i in levels {
        t.equal(game::requirement(2, level, 100, false), expected[i]);
    }
    t.equal(game::requirement(1, 70, 60, false), 98);
    t.equal(game::requirement(1, 70, 40, true), 48);
    t.equal(game::requirement(1, 2, 100, false), 0);
    t.equal(game::requirement(1, 1, -1, false), -1);
}
