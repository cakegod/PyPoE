import std;
import binary;
import game from "../game";

extern fn dat_open(path: const u8[:]) -> i32;
extern fn dat_size(fd: i32) -> i64;
extern fn dat_read(fd: i32, at: i64, data: u8[:]) -> i32;
extern fn dat_close(fd: i32);

struct DatPage { start: i64 = 0, valid: i64 = 0, bytes: u8[>..] = [] }

// Shared offsets recur far behind the current row. Map pages directly to
// fixed slots; a value that crosses a page uses one reusable spill buffer.
struct DatPages {
    tags: i64[64] = [-1; 64], bytes: u8[>..] = [],
}

fn page_at(cache: DatPages&, fd: i32, size: i64, at: i64, chunk: i64) -> const u8[:] {
    let page = at / chunk;
    let slot = page % cache.tags.len;
    let start = page * chunk;
    let n = min(chunk, size - start);
    let pos = slot * chunk;
    if cache.tags[slot] != page {
        if cache.bytes.len == 0 { cache.bytes.push_n(0, chunk * cache.tags.len); }
        if dat_read(fd, start, cache.bytes[pos..pos + n]) == 0 { fail("Cannot read DAT page."); }
        cache.tags[slot] = page;
    }
    return cache.bytes[pos + at - start..pos + n];
}

// Fixed records, lists and strings can advance independently. In particular,
// decoding a list of strings must not invalidate the borrowed list of offsets.
root struct WindowDat {
    fd:         i32, size: i64, columns: game::Column[:], word: i64, budget: i64,
    width:      i64     = 0, count: i64 = 0, base: i64 = 0,
    rows:       DatPage = DatPage {}, lists: DatPages = DatPages {}, strings: DatPages = DatPages {},
    list_spill: DatPage = DatPage {}, text_spill: DatPage = DatPage {},
}

fn refill(page: DatPage&, fd: i32, start: i64, size: i64) {
    if size > page.bytes.len { page.bytes.push_n(0, size - page.bytes.len); }
    page.valid = size;
    if dat_read(fd, start, page.bytes[..size]) == 0 { fail("Cannot read DAT window."); }
    page.start = start;
}

fn open_rows(t: WindowDat&) -> bool {
    if t.size < 12 || t.size > 268435456 || t.columns.len == 0 || t.budget <= 0 || (t.word != 4 && t.word != 8) { return false; }
    let last = t.columns[t.columns.len - 1];
    t.width = last.offset + last.size;
    var header: u8[8] = [0; 8];
    if dat_read(t.fd, 0, header[..4]) == 0 { return false; }
    t.count = binary::u32le(header, 0);
    if t.width <= 0 || t.count > (t.size - 12) / t.width { return false; }
    t.base = 4 + t.width * t.count;
    return dat_read(t.fd, t.base, header) != 0 && header == "\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb";
}

fn cells(t: WindowDat&, row: i64, c: game::Column) -> game::Cells {
    let at = 4 + row * t.width + c.offset;
    if at < t.rows.start || at + c.size > t.rows.start + t.rows.valid {
        let first = 4 + row * t.width;
        t.rows.refill(t.fd, first, min(t.base - first, max(t.width, t.budget)));
    }
    let pos = at - t.rows.start;
    return game::Cells { t.rows.bytes[pos..pos + c.size], c.kind, 1, c.size, t.word };
}

fn list(t: WindowDat&, row: i64, c: game::Column) -> game::Cells, bool {
    let bad = game::Cells { "", c.kind, 0, c.element, t.word };
    let cell = t.cells(row, c);
    let n = game::pointer(cell.data, 0, t.word);
    if n == 0 { return bad, true; }
    let offset = game::pointer(cell.data, t.word, t.word);
    if n < 0 || offset < 8 || offset > t.size - t.base || n > (t.size - t.base - offset) / c.element { return bad, false; }
    let at = t.base + offset;
    let len = n * c.element;
    let bytes = t.lists.page_at(t.fd, t.size, at, min(t.budget, 4096));
    if len <= bytes.len { return game::Cells { bytes[..len], c.kind, n, c.element, t.word }, true; }
    t.list_spill.refill(t.fd, at, len);
    return game::Cells { t.list_spill.bytes[..len], c.kind, n, c.element, t.word }, true;
}

fn string_at(t: WindowDat&, offset: i64) -> u8[>..], bool {
    if offset < 8 || offset > t.size - t.base - 4 { return [], false; }
    let at = t.base + offset;
    let chunk = min(t.budget, 4096);
    let bytes = t.strings.page_at(t.fd, t.size, at, chunk);
    var pos = 0;
    let text, ok = game::utf16(bytes, pos, true);
    if ok || at + bytes.len == t.size || pos < bytes.len - 3 { return text, ok; }
    // Retry from the original offset so the decoder sees both halves of a
    // surrogate pair or double-zero terminator split across page boundaries.
    var len = min(t.size - at, 2 * chunk);
    while len <= t.size - at {
        t.text_spill.refill(t.fd, at, len);
        pos = 0;
        let whole, valid = game::utf16(t.text_spill.bytes[..len], pos, true);
        if valid || at + len == t.size || pos < len - 3 { return whole, valid; }
        len = min(t.size - at, len * 2);
    }
    return [], false;
}

// Only loose JSON exports use a cursor. Never bypass an indexed or archived
// file, and keep the ordinary in-memory reader for small tables and Parquet.
fn windowed_json(root: u8[:], path: u8[:], spec: game::TableSpec&, opts: TableOptions&, first: bool) -> bool {
    let fd = dat_open(terminated(str(root, "/", path)));
    if fd < 0 { return false; }
    let size = dat_size(fd);
    if size < 2097152 || size > 268435456 { dat_close(fd); return false; }
    let word = if ends_with(path, ".dat") { 4 } else { 8 };
    let columns = game::layout(spec.description, word);
    if (any(columns) { it.kind == game::Kind.IntPointer }) { dat_close(fd); return false; }
    var table = WindowDat { fd, size, columns, word, 262144 };
    if !table.open_rows() { fail(str("Cannot decode ", path, ": unexpected DAT layout.")); }
    write_json(table, spec, opts, first);
    dat_close(fd);
    return true;
}
