import fixtures_dat from "./fixtures_dat";
import std;
import binary;
import dictionary;
import os;
import storage from "../storage";
import game from "../game";
import testing from "../../tools/vendor/goose-test/testing";
import process from "../../tools/vendor/goose-test/process";

fn word(out: u8[>..]&, width: i64, v: u64) {
    if width == 8 { binary::write_u64le(out, v); } else { binary::write_u32le(out, v as! u32); }
}

fn lists<T>(t: T&, random: rng&) {
    let markers: u64[6] = [0, 0xfefefefe, 0xffffffff, 0xfefefefefefefefe, 0xffffffffffffffff, 0x8000000000000000];
    let excess = [0, 0, 1, 0xffffffff];
    for i in 200 {
        let width = if i % 2 == 0 { 4 } else { 8 };
        let padded = i % 4 >= 2;
        let count = (i / 4) % 33;
        let extra = excess[(i / 4) % 4];
        var expected: u64[32] = [0; 32];
        for n in 32 {
            let pick = rand_int(random, n + 1);
            expected[n] = expected[pick];
            let v = if n < markers.len { markers[n] } else { rand_u64(random) };
            expected[pick] = if padded && width == 8 { v } else { v & 0xffffffff };
        }
        var data: u8[>..] = [];
        binary::write_u32le(data, 1);
        word(data, width, min(count + extra, 0xffffffff) as u64);
        word(data, width, 8);
        data.push_n(0xbb, 8);
        for n in count {
            word(data, if padded { width } else { 4 }, expected[n]);
            if padded { word(data, width, 123); }
        }
        let columns = game::layout(if padded { "Values:ref|list|ref|out" } else { "Values:ref|list|uint" }, width);
        let table = game::open_dat(data, columns, width);
        let values, ok = table.list(0, columns[0]);
        t.equal(table.count, 1);
        t.equal(ok, extra == 0);
        t.equal(table.valid(0, columns[0]), ok);
        if !ok { continue; }
        t.equal(values.count, count);
        for n in count {
            let v = expected[n];
            let missing = v == 0xfefefefe || v == 0xffffffff || v == 0xfefefefefefefefe;
            t.equal(values.missing(n), missing);
            if !missing { t.equal(values.integer(n) as! u64, v); }
        }
    }
}

fn indexes<T>(t: T&, root: u8[:], i: i64, random: rng&) {
    let count = 2 + i % 30;
    var rows: u8[>..] = [];
    put(rows, 1); put(rows, 4); rows.append("test"); put(rows, 256); put(rows, count);
    for n in count {
        let last = n + 1 == count;
        // Independent FNV-1a constant for "data/a++". The last duplicate wins.
        binary::write_u64le(rows, if n == 0 || last { 0xa5e8d53255d6745b } else { rand_u64(random) });
        put(rows, 0); put(rows, if last { i } else { n }); put(rows, if last { 2 } else { 1 });
    }
    let cutoff = rows.len - 1 - i % 20;
    put(rows, 1); binary::write_u64le(rows, 0x07e47507b4a92e53);
    put(rows, 0); put(rows, 5); put(rows, 0); bundle(rows, "paths", false);
    for valid in 2 {
        var raw: u8[>..] = [];
        bundle(raw, rows[..if valid == 1 { rows.len } else { cutoff }]);
        let relative = if valid == 1 { "valid/Bundles2/_.index.bin" } else { "truncated/Bundles2/_.index.bin" };
        t.write_fixture(root, relative, raw);
    }
}

