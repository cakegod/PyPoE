import game from "../game";
import std;
import binary;
fn main() {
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
        if ok { abort("accepted truncated language record"); }
    }
    let rows, ok = game::languages(data, decoded);
    if !ok || rows.len != 2 { abort("inline languages"); }
    for row, i in rows {
        for value, j in row.strings { if value != records[i][j] { abort("inline language text"); } }
        if row.flags != [0 as u32, 1, 0] { abort("inline language values"); }
    }
    data[4] = 1;
    let wrong, good = game::languages(data, decoded);
    if good { abort("accepted invalid language ID"); }
    data[4] = 0;
    data.push(0);
    let trailing, valid = game::languages(data, decoded);
    if valid { abort("accepted trailing byte"); }
    let cases = split(trim(embed_file("../../tests/fixtures/gem_requirements.tsv")), '\n');
    if cases.len != 124 { abort("incomplete gem requirements"); }
    for row in cases[1..] {
        let fields = split(row, '\t');
        if fields.len != 6 { abort("invalid requirement row"); }
        let level, a = parse_int(fields[3]);
        let weight, b = parse_int(fields[4]);
        let expected, c = parse_int(fields[5]);
        if !a || !b || !c || game::requirement(1, level, weight, fields[1] == "support") != expected { abort(row); }
    }
    for level, i in [2, 3, 8, 18] {
        let expected = [0, 9, 18, 35];
        if game::requirement(2, level, 100, false) != expected[i] { abort("PoE 2 threshold"); }
    }
    if game::requirement(1, 70, 60, false) != 98 || game::requirement(1, 70, 40, true) != 48 || game::requirement(1, 2, 100, false) != 0 || game::requirement(1, 1, -1, false) != -1 { abort("PoE 1 gem requirements"); }
}
