namespace knowledge;
import storage from "../storage";
import game from "../game";
import source from "../source";
import dictionary;
import std;
import os;

fn resource(path: u8[:]) -> const u8[:] {
    if ends_with(path, ".it") { return "template"; }
    if ends_with(path, ".psg") { return "tree"; }
    if ends_with(path, ".csd") { return "description"; }
    if ends_with(path, ".datc64") || ends_with(path, ".dat64") || ends_with(path, ".dat") { return "dat"; }
    return "other";
}
fn append_file(out: u8[>..]&, path: u8[:], data: u8[:], readable: bool) {
    if path.len > 65536 || data.len > 134217728 || out.len + path.len + data.len > 268435430 { abort("knowledge asset budget"); }
    format_uleb(out, path.len); let start = out.len; out.append(path); to_lower(out[start..]);
    // Zero denotes an indexed file absent from the local cache, not an empty file.
    format_uleb(out, if readable { data.len + 1 } else { 0 }); if readable { out.append(data); }
}
fn mount_files(data: u8[:], idx: storage::Index&) -> bool {
    idx.frozen = true;
    var p = 0;
    fn size() -> i64 {
        let n, length = parse_uleb(data[p..]); p += length;
        if length == 0 || n < 0 { return -1; }
        return n;
    }
    while p < data.len {
        let n = size(); if n < 1 || n > 65536 || n > data.len - p { return false; }
        let name = data[p..p + n]; p += n;
        if !storage::safe(name) || idx.files.contains(name) || idx.files.count >= 1048576 { return false; }
        let length = size(); if length < 0 || length > data.len - p + 1 { return false; }
        let bytes = max(0, length - 1);
        idx.files.insert(name, storage::Asset { data[p..p + bytes], length != 0 }); p += bytes;
    }
    return true;
}
fn attachments(store: Store&, client: u8[:], specs: game::TableSpec[:], inputs: Input[:], names: const u8[:][:], scan: storage::DirectoryScan&, index: storage::Index&, tables: u8[>..]&) {
    var inventory = str(""); var files = str(""); var known = dictionary<u64, bool> {};
    for path in names { known.insert(storage::key(path, index.seed), true); }
    var count = 0; var unreadable = 0;
    fn capture(path: u8[:], idx: storage::Index&) {
        let kind = resource(path);
        if kind == "template" || kind == "tree" {
            var bytes = str(""); var present = false;
            let ok = storage::load_checked(client, path, idx, bytes, present);
            append_file(files, path, bytes, ok); count++;
            if !ok { unreadable++; }
            format(inventory, "asset\t", kind, "\t", quoted(path), "\t", if ok { bytes.len } else { -1 }, "\n");
        } else {
            let status = if known.contains(storage::key(path, index.seed)) { "catalogued" } else { "unclaimed" };
            format(inventory, "inventory\t", kind, "\t", quoted(path), "\t", status, "\n");
        }
    }
    // PSG names come from the client table, including PoE 2 graphs outside
    // the item and description directories selected by the bundle reader.
    var paths: const u8[:][>..] = []; var arena = str(""); var seen = dictionary<const u8[:], bool> {};
    for spec, i in specs {
        if spec.name != "PassiveSkillTrees.dat" || inputs[i].rows < 0 { continue; }
        var raw = str(""); if !read_segment(store.root, inputs[i], raw) { abort(spec.name); }
        let word = if ends_with(inputs[i].path, ".dat") { 4 } else { 8 };
        let fields = game::layout(spec.description, word); let t = game::open_dat(raw, fields, word);
        let col = t.column("PassiveSkillGraph"); if col.kind != game::Kind.Text || col.many { continue; }
        for row in t.count {
            let value, ok = t.text(row, col); if !ok || !storage::safe(value) { continue; }
            let start = arena.len; format(arena, value, ".psg"); let name = arena[start..];
            let lower = arena.len; arena.append(name); to_lower(arena[lower..]);
            if seen.contains(arena[lower..]) { continue; }
            seen.insert(arena[lower..], true); paths.push(name);
        }
    }
    if paths.len > 0 {
        var trees = storage::Index {}; if !storage::index_data(client, paths, trees) { abort("invalid tree index"); }
        for path in paths { capture(path, trees); }
    }
    for path in scan.paths {
        if seen.contains(path) { continue; }
        seen.insert(path, true); capture(path, index);
    }
    if count > 0 || inventory.len > 0 {
        let archive = store.publish(files); let listing = store.publish(inventory);
        format(tables, "assets\t", archive, "\t", listing, "\t", count, "\t", unreadable, "\t", scan.paths.len, "\n");
    }
}
