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
    let p = profiling::profile(table, fields[0], 2);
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
