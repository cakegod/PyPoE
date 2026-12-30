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

import os;
import dictionary;
import storage from "../storage";
import source from "../source";

// Only the small current pointer is mutable. Old manifests and all of their
// objects remain addressable even when an update fails midway.
extern fn content_sha256(bytes: const u8[:], out: u8[:]) -> i32;
fn digest(data: u8[:]) -> u8[>..] {
    var bytes: u8[32] = [0; 32];
    if content_sha256(data, bytes[..]) == 0 { abort("cannot hash knowledge data"); }
    let hex = "0123456789abcdef"; var result = str("");
    for c in bytes { result.push(hex[c / 16]); result.push(hex[c % 16]); }
    return result;
}
root struct Store {
    root: const u8[:], reused: i64 = 0, written: i64 = 0,
}
fn read_object(root: u8[:], hash: u8[:], bytes: u8[>..]&) -> bool {
    if !source::valid_sha256(hash) { return false; }
    let n = read_file(str(root, "/", hash), 0, 268435457, bytes);
    return n >= 0 && n <= 268435456 && digest(bytes) == hash;
}
fn publish(s: Store&, data: u8[:]) -> u8[>..] {
    if data.len > 268435456 { abort("knowledge object exceeds 256 MiB"); }
    let id = digest(data);
    let path = str(s.root, "/", id);
    var old = str("");
    if file_exists(path) && read_file(path, 0, data.len + 1, old) == data.len && old[..] == data { s.reused++; }
    else {
        if !write_file_atomic(path, data) { abort("cannot publish knowledge object"); }
        s.written++;
    }
    return id;
}
fn read_input(root: u8[:], input: Input, index: storage::Index&, bytes: u8[>..]&) -> bool {
    if input.object.len == 0 { return storage::load(root, input.path, index, bytes); }
    return read_segment(root, input, bytes);
}
fn read_segment(root: u8[:], input: Input, bytes: u8[>..]&) -> bool {
    if !source::valid_sha256(input.block_id) || input.offset < 0 || input.size < 0 || input.size > 268435456 - input.offset { return false; }
    return read_file(str(root, "/", input.block_id), input.offset, input.size, bytes) == input.size && digest(bytes) == input.object;
}
fn summary(t: Totals&) -> u8[>..] {
    return str("summary\trecords\t", t.records, "\tcolumns\t", t.columns, "\tunknown\t", t.unknown,
        "\tcells\t", t.cells, "\tvalues\t", t.values, "\tnulls\t", t.nulls, "\telements\t", t.elements,
        "\tmalformed\t", t.malformed, "\tdeclared\t", t.declared, "\tunavailable\t", t.unavailable,
        "\tchecked\t", t.checked, "\tinvalid\t", t.invalid);
}
fn reconstruct(root: u8[:], specs: game::TableSpec[:], inputs: Input[:], graph: profiling::Graph&, ids: profiling::Identities&, coverage: u8[>..]&) -> Totals {
    var positions = dictionary<const u8[:], i64> {};
    for spec, i in specs { graph.table(max(inputs[i].rows, 0)); positions.insert(spec.name, i); }
    var index = storage::Index {}; var totals = Totals {};
    for entry, i in inputs {
        if entry.rows < 0 { continue; }
        scan_input(root, inputs, index, specs, i, positions, totals, graph, null, false, null, ids, "", coverage);
    }
    if totals.records == 0 || totals.malformed != 0 || !consistent(graph, ids, specs, inputs, totals.checked - totals.invalid) { abort("empty, malformed or inconsistent game data"); }
    return totals;
}
extern fn cache_lock(path: const u8[:]) -> i32;
extern fn dat_close(fd: i32);
fn lock_store(root: u8[:]) -> i32 {
    var path = str(root); path.push(0);
    let fd = cache_lock(path);
    if fd < 0 { abort("knowledge store unavailable or already updating"); }
    return fd;
}
fn publish_current(root: u8[:], id: u8[:]) {
    if !source::valid_sha256(id) || !write_file_atomic(str(root, "/pypoe-current"), id) { abort("cannot switch knowledge generation"); }
}
fn build_store(root: u8[:], game_id: i64, patch: u8[:], client: u8[:], refresh: bool) {
    let schema = game::layout_digest_for(game_id, patch);
    if !source::valid_patch(patch) || !source::valid_sha256(schema) || !is_dir(client) { abort("unsupported game build or missing client"); }
    let mixed = source::mixed_archive_error(client); if mixed.len > 0 { abort(mixed); }
    let choice = source::client_build(client, patch); if choice.failed { abort(choice.text); }
    if !make_dir(root) { abort("cannot create knowledge directory"); }
    let lock = lock_store(root); defer dat_close(lock);
    // Do not mix the writable store with an installation or a draft directory.
    if !file_exists(str(root, "/pypoe-current")) {
        var names = str(""); if !list_dir(root, names) { abort("cannot inspect store"); }
        for name in split(names, '\n') {
            if name.len > 0 && !source::valid_sha256(name) { abort("expected a dedicated knowledge directory"); }
        }
        if refresh { abort("build a generation before refreshing"); }
    }
    var store = Store { root: root }; let specs = game::catalog(game_id, patch);
    var index = storage::Index {}; var paths: const u8[:][>..] = []; var ends: i64[>..] = []; var names = str("");
    for spec in specs {
        for path in game::candidates(spec.name, spec.name, game_id, "English") {
            let start = names.len; names.append(path); paths.push(names[start..]);
        }
        ends.push(paths.len);
    }
    paths.append(rule_paths());
    var scan = storage::DirectoryScan { game_id };
    if !storage::index_data(client, paths, index, -1, scan) { abort("invalid client index"); }
    var inputs: Input[>..] = []; var start = 0; var tables = str(""); var opened = 0; var hashes = str("");
    while inputs.len < specs.len {
        let first = inputs.len; var pending = str("");
        for i in first..specs.len {
            let spec = specs[i];
            var entry, bytes = inspect(client, paths[start..ends[i]], index, spec); start = ends[i];
            if entry.status != "missing" && entry.status != "ok" { abort(str(entry.status, ": ", entry.path)); }
            if entry.rows >= 0 {
                opened++; let at = hashes.len; hashes.append(digest(bytes)); entry.object = hashes[at..];
                entry.offset = pending.len; entry.size = bytes.len; pending.append(bytes);
            }
            inputs.push(entry);
            // Amortize durable writes without making an entity query read its neighbours.
            if pending.len >= 8388608 || i % 128 == 127 { break; }
        }
        if pending.len > 0 {
            let at = hashes.len; hashes.append(store.publish(pending)); let block_id = hashes[at..];
            for j in first..inputs.len { if inputs[j].rows >= 0 { inputs[j].block_id = block_id; } }
        }
    }
    for entry, i in inputs {
        format(tables, "table\t", specs[i].name, "\t", entry.status, "\t", entry.path, "\t", entry.rows, "\t", entry.object,
            "\t", entry.block_id, "\t", entry.offset, "\t", entry.size, "\n");
    }
    let table_bytes = tables.len;
    var captured: bool[7] = [false; 7];
    for path, i in rule_paths() {
        var data = str(""); var present = false; let ok = storage::load_checked(client, path, index, data, present);
        if !ok && present { abort(path); }
        captured[i] = ok;
        format(tables, "rules\t", path, "\t", if ok { store.publish(data) } else { str("-") }, "\n");
    }
    attachments(store, client, specs, inputs, paths, scan, index, tables);
    var descriptor = str(""); var active = str("");
    if refresh {
        active.append(current(root, ""));
        with_generation(root, active, false) { prior, old =>
            if game_id != old.game_id || !game::at_least(patch, old.patch) { abort("refresh requires the same game and a non-older build"); }
            var incoming = dictionary<const u8[:], i64> {};
            for spec, i in specs { incoming.insert(spec.name, i); }
            for entry, i in prior.inputs {
                let slot = incoming.get(prior.specs[i].name);
                if slot && entry.rows >= 0 && inputs[slot].rows < 0 { abort(str("lost client table: ", prior.specs[i].name)); }
            }
            for hash, i in prior.rules {
                if hash != "-" && !captured[i] { abort(str("lost rule file: ", rule_paths()[i])); }
            }
            // Reuse only when the captured paths, byte digests, row counts,
            // schema and decoder version match. CSD files do not affect DAT edges.
            if old.schema == schema && old.inventory.len >= table_bytes && old.inventory[..table_bytes] == tables[..table_bytes] && starts_with(old.inventory[table_bytes..], "rules\t") {
                var index_bytes = str(""); var evidence = str("");
                if read_object(root, old.graph, index_bytes) && read_object(root, old.coverage, evidence) {
                    format(descriptor, old.graph, "\t", old.coverage, "\n", old.summary);
                }
            }
        };
    }
    if descriptor.len == 0 {
        var graph = profiling::Graph {}; var ids = profiling::Identities {}; var coverage = str("");
        let totals = reconstruct(root, specs, inputs, graph, ids, coverage);
        let graph_id = store.publish(pack(graph, ids)); let evidence = store.publish(coverage);
        format(descriptor, graph_id, "\t", evidence, "\n", summary(totals));
    }
    let manifest = str("pypoe-knowledge-v1\t", game_id, "\t", patch, "\t", schema, "\t", descriptor, "\n", tables);
    let generation = store.publish(manifest);
    with_generation(root, generation, true) { v, h =>
        if active[..] != generation[..] { publish_current(root, generation); }
        print(if active[..] == generation[..] { "unchanged\t" } else { "published\t" }, generation, "\t", opened, "\t", specs.len, "\twritten\t", store.written, "\treused\t", store.reused);
        print(h.summary);
    };
}