fn duplicate<T>(t: T&, root: u8[:], payload: u8[:], width: i64) {
    var data: u8[>..] = [];
    let dir = 28 + 60 + width;
    let first = dir + 72 + 5 * width;
    let second = first + 44 + 2 * width + 5;
    let end = second + 44 + 2 * width + payload.len;
    fn name(text: u8[:]) {
        for c in text { data.push(c); data.push_n(0, width - 1); }
        data.push_n(0, width);
    }
    fn link(n: i64, offset: i64) { put(data, n); binary::write_i64le(data, offset); }
    put(data, 28); data.append("GGPK"); put(data, width); binary::write_i64le(data, 28); binary::write_i64le(data, end);
    put(data, dir - 28); data.append("PDIR"); put(data, 1); put(data, 1); data.push_n(0, 32); name(""); link(0, dir);
    put(data, first - dir); data.append("PDIR"); put(data, 5); put(data, 2); data.push_n(0, 32); name("Data"); link(0, first); link(1, second);
    for n in 2 {
        let body = if n == 0 { "first" } else { payload };
        put(data, 44 + 2 * width + body.len); data.append("FILE"); put(data, 2); data.push_n(0, 32); name("a"); data.append(body);
    }
    if data.len != end { t.fail(root); }
    put(data, 16); data.append("FREE"); binary::write_u64le(data, 0);
    t.write_fixture(root, "Content.ggpk", data);
}

fn spans<T>(t: T&, root: u8[:], payload: u8[:], i: i64) {
    let path = str(root, "/container");
    var raw: u8[>..] = [];
    if !read_file(path, raw) { t.fail(path); }
    let length = raw.len - 6 - 9;
    var b = storage::Bundle {};
    if !storage::open_bundle(path, storage::Region { 6, length }, b) || b.total != payload.len { t.fail(root); }
    for cut in [59, 62, length - 1, (i * 197) % length] {
        var bad = storage::Bundle {};
        if storage::open_bundle(path, storage::Region { 6, cut }, bad) { t.fail(str("borrowed adjacent bytes ", root)); }
    }
    var out: u8[>..] = [];
    if b.offsets.len - 1 != (payload.len + 255) / 256 { t.fail(root); }
    for chunk in b.offsets.len - 1 {
        let start = chunk * 256;
        let size = min(256, b.total - start);
        if !storage::read_span(path, b, start, size, out) || out[start..] != payload[start..start + size] { t.fail(str(root, " chunk ", chunk)); }
    }
    if out != payload { t.fail(root); }
    out.clear();
    let start = 251 - i % 17;
    let size = min(b.total - start, 320);
    if !storage::read_span(path, b, start, size, out) || out != payload[start..start + size] || storage::read_span(path, b, b.total - 1, 2, out) { t.fail(str(root, " cross chunk")); }
}

fn archive<T>(t: T&, root: u8[:], payload: u8[:], i: i64) {
    let path = str(root, "/Content.ggpk");
    let region = storage::archive_file(path, "Data/a");
    var bytes: u8[>..] = [];
    if region.size != payload.len || read_file(path, region.offset, region.size, bytes) != region.size || bytes != payload { t.fail(str("duplicate entry ", path)); }
    if storage::archive_file(path, "Data/b").size > 0 { t.fail(path); }
    let valid = str(root, "/valid");
    var control = storage::Index {};
    if !storage::index_data(valid, ["Data/a"], control) { t.fail(valid); }
    let hit = control.entries.get(storage::key("Data/a", control.seed));
    if !hit || hit.bundle != 0 || hit.offset != i || hit.size != 2 { t.fail(str("index duplicate ", valid)); }
    var index = storage::Index {};
    // Content.ggpk takes precedence over loose files; isolate both index inputs.
    let truncated = str(root, "/truncated");
    t.file_exists(str(truncated, "/Bundles2/_.index.bin"));
    t.is_false(storage::index_data(truncated, ["Data/a"], index), "truncated index");
}

fn reread<T>(t: T&, root: u8[:]) {
    var cache = storage::BlockCache { root };
    var index = storage::Index { cache };
    var data: u8[>..] = [];
    let name = "test.bundle.bin";
    for i in 24 {
        let entry = storage::Entry { 0, i * 256, 256, true };
        if !storage::bundle_span(root, name, entry, data, index) || !(all(data[i * 256..]) { it == i }) { t.fail("cached chunk"); }
    }
    var out: u8[>..] = [];
    if cache.copy_span(0, 0, 256, out) || !cache.copy_span(0, 23 * 256, 256, out) { t.fail("eviction"); }
    out.clear();
    let first = storage::Entry { 0, 0, 256, true };
    if !storage::bundle_span(root, name, first, out, index) || out != data[..256] { t.fail("reread"); }
    out.clear();
    let full = storage::Entry { 0, 0, 24 * 256, true };
    if !storage::bundle_span(root, name, full, out, index) || out != data { t.fail("whole after eviction"); }
}

