import game from "../game";
import binary;
import std;
import testing;
import .dat_helpers;

fn utf16(t: Test&) {
    check_text(t, "A\x00\x00\x00B\x00\x00\x00\x00\x00!", true, true, "A\x00B", 8, true);
    check_text(t, "A\x00\x00\x00B\x00", false, true, "A", 4, true);
    check_text(t, "A\x00\x00\x00", true, true, "A\x00", 4, false);
    check_text(t, "A\x00B", false, false, "A", 2, false);
    check_text(t, "\x3c\xd8\x39\xdf", false, false, "🌹", 4, true);
    check_text(t, "\x00\xdc", false, false, "", 0, false);
    check_text(t, "\x00\xd8", true, true, "", 0, false);
    check_text(t, "\x00\xd8A\x00", true, true, "", 0, false);
}

fn utf16_ascii_boundary(t: Test&) {
    // Exercise every lane of a four-unit block, including unaligned DAT offsets.
    for i in 8 {
        var raw:    u8[>..] = [255];
        var prefix: u8[>..] = [];
        for j in i {
            binary::write_u16le(raw, 'A' + (j as u16));
            prefix.push('A' + (j as u8));
        }
        raw.append("\x00\x00Z\x00\x80\x00\x3c\xd8\x39\xdf\x00\x00\x00\x00extra");
        var pos = 1;
        let text, ok = game::utf16(raw, pos, true);
        t.check(ok);
        t.equal(text, str(prefix, "\x00Z\xc2\x80🌹"));
        t.equal(pos, 13 + i * 2);
        check_text(t, raw[1..], false, true, prefix, 2 * i + 2, true);
    }
}

fn scalar_layout(t: Test&) {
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
        t.equal(cell.integer(0), expected);
        t.equal(cell.missing(0), i == 5);
    }
    let f = data_row.cells(0, scalars[6]);
    let flag = data_row.cells(0, scalars[7]);
    let value, number_ok = f.number(0);
    t.check(number_ok);
    t.equal(value, 1.5);
    t.equal(flag.integer(0), 1);
}

fn minimal_itemclasses(t: Test&) {
    let raw = embed_file("../../tests/fixtures/minimal_data/Data/ItemClasses.datc64");
    let layout = game::schema(1, "", "ItemClasses");
    let table = game::open_dat(raw, layout, 8);
    t.equal(table.count, 105);
    t.equal(table.width, 153);
    let id = table.column("Id");
    let name = table.column("Name");
    let achievements = table.column("IdentifyAchievements");
    var ids = game::RowIndex {};
    t.check(ids.build(table, id));
    t.equal(ids.count(), table.count);
    for i in table.count {
        let text, ok = table.text(i, id);
        t.check(ok);
        t.nonempty(text);
        t.equal(ids.lookup(text), i);
        if i == 0 { t.equal(text, "LifeFlask"); }
        if i == 104 { t.equal(text, "VisualBowArrow"); }
        let label, valid = table.text(i, name);
        t.check(valid);
        if i == 0 { t.equal(label, "Life Flasks"); }
        if i == 104 { t.equal(label.len, 0); }
        for col in layout { t.check(table.valid(i, col)); }
    }
    let list, ok = table.list(25, achievements);
    t.check(ok);
    t.equal(list.count, 1);
    t.equal(list.integer(0), 9539);
    t.equal(game::open_dat(raw[..3], layout, 8).width, 0);
    t.equal(game::open_dat(raw[..100], layout, 8).width, 0);
}

fn pointer_layouts(t: Test&) {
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
        t.check(good);
        t.equal(label, "列🌹");
        let values, found = sample.list(0, columns[1]);
        t.check(found);
        t.equal(values.integer(0), -10);
        t.check(values.missing(1));
        let short = game::open_dat(data[..data.len - 1], columns, word);
        t.check(!short.valid(0, columns[1]));
        data[4] = 7;
        t.check(!sample.valid(0, columns[0]));
        data[4] = 8;
        data[4 + word * 5 + 8 + 4] = 0;
        data[4 + word * 5 + 8 + 5] = 0;
        t.check(!sample.valid(0, columns[0]));
        for i in word { data[4 + i] = 255; data[4 + word + i] = 255; }
        t.check(!sample.valid(0, columns[0]));
        t.check(!sample.valid(0, columns[1]));
    }
}

fn patch_schemas(t: Test&) {
    for patch in ["", "1.0.0.1", "1.0.0.2.8", "1.0.0.5.2"] {
        let fields = game::schema(2, patch, "BaseItemTypes");
        t.nonempty(fields);
        t.equal(fields[4].name, "Name");
        t.equal(fields[4].offset, 32);
    }
}