struct Header {
    generation: const u8[:], game_id: i64, patch: const u8[:], schema: const u8[:], graph: const u8[:],
    archive:    const u8[:], listing: const u8[:],
    coverage:   const u8[:], summary: const u8[:], links: i64, opened: i64, inventory: const u8[:],
}
fn current(root: u8[:], requested: u8[:]) -> u8[>..] {
    if requested.len > 0 { return str(requested); }
    var id = str("");
    if read_file(str(root, "/pypoe-current"), 0, 65, id) != 64 { abort("no completed knowledge generation"); }
    return id;
}
fn with_generation<F>(root: u8[:], requested: u8[:], need_graph: bool, assets: bool = false) {
    let id = current(root, requested); var manifest = str("");
    if !read_object(root, id, manifest) { abort("invalid knowledge manifest or generation ID"); }
    let lines = split(manifest, '\n'); let h = split(lines[0], '\t');
    if h.len != 6 || h[0] != "pypoe-knowledge-v1" || (h[1] != "1" && h[1] != "2") || !source::valid_patch(h[2]) ||
       !source::valid_sha256(h[3]) || !source::valid_sha256(h[4]) || !source::valid_sha256(h[5]) { abort("invalid knowledge version or header"); }
    let game_id = if h[1] == "1" { 1 } else { 2 };
    if game::layout_digest_for(game_id, h[2]) != h[3] { abort("schema changed; rebuild knowledge"); }
    let specs = game::catalog(game_id, h[2]); let paths = rule_paths();
    let base = 2 + specs.len + paths.len;
    if (lines.len != base + 1 && lines.len != base + 2) || lines[lines.len - 1].len != 0 { abort("incomplete knowledge manifest"); }
    let metrics = split(lines[1], '\t');
    if metrics.len != 25 || metrics[0] != "summary" || metrics[16] != "0" { abort("invalid knowledge summary"); }
    let checked, a = parse_int(metrics[22]); let invalid, b = parse_int(metrics[24]);
    if !a || !b || invalid < 0 || checked < invalid { abort("invalid reference counts"); }
    var inputs: Input[>..] = []; var opened = 0;
    for spec, i in specs {
        let f = split(lines[2 + i], '\t');
        if f.len != 9 || f[0] != "table" || f[1] != spec.name { abort("wrong table inventory"); }
        let rows, ok = parse_int(f[4]); let offset, x = parse_int(f[7]); let size, y = parse_int(f[8]);
        if !x || !y || offset < 0 || size < 0 || size > 268435456 - offset { abort("invalid object region"); }
        if !ok || rows < -1 || rows > 2147483647 { abort("invalid table size"); }
        if rows >= 0 {
            if f[2] != "ok" || !source::valid_sha256(f[6]) || size == 0 || !source::valid_sha256(f[5]) || !contains(game::candidates(spec.name, spec.name, game_id, "English"), f[3]) { abort("invalid table binding"); }
            opened++;
        } else if f[2] != "missing" || f[3] != "-" || f[5].len > 0 || f[6].len > 0 || offset != 0 || size != 0 { abort("invalid missing table"); }
        inputs.push(Input { f[3], rows, f[2], f[5], f[6], offset, size });
    }
    var rules: const u8[:][7] = [""; 7];
    for path, i in paths {
        let f = split(lines[2 + specs.len + i], '\t');
        if f.len != 3 || f[0] != "rules" || f[1] != path || (f[2] != "-" && !source::valid_sha256(f[2])) { abort("invalid rule binding"); }
        rules[i] = f[2];
    }
    var archive: const u8[:] = manifest[..0]; var listing: const u8[:] = manifest[..0];
    if lines.len == base + 2 {
        let f = split(lines[base], '\t');
        if f.len != 6 || f[0] != "assets" || !source::valid_sha256(f[1]) || !source::valid_sha256(f[2]) { abort("invalid asset inventory"); }
        archive = f[1]; listing = f[2];
    }
    let info = Header { id, game_id, h[2], h[3], h[4], archive, listing, h[5], lines[1], checked - invalid, opened, manifest[lines[0].len + lines[1].len + 2..] };
    var graph = profiling::Graph {}; var ids = profiling::Identities {}; var index = storage::Index {};
    if need_graph {
        var raw = str("");
        if !read_object(root, info.graph, raw) || !unpack(raw, graph, ids) || !consistent(graph, ids, specs, inputs, info.links) { abort("invalid knowledge index"); }
    }
    var packed = str("");
    if assets && (archive.len == 0 || !read_object(root, archive, packed) || !mount_files(packed, index)) { abort("missing or corrupt mechanics archive; rebuild from indexed client"); }
    var v = View { graph, ids, specs, inputs, root, index, rules };
    F(v, info);
}
fn verify(v: View&, h: Header) {
    var fresh = profiling::Graph {}; var ids = profiling::Identities {}; var coverage = str("");
    let totals = reconstruct(v.root, v.specs, v.inputs, fresh, ids, coverage);
    if summary(totals) != h.summary || digest(coverage) != h.coverage || digest(pack(fresh, ids)) != h.graph { abort("knowledge rebuild differs"); }
    var existing = str(""); if !read_object(v.root, h.coverage, existing) { abort("missing or corrupt coverage"); }
    for hash in v.rules {
        if hash == "-" { continue; }
        var bytes = str(""); if !read_object(v.root, hash, bytes) { abort("missing or corrupt stat rules"); }
    }
    if h.archive.len > 0 {
        var files = str(""); var listing = str(""); var idx = storage::Index {};
        if !read_object(v.root, h.archive, files) || !mount_files(files, idx) || !read_object(v.root, h.listing, listing) { abort("missing or corrupt mechanics sources"); }
    }
    print("verified\t", h.generation, "\t", v.g.heads.len, "\t", h.links);
}
