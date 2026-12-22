import std;
import binary;
import dictionary;
import os;
import storage from "../storage";
import game from "../game";

fn lists() {
    var data: u8[>..] = [];
    if !read_file(".cache/goose/reader-cases/lists.bin", data) { abort("missing list corpus"); }
    var pos = 0;
    for i in 200 {
        let size:  i64 = binary::u32le(data, pos);
        let width: i64 = data[pos + 4];
        let padded = data[pos + 5] != 0;
        let truncated = data[pos + 6] != 0;
        let count: i64 = data[pos + 7];
        pos += 8;
        let columns = game::layout(if padded { "Values:ref|list|ref|out" } else { "Values:ref|list|uint" }, width);
        let table = game::open_dat(data[pos..pos + size], columns, width);
        pos += size;
        let values, ok = table.list(0, columns[0]);
        if table.count != 1 || ok == truncated || table.valid(0, columns[0]) != ok { abort(str("list bounds ", i)); }
        if ok {
            if values.count != count { abort(str("padding ", i)); }
            for n in count {
                let expected = pos + n * 9;
                let missing = data[expected] != 0;
                if values.missing(n) != missing || (!missing && values.integer(n) as! u64 != binary::u64le(data, expected + 1)) { abort(str("list ", i, " value ", n)); }
            }
        }
        pos += 9 * count;
    }
    if pos != data.len { abort("unread list samples"); }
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
    lists();
    for i in 100 {
        let root = str(".cache/goose/reader-cases/", i);
        var data: u8[>..] = [];
        if !read_file(str(root, "/payload"), data) { abort(root); }
        spans(root, data, i);
        archive(root, data, i);
    }
    reread();
}
