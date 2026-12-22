import game from "../game";
import binary;
import std;

// DAT strings end in two zero units; a single embedded zero is data.
// Single-zero language records and length-bounded CSD text share the decoder.
fn check_text(bytes: u8[:], doubled: bool, terminated: bool, s: u8[:], consumed: i64, valid: bool) {
    var pos = 0;
    let out, ok = game::utf16(bytes, pos, doubled, terminated);
    if out != s || pos != consumed || ok != valid { abort("UTF-16 result, cursor or validity changed"); }
}

fn main() {
    check_text("A\x00\x00\x00B\x00\x00\x00\x00\x00!", true, true, "A\x00B", 8, true);
    check_text("A\x00\x00\x00B\x00", false, true, "A", 4, true);
    check_text("A\x00\x00\x00", true, true, "A\x00", 4, false);
    check_text("A\x00B", false, false, "A", 2, false);
    check_text("\x3c\xd8\x39\xdf", false, false, "🌹", 4, true);
    check_text("\x00\xdc", false, false, "", 0, false);
    check_text("\x00\xd8", true, true, "", 0, false);
    check_text("\x00\xd8A\x00", true, true, "", 0, false);
    let scalars = game::layout("A:byte B:ubyte C:short D:ushort E:int F:uint G:float H:bool", 8);
    var sample_bytes: u8[>..] = [];
    binary::write_u32le(sample_bytes, 1);
    for i in 14 { sample_bytes.push(255); }
    binary::write_u32le(sample_bytes, 0x3fc00000);
    sample_bytes.push(1);
    for i in 8 { sample_bytes.push(0xbb); }
    let data_row = game::open_dat(sample_bytes, scalars, 8);
    for expected, i in [-1, 255, -1, 65535, -1, 4294967295] {
        let cell = data_row.cells(0, scalars[i]);
        if cell.integer(0) != expected || cell.missing(0) != (i == 5) { abort("integer width or sentinel"); }
    }
    let f = data_row.cells(0, scalars[6]);
    let flag = data_row.cells(0, scalars[7]);
    let value, number_ok = f.number(0);
    if !number_ok || value != 1.5 || flag.integer(0) != 1 { abort("float or flag"); }
    let raw = embed_file("../../tests/fixtures/minimal_data/Data/ItemClasses.datc64");
    let layout = game::schema(1, "", "ItemClasses");
    let table = game::open_dat(raw, layout, 8);
    if table.count != 105 || table.width != 153 { abort("PoE 1 row layout"); }
    let id = table.column("Id");
    let name = table.column("Name");
    let achievements = table.column("IdentifyAchievements");
    var ids = game::RowIndex {};
    if !ids.build(table, id) || ids.count() != table.count { abort("ItemClasses Id index"); }
    for i in table.count {
        let text, ok = table.text(i, id);
        if !ok || text.len == 0 || ids.lookup(text) != i { abort("missing Id"); }
        if i == 0 && text != "LifeFlask" { abort("first Id"); }
        if i == 104 && text != "VisualBowArrow" { abort("last Id"); }
        let label, valid = table.text(i, name);
        if !valid || (i == 0 && label != "Life Flasks") || (i == 104 && label.len != 0) { abort("name"); }
        for col in layout { if !table.valid(i, col) { abort("invalid cell"); } }
    }
    let list, ok = table.list(25, achievements);
    if !ok || list.count != 1 || list.integer(0) != 9539 { abort("foreign key list"); }
    if game::open_dat(raw[..3], layout, 8).width != 0 || game::open_dat(raw[..100], layout, 8).width != 0 { abort("accepted truncation"); }
    for word in [4, 8] {
        let columns = game::layout("Label:ref|string Values:ref|list|int Other:ref|out", word);
        var data: u8[>..] = [];
        binary::write_u32le(data, 1);
        for value in [8, 2, 18, 0, 0] {
            if word == 4 { binary::write_u32le(data, value as u32); }
            else { binary::write_u64le(data, value as u64); }
        }
        for i in 8 { data.push(0xbb); }
        for unit in [0x5217, 0xd83c, 0xdf39, 0, 0] { binary::write_u16le(data, unit as u16); }
        binary::write_i32le(data, -10);
        binary::write_i32le(data, -16843010);
        let sample = game::open_dat(data, columns, word);
        let label, good = sample.text(0, columns[0]);
        if !good || label != "列🌹" { abort("UTF-16 surrogate pair"); }
        let values, found = sample.list(0, columns[1]);
        if !found || values.integer(0) != -10 || !values.missing(1) { abort("list or null decoding"); }
        let short = game::open_dat(data[..data.len - 1], columns, word);
        if short.valid(0, columns[1]) { abort("truncated list"); }
        data[4] = 7;
        if sample.valid(0, columns[0]) { abort("separator pointer"); }
        data[4] = 8;
        data[4 + word * 5 + 8 + 4] = 0;
        data[4 + word * 5 + 8 + 5] = 0;
        if sample.valid(0, columns[0]) { abort("unpaired surrogate"); }
        for i in word { data[4 + i] = 255; data[4 + word + i] = 255; }
        if sample.valid(0, columns[0]) || sample.valid(0, columns[1]) { abort("unbounded count or offset"); }
    }
    for patch in ["", "1.0.0.1", "1.0.0.2.8", "1.0.0.5.2"] {
        let fields = game::schema(2, patch, "BaseItemTypes");
        if fields.len == 0 || fields[4].name != "Name" || fields[4].offset != 32 { abort("PoE 2 schema"); }
    }
    print("Validated 105 ItemClasses records, DAT32/64 pointers and UTF-16");
}