fn test_reader_properties(t: Test&) {
    var random = rng { 202606 };
    lists(t, random);
    let tails = [0, 1, 17, 255];
    for i in 100 {
        let root = t.sandbox();
        indexes(t, root, i, random);
        var data: u8[>..] = [];
        for j in 256 * (1 + i % 8) + tails[(i / 8) % 4] { data.push(rand_u64(random) as! u8); }
        var raw = str("prefix");
        bundle(raw, data);
        raw.append("following");
        t.write_fixture(root, "container", raw);
        duplicate(t, root, data, if i % 2 == 0 { 2 } else { 4 });
        spans(t, root, data, i);
        archive(t, root, data, i);
    }
    let cache_base = t.sandbox();
    var bytes: u8[>..] = [];
    for i in 24 { bytes.push_n(i as u8, 256); }
    var raw: u8[>..] = [];
    bundle(raw, bytes);
    t.write_fixture(cache_base, "cache/Bundles2/test.bundle.bin", raw);
    reread(t, str(cache_base, "/cache"));
}

fn test_overlapping_bundle_reads(t: Test&) {
    let root = t.sandbox();
    let name = "test.bundle.bin";
    for tail in [8, 10, 256] {
        var payload: u8[>..] = [];
        payload.push_n('a', 256);
        payload.push_n('b', 256);
        if tail != 256 { payload.push_n('c', tail); }
        var raw: u8[>..] = [];
        bundle(raw, payload);
        let file = t.fixture(root, "Bundles2/test.bundle.bin", raw);
        var cache = storage::BlockCache { root };
        var index = storage::Index { cache };
        var out: u8[>..] = [];
        if tail != 256 {
            let cross = storage::Entry { 0, 510, 5, true };
            t.truth(storage::bundle_span(root, name, cross, out, index));
            t.equal(out, "bbccc");
            t.equal(cache.blocks[0].start, 256);
            t.equal(cache.blocks[0].size, 256);
            t.equal(cache.blocks[1].start, 512);
            t.equal(cache.blocks[1].size, tail);
            t.equal(cache.blocks[2].bundle, -1);
            let again = storage::Entry { 0, 512, 3, true };
            t.truth(storage::bundle_span(root, name, again, out, index));
            t.equal(out, "bbcccccc");
            let empty = storage::Entry { 0, payload.len, 0, true };
            t.truth(storage::bundle_span(root, name, empty, out, index));
            let past = storage::Entry { 0, payload.len - 1, 2, true };
            t.is_false(storage::bundle_span(root, name, past, out, index));
            t.equal(out, "bbcccccc");
            // Make a second decode of either cached chunk fail, preserving lengths.
            raw[72 + 258] = 0;
            raw[72 + 516] = 0;
            t.write_fixture(root, "Bundles2/test.bundle.bin", raw);
            out.clear();
        }
        let full = storage::Entry { 0, 0, payload.len, true };
        t.truth(storage::bundle_span(root, name, full, out, index));
        t.equal(out, payload);
        if tail == 256 {
            t.equal(cache.blocks[0].size, 256);
            t.equal(cache.blocks[1].size, 256);
        } else {
            t.equal(cache.blocks[2].start, 0);
            t.equal(cache.blocks[3].bundle, -1);
        }
        t.write_fixture(root, "Bundles2/test.bundle.bin", raw[..raw.len - 1]);
        var bad = storage::Bundle {};
        t.is_false(storage::open_bundle(file, storage::Region { 0, raw.len - 1 }, bad));
    }
}
