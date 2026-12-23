import profiling from "../profiling";
import game from "../game";
import fixtures_dat from "./fixtures_dat";
import binary;
import testing from "../../tools/vendor/goose-test/testing";

fn test_reference_profile(t: Test&) {
    let fields = game::layout("Keys:ref|list|ref|out", 4);
    var data: u8[>..] = [];
    for n in [3, 5, 8, 0, 0, 1, 9999] { binary::write_u32le(data, n as u32); }
    data.push_n(0xbb, 8);
    for n in [0, 1, 1, 2, 0xfefefefe] {
        binary::write_u32le(data, n as u32);
        binary::write_u32le(data, data.len as u32);
    }
    let table = game::open_dat(data, fields, 4);
    var g = profiling::Graph {};
    g.table(3);
    g.table(2);
    g.relation(0, 1, 0);
    let p = profiling::profile(table, fields[0], 2, 0, null, g);
    t.equal(g.edges.len, 3);
    t.equal(g.edges[2].dst, 4);
    t.equal(g.edges[2].element, 2);
    t.truth(g.valid());
    t.equal(p.values, 4);
    t.equal(p.nulls, 1);
    t.equal(p.distinct, 3);
    t.equal(p.empty_lists, 1);
    t.equal(p.malformed, 1);
    t.equal(p.checked, 4);
    t.equal(p.invalid, 1);
    t.equal(p.first_invalid, 0);
    t.equal(p.first_element, 3);
    t.equal(p.first_value, 2);
    let absent = profiling::profile(table, fields[0], -1);
    t.equal(absent.checked, 0);
    t.equal(absent.invalid, 0);
    t.equal(profiling::profile(table, fields[0], 0).invalid, 4);
}

fn test_scalar_profile(t: Test&) {
    let fields = game::layout("Text:ref|string Index:ref|generic", 8);
    var fake = Fake {};
    fake.fake_init(16);
    for i in 4 {
        fake.fake_row();
        if i < 3 { fake.fake_text(i, 0, if i == 2 { "" } else { "🌹" }); }
        fake.fake_ref(i, 8, i);
    }
    fake.fake_finish();
    let table = game::open_dat(fake.data, fields, 8);
    let text = profiling::profile(table, fields[0], -1);
    t.equal(text.distinct, 2);
    t.equal(text.malformed, 1);
    t.equal(text.nulls, 0);
    let index = profiling::profile(table, fields[1], 3);
    t.equal(index.checked, 4);
    t.equal(index.first_invalid, 3);
    t.equal(index.invalid, 1);
}

fn test_named_and_offset_profile(t: Test&) {
    let fields = game::layout("Label:ref|string Number:int", 8);
    var f = Fake {};
    f.fake_init(12);
    for i in 3 {
        f.fake_row();
        f.fake_text(i, 0, if i == 2 { "" } else { "🌹" });
        f.fake_int(i, 8, i + 1);
    }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    var keys = game::RowIndex {};
    keys.names.insert("🌹", 0);
    keys.numbers.insert(2, 0);
    var g = profiling::Graph {};
    g.table(3);
    g.relation(0, 0, 0);
    let text = profiling::profile(table, fields[0], 1, 0, keys, g);
    t.equal(g.edges.len, 2);
    t.equal(g.edges[1].dst, 0);
    t.equal(text.checked, 3);
    t.equal(text.invalid, 1);
    t.equal(text.first_invalid, 2);
    t.equal(text.peak, 2);
    t.equal(text.blank, 1);
    let numbers = profiling::profile(table, fields[1], 1, 0, keys);
    t.equal(numbers.invalid, 2);
    t.equal(numbers.low, 1);
    t.equal(numbers.high, 3);
    g.relation(0, 0, 1);
    t.equal(profiling::profile(table, fields[1], 3, 1, null, g).invalid, 0);
    t.equal(g.edges.len, 5);
    t.equal(g.edges[4].dst, 2);
    t.equal(profiling::profile(table, fields[1], 2, 2).first_invalid, 0);
    t.equal(profiling::profile(table, fields[1], 2, -1).invalid, 3);
}

fn test_uncatalogued_shape(t: Test&) {
    var data: u8[>..] = [];
    binary::write_u32le(data, 2);
    data.push_n(0, 6);
    data.push_n(0xbb, 8);
    let rows, width = profiling::shape(data);
    t.equal(rows, 2);
    t.equal(width, 3);
    data[0] = 4;
    let bad, stride = profiling::shape(data);
    t.equal(bad, -1);
    data[0] = 0;
    let empty, zero = profiling::shape(data[6..]);
    t.equal(empty, 0);
    t.equal(zero, 0);
}

fn test_integer_bits(t: Test&) {
    let fields = game::layout("Unknown0:int", 8);
    var data: u8[>..] = [];
    for n in [5, 0, 1, 0x3f800000, 0x7f800000, 0xffffffff] { binary::write_u32le(data, n as u32); }
    data.push_n(0xbb, 8);
    let table = game::open_dat(data, fields, 8);
    let p = profiling::profile(table, fields[0], -1);
    t.equal(p.normal_f32, 1);
    t.equal(p.zeros, 1);
    t.equal(p.minus_ones, 1);
}
