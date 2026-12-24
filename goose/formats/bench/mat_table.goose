// Run from the checkout with tools/goose build goose/formats/bench/mat_table.goose
// Synthetic section counts match the pinned 1.0.0.4.3 material-table audit.
import std;
import binary;
import formats from "..";

fn material_fixture() -> u8[>..] {
    let pairs = 355758; let spans = 120114; let words = 2218596;
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u32le(raw, pairs as u32);
    for i in pairs * 2 { binary::write_u64le(raw, i as u64); }
    binary::write_u32le(raw, spans as u32);
    for i in spans {
        let start = i * words / spans;
        let end = (i + 1) * words / spans;
        binary::write_u64le(raw, i as u64);
        binary::write_u32le(raw, start as u32);
        binary::write_u16le(raw, (end - start) as u16);
    }
    binary::write_u32le(raw, words as u32);
    for i in words { binary::write_u16le(raw, i as! u16); }
    return raw;
}

fn main() {
    let raw = material_fixture();
    var times: i64[>..] = [];
    for i in 7 {
        let start = clock_ns();
        let table = formats::MatTable {};
        if !formats::parse_mat_table(raw, table) { abort(table.error); }
        times.push(clock_ns() - start);
        if table.records.len != 475872 || table.words.len != 2218596 { abort("Wrong fixture totals"); }
        let last = table.records[table.records.len - 1];
        if last.start + (last.count as u64) != (table.words.len as u64) || table.words[table.words.len - 1] != ((table.words.len - 1) as! u16) { abort("Wrong fixture contents"); }
    }
    sort(times) { a, b => a < b };
    print("mat_table\t1\t", times[3] / 1000000.0, " ms\t475872 records, 2218596 words");
}
