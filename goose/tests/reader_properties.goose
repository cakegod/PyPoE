import std;
import binary;
import dictionary;
import os;
import storage from "../storage";
import game from "../game";

fn word(out: u8[>..]&, width: i64, v: u64) {
    if width == 8 { binary::write_u64le(out, v); } else { binary::write_u32le(out, v as! u32); }
}
fn lists(random: rng&) {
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
        if table.count != 1 || ok != (extra == 0) || table.valid(0, columns[0]) != ok { abort(str("list bounds ", i)); }
        if !ok { continue; }
        if values.count != count { abort(str("padding ", i)); }
        for n in count {
            let v = expected[n];
            let missing = v == 0xfefefefe || v == 0xffffffff || v == 0xfefefefefefefefe;
            if values.missing(n) != missing || (!missing && values.integer(n) as! u64 != v) { abort(str("list ", i, " value ", n)); }
        }
    }
}
fn put(out: u8[>..]&, value: i64) { binary::write_u32le(out, value as u32); }
fn save_bytes(path: u8[:], data: u8[:]) { if !write_file(path, data) { abort(path); } }
// Each raw Kraken block has a two-byte prefix. The index's nested path
// bundle is a plain block; only the outer container gets decompressed.
fn bundle(out: u8[>..]&, data: u8[:], stored: bool = true) {
    let count = (data.len + 255) / 256;
    let prefix = if stored { 2 } else { 0 };
    let packed = data.len + prefix * count;
    for v in [data.len, packed, 48 + 4 * count, 8, 0, data.len, 0, packed, 0, count, 256] { put(out, v); }
    out.push_n(0, 16);
    for i in count { put(out, min(256, data.len - i * 256) + prefix); }
    for i in count {
        if stored { out.push(0x4c); out.push(6); }
        out.append(data[i * 256..min(data.len, (i + 1) * 256)]);
    }
}
fn indexes(root: u8[:], i: i64, random: rng&) {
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
        let folder = str(root, if valid == 1 { "/valid" } else { "" });
        if !make_dir(folder) || !make_dir(str(folder, "/Bundles2")) { abort(folder); }
        var raw: u8[>..] = [];
        bundle(raw, rows[..if valid == 1 { rows.len } else { cutoff }]);
        save_bytes(str(folder, "/Bundles2/_.index.bin"), raw);
    }
}
fn duplicate(root: u8[:], payload: u8[:], width: i64) {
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
    if data.len != end { abort(root); }
    put(data, 16); data.append("FREE"); binary::write_u64le(data, 0);
    save_bytes(str(root, "/Content.ggpk"), data);
}
fn spans(root: u8[:], payload: u8[:], i: i64) {
    let path = str(root, "/container");
    var raw: u8[>..] = [];
    if !read_file(path, raw) { abort(path); }
    let length = raw.len - 6 - 9;
    var b = storage::Bundle {};
    if !storage::open_bundle(path, storage::Region { 6, length }, b) || b.total != payload.len { abort(root); }
    for cut in [59, 62, length - 1, (i * 197) % length] {
        var bad = storage::Bundle {};
        if storage::open_bundle(path, storage::Region { 6, cut }, bad) { abort(str("borrowed adjacent bytes ", root)); }
    }
    var out: u8[>..] = [];
    if b.offsets.len - 1 != (payload.len + 255) / 256 { abort(root); }
    for chunk in b.offsets.len - 1 {
        let start = chunk * 256;
        let size = min(256, b.total - start);
        if !storage::read_span(path, b, start, size, out) || out[start..] != payload[start..start + size] { abort(str(root, " chunk ", chunk)); }
    }
    if out != payload { abort(root); }
    out.clear();
    let start = 251 - i % 17;
    let size = min(b.total - start, 320);
    if !storage::read_span(path, b, start, size, out) || out != payload[start..start + size] || storage::read_span(path, b, b.total - 1, 2, out) { abort(str(root, " cross chunk")); }
}

fn archive(root: u8[:], payload: u8[:], i: i64) {
    let path = str(root, "/Content.ggpk");
    let region = storage::archive_file(path, "Data/a");
    var bytes: u8[>..] = [];
    if region.size != payload.len || read_file(path, region.offset, region.size, bytes) != region.size || bytes != payload { abort(str("duplicate entry ", path)); }
    if storage::archive_file(path, "Data/b").size > 0 { abort(path); }
    let valid = str(root, "/valid");
    var control = storage::Index {};
    if !storage::index_data(valid, ["Data/a"], control) { abort(valid); }
    let hit = control.entries.get(storage::key("Data/a", control.seed));
    if !hit || hit.bundle != 0 || hit.offset != i || hit.size != 2 { abort(str("index duplicate ", valid)); }
    var index = storage::Index {};
    if storage::index_data(root, ["Data/a"], index) { abort(str("truncated index ", root)); }
}

fn reread() {
    let root = ".cache/goose/reader-cases/cache";
    var cache = storage::BlockCache { root };
    var index = storage::Index { cache };
    var data: u8[>..] = [];
    let name = "test.bundle.bin";
    for i in 24 {
        let entry = storage::Entry { 0, i * 256, 256, true };
        if !storage::bundle_span(root, name, entry, data, index) || !(all(data[i * 256..]) { it == i }) { abort("cached chunk"); }
    }
    var out: u8[>..] = [];
    if cache.copy_span(0, 0, 256, out) || !cache.copy_span(0, 23 * 256, 256, out) { abort("eviction"); }
    out.clear();
    let first = storage::Entry { 0, 0, 256, true };
    if !storage::bundle_span(root, name, first, out, index) || out != data[..256] { abort("reread"); }
    out.clear();
    let full = storage::Entry { 0, 0, 24 * 256, true };
    if !storage::bundle_span(root, name, full, out, index) || out != data { abort("whole after eviction"); }
}
fn main() {
    var random = rng { 202606 };
    lists(random);
    let base = ".cache/goose/reader-cases";
    if !make_dir(base) { abort(base); }
    let tails = [0, 1, 17, 255];
    for i in 100 {
        let root = str(base, "/", i);
        indexes(root, i, random);
        var data: u8[>..] = [];
        for j in 256 * (1 + i % 8) + tails[(i / 8) % 4] { data.push(rand_u64(random) as! u8); }
        var raw = str("prefix");
        bundle(raw, data);
        raw.append("following");
        save_bytes(str(root, "/container"), raw);
        duplicate(root, data, if i % 2 == 0 { 2 } else { 4 });
        spans(root, data, i);
        archive(root, data, i);
    }
    if !make_dir(str(base, "/cache")) || !make_dir(str(base, "/cache/Bundles2")) { abort(base); }
    var bytes: u8[>..] = [];
    for i in 24 { bytes.push_n(i as u8, 256); }
    var raw: u8[>..] = [];
    bundle(raw, bytes);
    save_bytes(str(base, "/cache/Bundles2/test.bundle.bin"), raw);
    reread();
}
