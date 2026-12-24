namespace knowledge;
import game from "../game";
import profiling from "../profiling";
import std;

// A v1 index contains only pointer-free arrays, in little endian order.
fn pack(g: profiling::Graph&, ids: profiling::Identities&) -> u8[>..] {
    var out = str("PYPOE-K1");
    fn section(bytes: u8[:]) { format_uleb(out, bytes.len); out.append(bytes); }
    section(bytes_of(g.bases)); section(bytes_of(g.heads)); section(bytes_of(g.relations));
    section(bytes_of(g.edges)); section(bytes_of(ids.ends)); section(ids.text);
    return out;
}
fn unpack(bytes: u8[:], g: profiling::Graph&, ids: profiling::Identities&) -> bool {
    if !starts_with(bytes, "PYPOE-K1") { return false; }
    var p = 8;
    fn section<T>(out: T[>..]&) -> bool {
        let n, prefix = parse_uleb(bytes[p..]);
        if prefix == 0 || n < 0 || n > bytes.len - p - prefix { return false; }
        let data, valid = from_bytes<T[>..]>(bytes[p..p + prefix + n]);
        if !valid { return false; }
        out.append(data); p += n + prefix; return true;
    }
    return section(g.bases) && section(g.heads) && section(g.relations) && section(g.edges) && section(ids.ends) && section(ids.text) && p == bytes.len;
}
fn consistent(g: profiling::Graph&, ids: profiling::Identities&, specs: game::TableSpec[:], inputs: Input[:], links: i64) -> bool {
    if specs.len != inputs.len || specs.len != g.bases.len || ids.ends.len != g.heads.len || links != g.edges.len { return false; }
    var rows = 0;
    for entry, i in inputs {
        if rows != g.bases[i] || entry.rows < -1 || entry.rows > 2147483647 - rows { return false; }
        rows += max(0, entry.rows);
    }
    var end = 0;
    for offset in ids.ends { if offset < end || offset > ids.text.len { return false; } end = offset; }
    if rows != ids.ends.len || end != ids.text.len { return false; }
    for r in g.relations {
        if r.source < 0 || r.target < 0 || r.source >= specs.len || r.target >= specs.len || r.column < 0 || r.column >= words(specs[r.source].description).len { return false; }
    }
    return g.valid();
}
