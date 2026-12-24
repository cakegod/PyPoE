namespace maintainer;
import game from "../game";
import source from "../source";
import std;
import json;
import dictionary;

struct WorldReference { from: i64, key: const u8[:], to: i64, encoding: const u8[:], alt: const u8[:] = "", optional: bool = false }
struct WorldField { table: i64, key: const u8[:], encoding: const u8[:] }
enum WorldTextState { Text, Null, Invalid }
fn world_text(table: game::Table&, row: i64, col: game::Column) -> u8[>..], WorldTextState {
    let cell = table.cells(row, col);
    if col.encoding != "ref|string" || cell.count != 1 { return str(""), WorldTextState.Invalid; }
    if cell.missing(0) { return str(""), WorldTextState.Null; }
    let value, ok = table.text(row, col);
    if !ok || !source::valid_utf8(value) || starts_with(value, [0xef as u8, 0xbb, 0xbf]) { return str(""), WorldTextState.Invalid; }
    return value, WorldTextState.Text;
}
struct RawLineagePair { table: i64, refs: const u8[:], values: const u8[:], target: i64, relation: const u8[:] }
struct RawLineageSpec {
    names:        const (const u8[:])[:], kinds: const (const u8[:])[:], references: const WorldReference[:],
    fields:       const WorldField[:], identities: const i64[:], pairs: const RawLineagePair[:], sparse_from: i64,
    filter_table: i64 = -1, filter_key: const u8[:] = "",
}
fn raw_lineage_row(kinds: const (const u8[:])[:], table: i64, row: i64) -> u8[>..] { return str(kinds[table], "Row:", row); }
fn raw_lineage_key(table: i64, row: i64) -> i64 { return table * 1000000 + row; }
fn raw_lineage_emit(out: u8[>..]&, src: i64, loc: u8[:], entity: u8[:], key: u8[:], value: u8[:], detail: u8[:] = "", certainty: u8[:] = "raw") -> bool {
    let n = loc.len + entity.len + key.len + value.len + detail.len + certainty.len + 32;
    if out.len > topology_limit - n { return false; }
    format(out, src, "\t", loc, "\t", entity, "\t", key, "\t", value, "\t", detail, "\t", certainty, "\n"); return true;
}
fn raw_lineage_ref(table: game::Table&, row: i64, col: game::Column, target: i64) -> i64 {
    let xs = table.cells(row, col); if xs.count != 1 || xs.kind != game::Kind.Ref || xs.missing(0) { return -1; }
    let n = xs.integer(0); return if n >= 0 && n < target { n } else { -1 };
}
fn with_raw_lineage<F>(c: WorldLineageCapture, inputs: PassiveTopologyInput[:], s: RawLineageSpec) -> bool {
    if inputs.len != s.names.len || s.names.len != s.kinds.len || s.names.len == 0 || s.names.len > 64 || s.sparse_from < 0 || s.sparse_from > s.names.len ||
       c.build.len > 64 || !source::valid_patch(c.build) || !source::valid_sha256(c.layout_sha256) ||
       c.layout_sha256 != game::layout_digest_for(2, c.build) || c.language.len > 64 || !topology_text(c.language) { return false; }
    var total = 0; if !topology_inputs(inputs, total) { return false; }
    var manifest = str(world_sources_header); var rows = str(topology_rows_header); var valid = true;
    var columns: game::Column[>..] = []; var tables: game::Table[>..] = []; var row_count = 0;
    for name, i in s.names {
        if contains(s.names[..i], name) || !game_id_token(s.kinds[i]) || contains(s.kinds[..i], s.kinds[i]) { return false; }
        let at = topology_source_id(inputs, name); if at < 0 { return false; }
        let input = inputs[at]; let start = columns.len; columns.append(game::schema(2, c.build, name)); let table = game::open_dat(input.raw, columns[start..], 8);
        if table.width == 0 || table.count > 1000000 - row_count { return false; }
        row_count += table.count; tables.push(table);
        format(manifest, i, "\tDAT\t", name, "\t", input.raw.len, "\t", input.sha256, "\t", c.build, "\t", c.layout_sha256, "\t", c.language, "\tdeclared_client_bytes\n");
    }
    fn good_table(i: i64) -> bool { return i >= 0 && i < tables.len; }
    var filter: bool[>..] = [];
    if s.filter_table >= 0 {
        if !good_table(s.filter_table) { return false; }
        let t = tables[s.filter_table]; let col = t.column(s.filter_key); if col.encoding != "ref|out" { return false; }
        for row in t.count { let cell = t.cells(row, col); if cell.count != 1 { return false; } filter.push(!cell.missing(0)); }
    }
    fn selected(src: i64, row: i64) -> bool { return src != s.filter_table || filter[row]; }
    fn emit(src: i64, loc: u8[:], entity: u8[:], key: u8[:], value: u8[:], detail: u8[:] = "", certainty: u8[:] = "raw") {
        if valid { valid = raw_lineage_emit(rows, src, loc, entity, key, value, detail, certainty); }
    }
    fn literal(src: i64, loc: u8[:], entity: u8[:], key: u8[:], value: u8[:], detail: u8[:] = "", certainty: u8[:] = "raw") {
        emit(src, loc, entity, key, str("=", value), detail, certainty);
    }
    var wanted = dictionary<i64, bool> {};
    for ref in s.references {
        if !good_table(ref.from) || !good_table(ref.to) { return false; }
        let t = tables[ref.from]; let col = t.column(ref.key);
        if ref.optional && col.name.len == 0 {
            literal(ref.from, str("schema/", ref.key), str("DatTable:", s.names[ref.from]), ref.key, "unsupported_column", "no gate inference", "unresolved"); continue;
        }
        if (col.encoding != ref.encoding && col.encoding != ref.alt) || col.kind != game::Kind.Ref { return false; }
        for row in t.count {
            if !valid { return false; } if !selected(ref.from, row) { continue; }
            let entity = raw_lineage_row(s.kinds, ref.from, row); let loc = str(row, "/", ref.key);
            fn values(xs: game::Cells&) {
                if xs.kind != game::Kind.Ref { valid = false; return; }
                if xs.count == 0 { literal(ref.from, loc, entity, ref.key, "[]", "empty_list"); return; }
                for i in xs.count {
                    if !valid { return; }
                    let value = xs.integer(i); let at = if col.many { str(loc, "/", i) } else { copy(loc) };
                    if xs.missing(i) { literal(ref.from, at, entity, ref.key, "null", "null_ref"); }
                    else if value < 0 || value >= tables[ref.to].count { literal(ref.from, at, entity, ref.key, str(value), "out_of_range_ref", "unresolved"); }
                    else { if ref.to >= s.sparse_from { wanted.insert(raw_lineage_key(ref.to, value), true); }
                        emit(ref.from, at, entity, ref.key, raw_lineage_row(s.kinds, ref.to, value), "exact_raw_row_reference"); }
                }
            }
            if col.many { let xs, ok = t.list(row, col); if !ok { return false; } values(xs); }
            else { let xs = t.cells(row, col); if xs.count != 1 { return false; } values(xs); }
        }
    }
    for src in s.identities {
        if !good_table(src) { return false; } let t = tables[src]; let col = t.column("Id"); if col.encoding != "ref|string" { return false; }
        var names = str(""); var seen = dictionary<const u8[:], i64> {};
        for row in t.count {
            if !valid { return false; } if !selected(src, row) || (src >= s.sparse_from && !wanted.contains(raw_lineage_key(src, row))) { continue; }
            let value, status = world_text(t, row, col); let entity = raw_lineage_row(s.kinds, src, row); let loc = str(row, "/Id");
            if status == WorldTextState.Invalid || value.len > 4096 || !topology_text(value, true) { return false; }
            if status == WorldTextState.Null { literal(src, loc, entity, "Id", "null", "null_identity", "unresolved"); continue; }
            if value.len == 0 { literal(src, loc, entity, "Id", "", "anonymous_row", "unresolved"); continue; }
            emit(src, loc, entity, "Id", str(s.kinds[src], ":", value), "literal_id_not_uniqueness_claim");
            let prior = seen.get(value);
            if prior { emit(src, loc, entity, "duplicate Id", raw_lineage_row(s.kinds, src, prior), "same_observed_literal_identity", "unresolved"); }
            else { let at = names.len; names.append(value); seen.insert(names[at..], row); }
        }
    }
    for f in s.fields {
        if !good_table(f.table) { return false; } let t = tables[f.table]; let col = t.column(f.key);
        if col.encoding != f.encoding || !contains(["ref|string", "int", "bool", "ref|list|int"], f.encoding) { return false; }
        for row in t.count {
            if !valid { return false; } if !selected(f.table, row) || (f.table >= s.sparse_from && !wanted.contains(raw_lineage_key(f.table, row))) { continue; }
            let entity = raw_lineage_row(s.kinds, f.table, row); let loc = str(row, "/", f.key);
            if col.encoding == "ref|string" {
                let value, status = world_text(t, row, col); if status == WorldTextState.Invalid || value.len > 1048576 { return false; }
                if status == WorldTextState.Null { literal(f.table, loc, entity, f.key, "null", "null_text"); }
                else { var encoded = str("="); json::format_string(encoded, value); emit(f.table, loc, entity, f.key, encoded, "json_string"); } continue;
            }
            fn values(xs: game::Cells&) {
                if xs.kind != game::Kind.Signed && xs.kind != game::Kind.Flag { valid = false; return; }
                if xs.count == 0 { literal(f.table, loc, entity, f.key, "[]", "empty_list"); return; }
                for i in xs.count {
                    if !valid { return; } let value = xs.integer(i); let at = if col.many { str(loc, "/", i) } else { copy(loc) };
                    if col.encoding == "bool" && value != 0 && value != 1 { valid = false; return; }
                    if xs.missing(i) { literal(f.table, at, entity, f.key, "null", "null_scalar"); } else { literal(f.table, at, entity, f.key, str(value)); }
                }
            }
            if col.many { let xs, ok = t.list(row, col); if !ok { return false; } values(xs); }
            else { let xs = t.cells(row, col); if xs.count != 1 { return false; } values(xs); }
        }
    }
    for p in s.pairs {
        if !good_table(p.table) || !good_table(p.target) { return false; }
        var linked = false; var valued = false;
        for r in s.references { if r.from == p.table && r.to == p.target && r.key == p.refs && r.encoding == "ref|list|ref|out" { linked = true; } }
        for f in s.fields { if f.table == p.table && f.key == p.values && f.encoding == "ref|list|int" { valued = true; } }
        if !linked || !valued { return false; }
        let t = tables[p.table]; let rc = t.column(p.refs); let vc = t.column(p.values);
        for row in t.count {
            if !valid { return false; } if !selected(p.table, row) { continue; }
            let refs, ok = t.list(row, rc); let values, yes = t.list(row, vc); if !ok || !yes { return false; }
            let entity = raw_lineage_row(s.kinds, p.table, row);
            if refs.count != values.count { literal(p.table, str(row, "/", p.refs, ",", p.values), entity, str(p.relation, " shape"), str(refs.count, ":", values.count), "mismatched_parallel_lengths", "unresolved"); continue; }
            for i in refs.count {
                if !valid { return false; } let at = str(row, "/", p.refs, "/", i, ",", p.values, "/", i); let id = refs.integer(i);
                if refs.missing(i) || id < 0 || id >= tables[p.target].count || values.missing(i) { literal(p.table, at, entity, p.relation, str(i), "unresolved_ref_or_value", "unresolved"); }
                else { emit(p.table, at, entity, p.relation, raw_lineage_row(s.kinds, p.target, id), str("raw_value=", values.integer(i)), "derived_exact_slot"); }
            }
        }
    }
    return valid && F(manifest[..], rows, tables[..]);
}
