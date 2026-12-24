// Canonical UTF-8 for gem source reports. Keep the key order explicit so
// the source digest is independent of the enclosing report and destination.
import std;
import json;
import game from "./game";
import .gems.source_archive;

struct ReportJson { out: u8[>..]&, depth: i64 = 0, first: bool = true }

fn newline(j: ReportJson&) {
    j.out.push('\n');
    j.out.push_n(' ', 2 * j.depth);
}

fn slot(j: ReportJson&, key: u8[:] = "") {
    if !j.first { j.out.push(','); }
    if j.depth > 0 { j.newline(); }
    if key.len > 0 { json::format_key(j.out, key); j.out.push(' '); }
    j.first = false;
}

fn group<F>(j: ReportJson&, key: u8[:], open: u8, close: u8) {
    j.slot(key);
    j.out.push(open);
    j.first = true;
    j.depth++;
    F();
    j.depth--;
    if !j.first { j.newline(); }
    j.out.push(close);
    j.first = false;
}

fn object<F>(j: ReportJson&, key: u8[:] = "") { j.group(key, '{', '}', F); }
fn array<F>(j: ReportJson&, key: u8[:] = "") { j.group(key, '[', ']', F); }

fn prop(j: ReportJson&, key: u8[:], value: u8[:]) {
    j.slot(key);
    json::format_string(j.out, value);
}

fn prop(j: ReportJson&, key: u8[:], value: i64) {
    j.slot(key);
    json::format_int(j.out, value);
}

fn numbers(j: ReportJson&, key: u8[:], values: i64[:]) {
    j.array(key) { for n in values { j.prop("", n); } };
}

fn physical_field(j: ReportJson&, ref: ArchiveRef, col: game::Column&) {
    let table .= ref.table.data;
    let values, ok = table.values(ref.row, col);
    if !ok { fail(str("Invalid ", ref.table.name, " field ", col.name, " at row ", ref.row, ".")); }
    if col.many {
        j.array(col.name) {
            for i in values.count {
                j.slot();
                json_value(j.out, table, values, i, ref.table.name, ref.row, col.name);
            }
        };
    } else {
        j.slot(col.name);
        // Inspection uses resolved enum values, unlike raw table export.
        if ref.table.name == "GemEffects" && col.name == "ItemColor" && game::enum_name("GEM_STYLES", values.integer(0), 2).len == 0 {
            j.out.append("null");
        } else { json_value(j.out, table, values, 0, ref.table.name, ref.row, col.name); }
    }
}

fn reference(j: ReportJson&, key: u8[:], ref: ArchiveRef) {
    j.object(key) {
        for col in ref.table.identity { j.physical_field(ref, col); }
        j.prop("row", ref.row);
        j.prop("table", str(ref.table.name, ".dat64"));
    };
}

fn resolved_cell(j: ReportJson&, key: u8[:], link: ArchiveLink&, pos: i64) {
    if !link.valid_link(pos) { j.slot(key); j.out.append("null"); return; }
    j.reference(key, ArchiveRef { link.target, link.values.integer(pos) });
}

fn source_record(j: ReportJson&, row: ArchiveRecord&) {
    j.object() {
        j.object("fields") { for col in row.ref.table.columns { j.physical_field(row.ref, col); } };
        j.reference("ref", row.ref);
        j.object("resolved") {
            for &link in row.links {
                if link.many { j.array(link.name) { for i in link.values.count { j.resolved_cell("", link, i); } }; }
                else { j.resolved_cell(link.name, link, 0); }
            }
        };
    };
}

fn source_diagnostic(j: ReportJson&, event: ArchiveDiagnostic..&) {
    j.object() {
        match event {
            Unresolved e => { j.reference("row", e.row); j.prop("unresolved", e.column); },
            Command e => { j.reference("unresolved_command", e.row); },
            Lengths e => {
                j.object("array_lengths") {
                    if compare(e.left, e.right) < 0 { j.prop(e.left, e.a); j.prop(e.right, e.b); }
                    else { j.prop(e.right, e.b); j.prop(e.left, e.a); }
                };
                j.reference("row", e.row);
            },
            Duplicates e => {
                j.object("duplicate_axis_keys") { j.numbers(e.column, e.keys); };
                j.reference("row", e.row);
            },
            Axes e => {
                j.numbers("effect_only_levels", e.timing);
                j.numbers("primary_set_only_levels", e.primary);
                j.reference("row", e.row);
            },
            Outside e => { j.numbers("outside_legacy_rows", e.keys); j.reference("row", e.row); },
        }
    };
}

fn source_json(archive: GemArchive&) -> u8[>..] {
    // Order references, leaving the client's physical rows and variant
    // order untouched. No general-purpose JSON tree or intermediate copy.
    var ordered: (ArchiveRecord&)[>..] = [];
    for &record in archive.rows { ordered.push(record); }
    sort(ordered) { a, b =>
        let cmp = compare(a.ref.table.name, b.ref.table.name);
        cmp < 0 || (cmp == 0 && a.ref.row < b.ref.row)
    };
    var out: u8[>..] = [];
    var j = ReportJson { out };
    j.object() {
        j.array("commands") {
            for &pair in archive.commands {
                j.object() { j.reference("action", pair.action); j.reference("command", pair.command); };
            }
        };
        j.array("diagnostics") { for event in archive.diagnostics { j.source_diagnostic(event); } };
        j.reference("item", archive.rows[0].ref);
        j.object("tables") {
            var start = 0;
            while start < ordered.len {
                let name = ordered[start].ref.table.name;
                var stop = start + 1;
                while stop < ordered.len && ordered[stop].ref.table.name == name { stop++; }
                j.array(str(name, ".dat64")) { for row in ordered[start..stop] { j.source_record(row); } };
                start = stop;
            }
        };
        j.array("variants") { for variant in archive.variants { j.reference("", variant); } };
    };
    return out;
}

fn nested_json(j: ReportJson&, key: u8[:], text: u8[:]) {
    j.slot(key);
    var first = true;
    each_split(text, '\n') { line =>
        if !first { j.newline(); }
        first = false;
        j.out.append(line);
    };
}
