import std;
import profiling from "..";
import game from "../../game";
import fixtures_dat from "../../tests/fixtures_dat";
import binary;
import testing from "../../../tools/vendor/goose-test/testing";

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
    t.equal(text.unmatched_blank, 1);
    keys.names.insert("", 0);
    t.equal(profiling::profile(table, fields[0], 1, 0, keys).unmatched_blank, 0);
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

fn test_payload_overread(t: Test&) {
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    for value in [1, 8, 1, 12] { binary::write_i64le(data, value); }
    data.push_n(0xbb, 8);
    binary::write_i32le(data, 1);
    binary::write_i64le(data, 6);
    binary::write_i64le(data, 0);
    for kind, i in ["ref|out", "int"] {
        let description = str("Keys:ref|list|", kind, " Category:ref|list|ref|out");
        let fields = game::layout(description, 8);
        let table = game::open_dat(data, fields, 8);
        var spans: profiling::Payload[>..] = [];
        for c, j in fields {
            let p = profiling::profile(table, c, -1, 0, null, null, spans, j);
            t.equal(p.malformed, 0);
        }
        let result = profiling::audit(spans, 28) { left, right =>
            t.equal(left.start, 8);
            t.equal(left.end, 24);
            t.equal(right.start, 12);
        };
        t.equal(result.overlaps, 1 - i);
        t.equal(result.unclaimed, 0);
    }
}

fn test_payload_sharing(t: Test&) {
    // Two list entries and a scalar share the same double-terminated string.
    let fields = game::layout("Names:ref|list|ref|string Name:ref|string Empty:ref|list|int Bad:ref|int", 4);
    var data: u8[>..] = [];
    for n in [1, 2, 8, 16, 0, 999, 999] { binary::write_u32le(data, n as u32); }
    data.push_n(0xbb, 8);
    for n in [16, 16, 65, 0] { binary::write_u32le(data, n as u32); }
    let table = game::open_dat(data, fields, 4);
    var spans: profiling::Payload[>..] = [];
    for c, j in fields {
        let p = profiling::profile(table, c, -1, 0, null, null, spans, j);
        t.equal(p.malformed, if j == 3 { 1 } else { 0 });
    }
    t.equal(spans.len, 4);
    let result = profiling::audit(spans, 24) { left, right =>
        t.equal(left.end, 22);
        t.equal(right.start, 24);
    };
    t.equal(result.shared, 2);
    t.equal(result.unclaimed, 2);
    t.equal(result.overlaps, 0);
}

fn test_payload_frontier(t: Test&) {
    var spans: profiling::Payload[>..] = [];
    for offset in [18, 12, 10] {
        spans.push(profiling::Payload { offset, if offset == 10 { 22 } else { offset + 2 }, 0, 0, -1 });
    }
    let result = profiling::audit(spans, 22) { left, right =>
        if right.start == 10 { t.equal(left.end, 8); }
        else { t.equal(left.start, 10); }
    };
    t.equal(result.overlaps, 2);
    t.equal(result.unclaimed, 2);
}

fn test_layout_evolution(t: Test&) {
    let fields = game::layout("Id:ref|string Value:int", 8);
    var old = Fake {}; old.fake_init(12);
    var now = Fake {}; now.fake_init(20);
    for id, i in ["A", "B", "C"] {
        old.fake_row(); old.fake_text(i, 0, id); old.fake_int(i, 8, i + 1);
        now.fake_row(); now.fake_text(i, 0, ["C", "A", "B"][i]);
        now.fake_text(i, 8, "inserted"); now.fake_int(i, 16, [3, 1, 2][i]);
    }
    old.fake_finish(); now.fake_finish();
    let before = game::open_dat(old.data, fields, 8);
    var hits = 0;
    profiling::evolve(before, now.data) { change =>
        if change.same == 6 {
            hits++;
            t.equal(change.offset, 8);
            t.equal(change.kind, "ref|string");
            t.equal(change.matched, 3);
        }
    };
    t.equal(hits, 1);
    let extended = game::layout("Id:ref|string New:ref|string Value:int", 8);
    let after = game::open_dat(now.data, extended, 8);
    profiling::evolve(after, old.data) { change =>
        if change.same == 6 {
            hits++;
            t.equal(change.offset, 8);
            t.equal(change.kind, "remove");
        }
    };
    t.equal(hits, 2);
    profiling::evolve(before, now.data[..12]) { change => t.fail("truncated payload"); };
}

fn test_byte_profile(t: Test&) {
    let fields = game::layout("S:byte U:ubyte B:bool", 8);
    var data: u8[>..] = [];
    binary::write_u32le(data, 7);
    for n in [255, 0, 0, 127, 128, 128, 128] {
        for j in 3 { data.push(n as u8); }
    }
    data.push_n(0xbb, 8);
    let table = game::open_dat(data, fields, 8);
    for col, i in fields {
        let p = profiling::profile(table, col, -1);
        t.equal(p.values, 7); t.equal(p.nulls, 0); t.equal(p.distinct, 4);
        t.equal(p.peak, 3); t.equal(p.zeros, 2);
        t.equal(p.low, if i == 0 { -128 } else { 0 });
        t.equal(p.high, if i == 0 { 127 } else { 255 });
        t.equal(p.minus_ones, if i == 0 { 1 } else { 0 });
        let bounded = profiling::profile(table, col, 128);
        t.equal(bounded.checked, 7);
        t.equal(bounded.invalid, 4);
        t.equal(bounded.first_invalid, 0);
        t.equal(bounded.peak, p.peak);
    }
}
