namespace knowledge;
import gems from "../gems";
import formats from "../formats";
import game from "../game";
import storage from "../storage";
import source from "../source";
import profiling from "../profiling";
import os;
import std;
import json;
import dictionary;

struct Input { path: const u8[:], rows: i64, status: const u8[:], object: const u8[:] = "" }

// Read one table at a time. Establish all bounds before checking links so
// forward references, cycles and empty targets are independent of scan order.
fn inspect(root: u8[:], paths: const u8[:][:], index: storage::Index&, spec: game::TableSpec, store: Store? = null) -> Input {
    for path in paths {
        var bytes: u8[>..] = [];
        var present = false;
        if !storage::load_checked(root, path, index, bytes, present) {
            if present { return Input { path, -1, "unreadable" }; }
            continue;
        }
        let word = if ends_with(path, ".dat") { 4 } else { 8 };
        let fields = game::layout(spec.description, word);
        let t = game::open_dat(bytes, fields, word);
        if t.width == 0 { return Input { path, -1, "bad_layout" }; }
        if store { return Input { path, t.count, "ok", store.publish(bytes) }; }
        return Input { path, t.count, "ok" };
    }
    return Input { "-", -1, "missing" };
}

fn prop(field: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(field, key));
    return value;
}

struct Totals {
    records:  i64 = 0, columns: i64 = 0, unknown: i64 = 0, cells: i64 = 0,
    values:   i64 = 0, nulls: i64 = 0, elements: i64 = 0, malformed: i64 = 0,
    declared: i64 = 0, unavailable: i64 = 0, checked: i64 = 0, invalid: i64 = 0,
}

// Named targets are rare. Reopen only those, discarding the index after the
// source column. A non-unique or unreadable key cannot establish a single row.
fn named_index(root: u8[:], index: storage::Index&, input: Input, spec: game::TableSpec, name: u8[:], kind: game::Kind, keys: game::RowIndex&) -> bool {
    var bytes: u8[>..] = [];
    if !read_input(root, input, index, bytes) { abort(input.path); }
    let word = if ends_with(input.path, ".dat") { 4 } else { 8 };
    let columns = game::layout(spec.description, word);
    let table = game::open_dat(bytes, columns, word);
    if table.width == 0 || table.count != input.rows { abort(input.path); }
    let c = table.column(name);
    return !c.many && (c.kind == game::Kind.Text) == (kind == game::Kind.Text) && keys.build(table, c);
}

fn scan_input(root: u8[:], inputs: Input[:], index: storage::Index&, specs: game::TableSpec[:], pos: i64, positions: dictionary<const u8[:], i64>&, totals: Totals&, graph: profiling::Graph?, examples: profiling::Example[>..]?, suggest: bool = false, spans: profiling::Payload[>..]? = null, ids: profiling::Identities? = null, report: u8[:] = "", coverage: u8[>..]? = null) {
    let input = inputs[pos];
    let spec = specs[pos];
    var bytes: u8[>..] = [];
    if !read_input(root, input, index, bytes) { abort(input.path); }
    let word = if ends_with(input.path, ".dat") { 4 } else { 8 };
    let columns = game::layout(spec.description, word);
    let t = game::open_dat(bytes, columns, word);
    if t.width == 0 || t.count != input.rows { abort(input.path); }
    if ids { collect_ids(ids, t); }
    totals.records += t.count;
    totals.columns += t.columns.len;
    totals.cells += t.count * t.columns.len;
    let raw = storage::headers(spec.header);
    let headers = split(raw, 0);
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let fields, err = json::parse(headers[0], nodes, decoded);
    guard fields else { abort(err); }
    var i = 0;
    json::each(fields) { field =>
        let c = t.columns[i]; i++;
        if prop(field, "name") != c.name || prop(field, "type") != c.encoding { abort(spec.name); }
        let target = prop(field, "key");
        let offset, ok = json::as_i64(json::member(field, "key_offset"));
        var rows = -1;
        var link: const u8[:] = "none";
        let key = prop(field, "key_id");
        var keys = game::RowIndex {};
        if target.len > 0 {
            totals.declared++;
            let dest = positions.get(target);
            link = "unavailable";
            if dest && inputs[dest].rows >= 0 && ok {
                if key.len == 0 { link = if offset == 0 { "row" } else { "offset" }; }
                else if named_index(root, index, inputs[dest], specs[dest], key, c.kind, keys) { link = "named"; }
                if link != "unavailable" {
                    rows = inputs[dest].rows;
                    if graph { graph.relation(pos, dest, i - 1); }
                }
            }
            if rows < 0 { totals.unavailable++; }
        } else if c.kind == game::Kind.Ref { link = "unbound"; }
        let p = if link == "named" { profiling::profile(t, c, rows, 0, keys, graph, spans, i - 1) }
                else { profiling::profile(t, c, rows, offset, null, graph, spans, i - 1) };
        if examples && link == "row" && c.kind == game::Kind.Ref {
            let dest = positions.get(target);
            guard dest else { abort(target); }
            examples.push(profiling::Example { pos, i - 1, dest, c.element == word, p.low, p.high, p.distinct, p.malformed });
        }
        if examples && suggest && link == "unbound" {
            examples.push(profiling::Example { pos, i - 1, -1, c.element == word, p.low, p.high, p.distinct, p.malformed });
        }
        if starts_with(c.name, "Unknown") { totals.unknown++; }
        if c.many { totals.elements += p.values + p.nulls; }
        totals.values += p.values;
        totals.nulls += p.nulls;
        totals.malformed += p.malformed;
        totals.checked += p.checked;
        totals.invalid += p.invalid;
        if coverage {
            format(coverage, "coverage\t", kind_of(spec.name), "\t", i - 1, "\t", c.name, "\t", link, "\t", target, "\t", p.values, "\t", p.nulls, "\t", p.checked - p.invalid, "\t", p.invalid, "\t", p.malformed, "\t", p.first_invalid, "\t", p.first_element, "\t", p.unmatched_blank, "\t", c.encoding, "\t", p.distinct, "\t", p.peak, "\n");
        } else if report.len > 0 {
            if report == "coverage" || (report == "unresolved" && (link == "unavailable" || link == "unbound" || p.invalid > 0 || p.malformed > 0)) {
                print("coverage\t", kind_of(spec.name), "\t", i - 1, "\t", c.name, "\t", link, "\t", target, "\t", p.values, "\t", p.nulls, "\t", p.checked - p.invalid, "\t", p.invalid, "\t", p.malformed, "\t", p.first_invalid, "\t", p.first_element, "\t", p.unmatched_blank);
            }
        } else {
            print("column\t", spec.name, "\t", c.name, "\t", c.encoding, "\t", link, "\t", target,
                "\t", p.values, "\t", p.nulls, "\t", p.distinct, "\t", p.empty_lists, "\t", p.malformed,
                "\t", p.checked, "\t", p.invalid, "\t", p.first_invalid, "\t", p.first_element, "\t", p.first_value, "\t", rows,
                "\t", key, "\t", offset, "\t", p.peak, "\t", p.low, "\t", p.high, "\t", p.zeros, "\t", p.minus_ones, "\t", p.blank, "\t", p.normal_f32);
        }
    };
    if i != t.columns.len { abort(spec.name); }
    if spans {
        let limit = t.data.len - t.base;
        let coverage = profiling::audit(spans, limit) { left, right =>
            let label = if left.end > right.start { "collision" } else { "gap" };
            print(label, "\t", spec.name, "\t", if left.column < 0 { "-" } else { columns[left.column].name }, "\t", left.row, "\t", left.element,
                "\t", left.start, "\t", left.end, "\t", if right.column < 0 { "-" } else { columns[right.column].name }, "\t", right.row, "\t", right.element,
                "\t", right.start, "\t", right.end);
        };
        print("payload\t", spec.name, "\t", limit - 8, "\t", spans.len, "\t", coverage.shared,
            "\t", coverage.overlaps, "\t", coverage.unclaimed);
    }
}

// Use only scalar Id fields explicitly declared unique, not schema_key's
// convenience fallback or an inferred relationship from either snapshot.
fn unique_id(spec: game::TableSpec) -> bool {
    let raw = storage::headers(spec.header);
    let parts = split(raw, 0);
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let fields, err = json::parse(parts[0], nodes, decoded);
    guard fields else { abort(err); }
    var unique = false;
    json::each(fields) { field =>
        if prop(field, "name") == "Id" && prop(field, "key").len == 0 {
            let flag, ok = json::as_bool(json::member(field, "unique"));
            unique = ok && flag;
        }
    };
    return unique;
}

struct Span { start: i64 = 0, end: i64 = 0, same: i64 = -1, from: i64 = 0, until: i64 = 0 }
root struct History {
    mapping: i32[>..]             = [], ends: i64[>..] = [],
    moves:   profiling::Move[>..] = [], spans: Span[>..] = [],
    stable:  i32[>..]             = [],
}

// A negative target means a scalar (-1) or an unsupported key (-2).
struct IdentityField { unique: bool, target: i64 }
fn identities(spec: game::TableSpec, specs: game::TableSpec[:], only_unique: bool = true) -> IdentityField[>..] {
    let raw = storage::headers(spec.header);
    let parts = split(raw, 0);
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let fields, err = json::parse(parts[0], nodes, decoded);
    guard fields else { abort(err); }
    var out: IdentityField[>..] = [];
    json::each(fields) { field =>
        let unique, ok = json::as_bool(json::member(field, "unique"));
        let key = prop(field, "key");
        var target = -1;
        if key.len > 0 {
            target = -2;
            let offset, valid = json::as_i64(json::member(field, "key_offset"));
            if (unique || !only_unique) && valid && offset == 0 && prop(field, "key_id").len == 0 {
                for s, i in specs { if s.name == key { target = i; break; } }
            }
        }
        out.push(IdentityField { ok && unique, target });
    };
    return out;
}

fn anchor_start(h: History&, i: i64) -> i64 { if i == 0 { 0 } else { h.ends[i - 1] } }

// Blind controls use the same eligibility rules but never the held Id. Only
// declared Id joins can anchor a foreign key; no recursion or self-bootstrap.
fn alternative(h: History&, anchors: History&, pos: i64, specs: game::TableSpec[:], inputs: Input[:],
               previous: game::TableSpec, old: game::Table&, now: game::Table&, control: bool) -> profiling::Alignment, bool {
    let spec = specs[pos];
    let before = identities(previous, specs);
    let after = identities(spec, specs);
    var best = profiling::Alignment {};
    var selected: i32[>..] = [];
    var label = -1;
    var strategy: const u8[:] = "";
    var conflict = false;
    for c, i in now.columns {
        if c.many || (control && c.name == "Id") { continue; }
        var j = 0;
        while j < old.columns.len && old.columns[j].name != c.name { j++; }
        if j == old.columns.len || old.columns[j].encoding != c.encoding { continue; }
        let target = after[i].target;
        if target == -2 || target != before[j].target || target == pos { continue; }
        let declared = before[j].unique && after[i].unique;
        if !declared && (c.kind != game::Kind.Text || (!control && c.name != "Id")) { continue; }
        var guess: i32[>..] = [];
        var result = profiling::Alignment {};
        var method: const u8[:] = if declared { "unique" } else if c.name == "Id" { "observed_id" } else { "text" };
        if target >= 0 {
            let from = anchors.anchor_start(target);
            let end = anchors.ends[target];
            if !declared || from == end { continue; }
            let anchor = profiling::Anchor { anchors.mapping[from..end], inputs[target].rows };
            result = profiling::align(old, now, guess, c.name, anchor);
            method = "foreign";
        } else {
            result = profiling::align(old, now, guess, c.name);
        }
        if !result.valid || !profiling::usable(old.count - result.removed, min(old.count, now.count)) { continue; }
        if control {
            if method == "text" && profiling::metadata_paths(old, old.columns[j]) && profiling::metadata_paths(now, c) { method = "metadata"; }
            let truth = anchors.mapping[anchors.anchor_start(pos)..anchors.ends[pos]];
            let score = profiling::agreement(truth, guess);
            print("blind_id\t", spec.name, "\t", c.name, "\t", method, "\t", score.retained, "\t", score.predicted,
                "\t", score.correct, "\t", score.moved, "\t", score.recovered);
            continue;
        }
        if best.valid {
            if selected[..] != guess[..] { conflict = true; }
            continue;
        }
        selected.append(guess);
        label = i; strategy = method; best = result;
    }
    if control || !best.valid || conflict { return profiling::Alignment {}, false; }
    print("alternate_id\t", spec.name, "\t", now.columns[label].name, "\t", strategy);
    h.mapping.append(selected);
    return best, strategy == "foreign";
}

// Only declared, independently validated Id joins can seed a semantic diff.
root struct Patch {
    review_seeds: i32[>..]  = [],
    quality_ok:   bool      = false, quality: i32[>..] = [],
    poe2:         bool      = false, nodes: dictionary<u32, bool> = dictionary<u32, bool> {}, levels: bool[>..] = [], sets: bool[>..] = [],
    owners:       i32[>..]  = [],
    ready:        bool[>..] = [], seeds: i32[>..] = [], bases: i32[>..] = [],
    added:        i64       = 0, removed: i64 = 0, edited: i64 = 0, moved: i64 = 0,
    values:       i64       = 0, links: i64 = 0, opaque: i64 = 0, skipped: i64 = 0,
}

fn cell_json(t: game::Table&, row: i64, c: game::Column) -> u8[>..] {
    var out: u8[>..] = [];
    let cells, ok = t.values(row, c);
    if !ok { out.append("null"); return out; }
    if c.many { out.push('['); }
    for i in cells.count {
        if i > 0 { out.push(','); }
        if cells.kind == game::Kind.Text {
            let text, valid = t.string_at(cells.integer(i));
            if valid { json::format_string(out, text); } else { out.append("null"); }
        } else if cells.missing(i) { out.append("null"); }
        else if cells.kind == game::Kind.Float {
            let n, valid = cells.number(i);
            json::format_number(out, n);
        } else if cells.kind == game::Kind.Unsigned { format(out, cells.integer(i) as! u64); }
        else { format(out, cells.integer(i)); }
    }
    if c.many { out.push(']'); }
    return out;
}

fn schema_changes(previous: game::TableSpec, spec: game::TableSpec) {
    if previous.description == spec.description { return; }
    let before = game::layout(previous.description, 8);
    let after = game::layout(spec.description, 8);
    for c in after {
        var prior: const u8[:] = "";
        for field in before { if field.name == c.name { prior = field.encoding; break; } }
        if prior != c.encoding { print("schema\t", spec.name, "\t", c.name, "\t", prior, "\t", c.encoding); }
    }
    for c in before {
        var found = false;
        for field in after { if field.name == c.name { found = true; break; } }
        if !found { print("schema\t", spec.name, "\t", c.name, "\t", c.encoding, "\t"); }
    }
}

fn diff_table(p: Patch&, anchors: History&, pos: i64, specs: game::TableSpec[:], inputs: Input[:],
              previous: game::TableSpec, old: game::Table&, now: game::Table&) {
    let spec = specs[pos];
    let map = anchors.mapping[anchors.anchor_start(pos)..anchors.ends[pos]];
    if map.len != old.count { abort("historical row count changed"); }
    var matched: bool[>..] = []; matched.resize(now.count, false);
    var edited:  bool[>..] = []; edited.resize(now.count, false);
    var visible: bool[>..] = []; visible.resize(now.count, false);
    for hit, row in map {
        if hit < 0 {
            p.removed++;
            print("removed\t", spec.name, "\t", row, "\t", cell_json(old, row, old.column("Id")));
        } else {
            matched[hit] = true;
            if row != hit { p.moved++; }
        }
    }
    let left = identities(previous, specs, false);
    let right = identities(spec, specs, false);
    for c, i in now.columns {
        var j = 0;
        while j < old.columns.len && old.columns[j].name != c.name { j++; }
        if j == old.columns.len || old.columns[j].encoding != c.encoding { continue; }
        let prior = old.columns[j];
        let opaque = profiling::placeholder(c.name);
        let relevant = !p.poe2 || !profiling::non_render_column(spec.name, c.name);
        let dest = right[i].target;
        if dest != left[j].target || dest == -2 || (dest == -1 && c.kind == game::Kind.Ref) ||
            (dest >= 0 && !p.ready[dest]) {
            print("unresolved\t", spec.name, "\t", c.name);
            p.skipped++; continue;
        }
        var target = profiling::Anchor { map, 0 };
        if dest >= 0 {
            target = profiling::Anchor { anchors.mapping[anchors.anchor_start(dest)..anchors.ends[dest]], inputs[dest].rows };
        }
        for hit, row in map {
            if hit < 0 { continue; }
            let delta = if dest >= 0 { profiling::compare_cell(old, row, prior, now, hit, c, target) }
                        else { profiling::compare_cell(old, row, prior, now, hit, c, null) };
            if delta == profiling::Delta.Same { continue; }
            if delta == profiling::Delta.Unknown {
                print("uncertain\t", spec.name, "\t", c.name, "\t", row, "\t", hit); continue;
            }
            if opaque { p.opaque++; }
            else {
                edited[hit] = true;
                if relevant { visible[hit] = true; }
                if dest >= 0 { p.links++; } else { p.values++; }
            }
            print(if opaque { "opaque" } else { "change" }, "\t", spec.name, "\t", c.name, "\t", row, "\t", hit, "\t",
                if dest >= 0 { specs[dest].name } else { "-" }, "\t", cell_json(now, hit, now.column("Id")),
                "\t", cell_json(old, row, prior), "\t", cell_json(now, hit, c));
        }
    }
    for found, row in matched {
        if found && !edited[row] { continue; }
        if found { p.edited++; } else { p.added++; }
        let node = p.bases[pos] + row as i32;
        p.seeds.push(node);
        if !found || visible[row] { p.review_seeds.push(node); }
        else { print("non_render_edit\t", spec.name, "\t", row); }
        print(if found { "edited" } else { "added" }, "\t", spec.name, "\t", row, "\t", cell_json(now, row, now.column("Id")));
    }
}

fn review(p: Patch&, g: profiling::Graph&, specs: game::TableSpec[:], inputs: Input[:], root: u8[:], index: storage::Index&, before: u8[:], previous: storage::Index&) {
    var depth: i32[>..] = []; depth.resize(g.heads.len, -1);
    for node in p.review_seeds { depth[node] = 0; }
    var reached = 0;
    g.impact_many(p.seeds, 2) { node, distance, via =>
        if p.review_seeds.len == p.seeds.len { depth[node] = distance as i32; }
        reached++;
        let i = g.owner(node); let j = g.owner(via);
        print("affected\t", distance, "\t", specs[i].name, "\t", node - g.bases[i], "\t", specs[j].name, "\t", via - g.bases[j]);
    };
    // A second traversal preserves alternate paths from relevant seeds even
    // when the first graph predecessor is a non-rendering edit.
    if p.review_seeds.len != p.seeds.len {
        g.impact_many(p.review_seeds, 2) { node, distance, via => depth[node] = distance as i32; };
    }
    if p.poe2 {
        for spec, i in specs {
            if spec.name != "Stats.dat" || inputs[i].rows < 0 { continue; }
            var bytes: u8[>..] = [];
            if !storage::load(root, inputs[i].path, index, bytes) { abort(inputs[i].path); }
            let word = if ends_with(inputs[i].path, ".dat") { 4 } else { 8 };
            let fields = game::layout(spec.description, word);
            let t = game::open_dat(bytes, fields, word);
            if t.width == 0 || t.count != inputs[i].rows { abort(inputs[i].path); }
            rule_inputs(g, specs, t, g.bases[i], depth, before, previous, root, index);
        }
        // Filter before supplemental ownership so a level or rule change
        // can still nominate the same variant through a different path.
        var tags = -1;
        for spec, i in specs { if spec.name == "GemTags.dat" { tags = i; } }
        for spec, i in specs {
            if spec.name != "GemEffects.dat" || inputs[i].rows <= 0 { continue; }
            for row in inputs[i].rows {
                let node = g.bases[i] + row;
                if p.quality_ok && profiling::indirect_tag_only(g, depth, node, tags) {
                    depth[node] = -1;
                    print("ignored_path\tGemEffects.dat\t", row, "\tGemTags.dat");
                }
            }
        }
        if !p.quality_ok { print("unresolved_input\tGrantedEffectQualityStats.dat"); }
        for node in p.quality { if depth[node] < 0 { depth[node] = 1; } }
        level_inputs(p, g, specs, inputs, depth);
    }
    var roots: i32[>..] = [];
    for spec, i in specs {
        let items = spec.name == "BaseItemTypes.dat";
        if inputs[i].rows < 0 || (!items && spec.name != "PassiveSkills.dat" && spec.name != "Mods.dat" &&
            spec.name != "GrantedEffects.dat" && spec.name != "GemEffects.dat") { continue; }
        var bytes: u8[>..] = [];
        if !storage::load(root, inputs[i].path, index, bytes) { abort(inputs[i].path); }
        let word = if ends_with(inputs[i].path, ".dat") { 4 } else { 8 };
        let fields = game::layout(spec.description, word);
        let t = game::open_dat(bytes, fields, word);
        if t.width == 0 || t.count != inputs[i].rows { abort(inputs[i].path); }
        let key = t.column("Id");
        if !items {
            let graph_id = t.column("PassiveSkillGraphId");
            for row in t.count {
                var d = depth[g.bases[i] + row];
                if p.poe2 && spec.name == "PassiveSkills.dat" && graph_id.encoding == "ushort" {
                    let cell = t.cells(row, graph_id);
                    if p.nodes.contains(cell.integer(0) as u32) {
                        if d < 0 { d = 1; }
                        print("tree_source\t", row, "\t", cell.integer(0));
                    }
                }
                if d >= 0 { roots.push(g.bases[i] + row as i32); print("review_source\t", spec.name, "\t", d, "\t", row, "\t", cell_json(t, row, key)); }
            }
            continue;
        }
        for owner in p.owners {
            let node = g.bases[i] + owner;
            if depth[node] < 0 { depth[node] = 1; }
        }
        for row in t.count {
            let d = depth[g.bases[i] + row];
            if d >= 0 { roots.push(g.bases[i] + row as i32); print("review_item\t", d, "\t", row, "\t", cell_json(t, row, t.column("Id")), "\t", cell_json(t, row, t.column("Name"))); }
        }
    }
    if p.poe2 { review_links(g, specs, roots); }
    print("diff_summary\tadded\t", p.added, "\tremoved\t", p.removed, "\tedited\t", p.edited, "\tmoved\t", p.moved,
        "\tvalues\t", p.values, "\tlinks\t", p.links, "\topaque\t", p.opaque, "\tunresolved_columns\t", p.skipped, "\taffected\t", reached);
}

struct Trace { before: i64, after: i64 }

// One structural hypothesis per table, independent of the requested shift.
// Never feed these guesses into graph edges, history anchors or patch edits.
fn structural_trace(q: Trace&, anchors: History&, pos: i64, specs: game::TableSpec[:], inputs: Input[:],
                    previous: game::TableSpec, old: game::Table&, now: game::Table&) {
    if min(old.count, now.count) < 3 { return; }
    let spec = specs[pos];
    let before = identities(previous, specs, false);
    let after = identities(spec, specs, false);
    var guess: i32[>..] = [];
    var first = -1; var second = -1;
    for c, i in now.columns {
        if c.name == "Id" || profiling::placeholder(c.name) { continue; }
        let target = after[i].target;
        if target >= 0 {
            if target == pos || c.encoding != "ref|out" || anchors.ends[target] == anchors.anchor_start(target) { continue; }
        } else if target != -1 || c.encoding != "int" { continue; }
        var j = 0;
        while j < old.columns.len && old.columns[j].name != c.name { j++; }
        if j == old.columns.len || before[j].target != target || old.columns[j].encoding != c.encoding { continue; }
        if first < 0 { first = i; if target < 0 { break; } }
        else { second = i; break; }
    }
    if first < 0 { return; }
    let a = now.columns[first];
    let other = if second >= 0 { now.columns[second].name } else { "-" };
    if after[first].target < 0 {
        let result = profiling::align(old, now, guess, a.name);
        if !result.valid { return; }
    } else {
        if second < 0 { return; }
        let b = now.columns[second];
        let k = after[first].target;
        let left = profiling::Anchor { anchors.mapping[anchors.anchor_start(k)..anchors.ends[k]], inputs[k].rows };
        let m = after[second].target;
        if m >= 0 {
            let right = profiling::Anchor { anchors.mapping[anchors.anchor_start(m)..anchors.ends[m]], inputs[m].rows };
            if !profiling::pair_join(old, now, a, b, left, right, guess) { return; }
        } else if !profiling::pair_join(old, now, a, b, left, null, guess) { return; }
    }
    var matched = 0;
    for hit in guess { if hit >= 0 { matched++; } }
    if !profiling::usable(matched, min(old.count, now.count)) { return; }
    let truth = anchors.mapping[anchors.anchor_start(pos)..anchors.ends[pos]];
    if truth.len > 0 {
        let score = profiling::agreement(truth, guess);
        print("structural_control\t", spec.name, "\t", a.name, "\t", other, "\t", score.predicted,
            "\t", score.correct, "\t", score.moved, "\t", score.recovered);
    } else {
        print("structural\t", spec.name, "\t", a.name, "\t", other, "\t", matched, "\t", old.count, "\t", now.count,
            "\t", profiling::trace_row(guess, q.before, q.after), "\t", if q.before < guess.len { guess[q.before] as i64 } else { -1 });
    }
}

fn compare_table(h: History&, root: u8[:], index: storage::Index&, input: Input, spec: game::TableSpec,
                 old_root: u8[:], old_index: storage::Index&, previous: game::TableSpec, paths: const u8[:][:],
                 examples: profiling::Example[:], start: i64, end: i64, pos: i64, specs: game::TableSpec[:],
                 inputs: Input[:], anchors: History?, quiet: bool, patch: Patch? = null, probe: Trace? = null) -> const u8[:] {
    var data: u8[>..] = [];
    for path in paths {
        var present = false;
        if !storage::load_checked(old_root, path, old_index, data, present) {
            if present { return "unreadable"; }
            continue;
        }
        let word = if ends_with(path, ".dat") { 4 } else { 8 };
        let columns = game::layout(previous.description, word);
        let old = game::open_dat(data, columns, word);
        if old.width == 0 { return "bad_layout"; }
        let declared = unique_id(previous) && unique_id(spec);
        if !declared && (!anchors || anchors.ends.len == 0) { return "no_unique_id"; }
        var bytes: u8[>..] = [];
        if !read_input(root, input, index, bytes) { abort(input.path); }
        let width = if ends_with(input.path, ".dat") { 4 } else { 8 };
        let fields = game::layout(spec.description, width);
        let now = game::open_dat(bytes, fields, width);
        if now.width == 0 || now.count != input.rows { abort(input.path); }
        if probe && anchors { structural_trace(probe, anchors, pos, specs, inputs, previous, old, now); }
        if patch && anchors {
            if patch.poe2 && spec.name == "GrantedEffectQualityStats.dat" {
                patch.quality_ok = quality_inputs(patch, anchors, specs, inputs, previous, spec, old, now);
            }
            if patch.poe2 && spec.name == "PassiveSkillTrees.dat" { tree_inputs(patch, old, now, old_root, root); }
            let sets = spec.name == "GrantedEffectStatSetsPerLevel.dat";
            if patch.poe2 && (sets || spec.name == "GrantedEffectsPerLevel.dat") {
                let field = if sets { "StatSet" } else { "GrantedEffect" };
                let target = if sets { "GrantedEffectStatSets.dat" } else { "GrantedEffects.dat" };
                let left = identities(previous, specs, false); let right = identities(spec, specs, false);
                var owner = -1; var valid = false;
                for c, i in old.columns { if c.name == field { owner = left[i].target; } }
                if owner >= 0 && specs[owner].name == target && patch.ready[owner] {
                    for c, i in now.columns {
                        if c.name != field || right[i].target != owner { continue; }
                        let base = profiling::Anchor { anchors.mapping[anchors.anchor_start(owner)..anchors.ends[owner]], inputs[owner].rows };
                        var edits: profiling::ComponentEdit[>..] = [];
                        if sets { valid = profiling::level_owners(old, now, base, patch.sets, true, edits); }
                        else { valid = profiling::level_owners(old, now, base, patch.levels, false, edits); }
                        if valid {
                            let level = now.column(if sets { "GemLevel" } else { "Level" });
                            for e in edits {
                                let c = now.columns[e.field]; let n = now.cells(e.after, level);
                                print("level_change\t", spec.name, "\t", e.owner, "\t", n.integer(0), "\t", c.name, "\t", e.before, "\t", e.after,
                                      "\t", cell_json(old, e.before, old.column(c.name)), "\t", cell_json(now, e.after, c));
                            }
                        }
                    }
                }
                if !valid { if sets { patch.sets.clear(); } else { patch.levels.clear(); } print("unresolved_input\t", spec.name); }
            }
            if profiling::component_fields(spec.name).len > 0 {
                let start_owner = patch.owners.len;
                let left = identities(previous, specs); let right = identities(spec, specs);
                var owner = -1;
                for c, i in old.columns { if c.name == "BaseItemType" { owner = left[i].target; } }
                var valid = false;
                if owner >= 0 && specs[owner].name == "BaseItemTypes.dat" && patch.ready[owner] {
                    for c, i in now.columns {
                        if c.name != "BaseItemType" || right[i].target != owner { continue; }
                        let base = profiling::Anchor { anchors.mapping[anchors.anchor_start(owner)..anchors.ends[owner]], inputs[owner].rows };
                        var edits: profiling::ComponentEdit[>..] = [];
                        valid = profiling::component_owners(spec.name, old, now, base, patch.owners, edits);
                        let names = words(profiling::component_fields(spec.name));
                        for e in edits {
                            let name = names[e.field];
                            print("component_change\t", spec.name, "\t", name, "\t", e.before, "\t", e.after, "\t", e.owner,
                                "\t", cell_json(old, e.before, old.column(name)), "\t", cell_json(now, e.after, now.column(name)));
                        }
                    }
                }
                for owner in patch.owners[start_owner..] { print("component_owner\t", spec.name, "\t", owner); }
                if !valid { print("unresolved_component\t", spec.name); }
            }
            if !patch.ready[pos] { return "no_safe_key"; }
            diff_table(patch, anchors, pos, specs, inputs, previous, old, now);
            return "aligned";
        }
        let base = h.mapping.len;
        var joined = profiling::Alignment {};
        var target_only = false;
        if anchors && anchors.ends.len > 0 {
            let control = anchors.ends[pos] > anchors.anchor_start(pos);
            let proposal, foreign = alternative(h, anchors, pos, specs, inputs, previous, old, now, control);
            if !declared { joined = proposal; target_only = foreign; }
        }
        if declared { joined = profiling::align(old, now, h.mapping); }
        if !declared && !joined.valid { return "no_safe_key"; }
        if !joined.valid { return "invalid_id"; }
        if quiet { return "aligned"; }
        print("identity\t", spec.name, "\t", old.count, "\t", now.count, "\t", joined.added, "\t", joined.removed, "\t", joined.moved);
        // An outgoing declaration supplied this join. Do not feed it back
        // into blind prediction of any outgoing relationship of this source.
        if target_only { return "target_only"; }
        for i in start..end {
            let x = examples[i];
            if x.local || x.malformed != 0 || x.distinct == 0 || x.low < 0 { continue; }
            let first = h.moves.len;
            let from = h.stable.len;
            let same = profiling::changes(old, now, fields[x.column], h.mapping[base..], h.moves, h.stable);
            h.spans[i] = Span { first, h.moves.len, same, from, h.stable.len };
        }
        return "aligned";
    }
    return "missing";
}

fn history(h: History&, id: i64, a: u8[:][:], index: storage::Index&, inputs: Input[:], specs: game::TableSpec[:],
           paths: const u8[:][:], ends: i64[:], examples: profiling::Example[:], graph: profiling::Graph? = null, probe: Trace? = null) {
    let old = game::catalog(id, a[5]);
    var positions = dictionary<const u8[:], i64> {};
    for s, i in old { positions.insert(s.name, i); }
    var previous = storage::Index {};
    if !storage::index_data(a[6], paths, previous) { abort("invalid historical index"); }
    print("previous\t", id, "\t", a[5], "\t", game::layout_digest_for(id, a[5]));
    var anchors = History {};
    var patch = Patch { poe2: id == 2 };
    if graph { patch.bases.append(graph.bases); }
    if graph || a[4] == "trace" || a[4] == "identify" || a[4] == "suggest" || a[4] == "investigate" {
        var from = 0;
        for spec, i in specs {
            let pos = positions.get(spec.name);
            patch.ready.push(false);
            if pos && inputs[i].rows >= 0 && unique_id(spec) && unique_id(old[pos]) {
                let status = compare_table(anchors, a[3], index, inputs[i], spec, a[6], previous, old[pos], paths[from..ends[i]], examples, 0, 0, i, specs, inputs, null, true);
                patch.ready[i] = status == "aligned";
            }
            anchors.ends.push(anchors.mapping.len);
            from = ends[i];
        }
    }
    h.spans.resize(examples.len, Span {});
    var first = 0;
    var at = 0;
    for spec, i in specs {
        let start = at;
        while at < examples.len && examples[at].source == i { at++; }
        let pos = positions.get(spec.name);
        var status: const u8[:] = "not_catalogued";
        if inputs[i].rows < 0 { status = "current_unavailable"; }
        else if pos && graph {
            schema_changes(old[pos], spec);
            status = "no_safe_key";
            let supplemental = id == 2 && (profiling::component_fields(spec.name).len > 0 || spec.name == "PassiveSkillTrees.dat" ||
                spec.name == "GrantedEffectsPerLevel.dat" || spec.name == "GrantedEffectStatSetsPerLevel.dat" || spec.name == "GrantedEffectQualityStats.dat");
            if patch.ready[i] || supplemental {
                status = compare_table(h, a[3], index, inputs[i], spec, a[6], previous, old[pos], paths[first..ends[i]], examples, start, at, i, specs, inputs, anchors, false, patch);
            }
        } else if pos {
            status = compare_table(h, a[3], index, inputs[i], spec, a[6], previous, old[pos], paths[first..ends[i]], examples, start, at, i, specs, inputs, anchors, false, null, probe);
        }
        print("overlap\t", spec.name, "\t", status);
        h.ends.push(h.mapping.len);
        first = ends[i];
    }
    if graph { review(patch, graph, specs, inputs, a[3], index, a[6], previous); }
}

fn metrics(kind: u8[:], m: profiling::Metrics&) {
    print("recovery_summary\t", kind, "\tskipped\t", m.skipped, "\ttested\t", m.tested,
        "\ttightest\t", m.baseline, "\ttop1\t", m.first, "\ttop5\t", m.five,
        "\taccepted\t", m.accepted, "\twrong\t", m.wrong, "\tabstained\t", m.tested - m.accepted);
}

fn evaluate(examples: profiling::Example[:], specs: game::TableSpec[:], inputs: Input[:], h: History&) {
    var rows: i64[>..] = [];
    for input in inputs { rows.push(input.rows); }
    var augmented = profiling::Metrics {};
    var strong = 0; var correct = 0; var informative = 0;
    var external = profiling::Metrics {};
    var local = profiling::Metrics {};
    var at = 0;
    // Examples arrive grouped by source. Rebuild priors only once per fold.
    while at < examples.len {
        let source = examples[at].source;
        let prior = profiling::train(rows.len, examples, source);
        let fields = words(specs[source].description);
        while at < examples.len && examples[at].source == source {
            let x = examples[at]; at++;
            let g = if x.malformed != 0 { profiling::Guess {} }
                    else { profiling::predict(rows, prior, source, x.local, x.low, x.high, x.distinct) };
            let name, kind, ok = split_once(fields[x.column], ':');
            var span = Span {};
            var e = profiling::Evidence {};
            if h.ends.len > 0 && !x.local {
                span = h.spans[at - 1];
                if span.end > span.start {
                    e = profiling::movement(rows, h.ends, h.mapping, h.moves[span.start..span.end], source, x.high);
                }
            }
            let candidate = if e.accept { e.id } else { g.top[0].id };
            if candidate >= 0 && span.until > span.from {
                let begin = h.anchor_start(candidate);
                if h.ends[candidate] > begin {
                    let audit = profiling::counterexamples(h.mapping[begin..h.ends[candidate]], h.stable[span.from..span.until]);
                    print("control\t", specs[source].name, "\t", name, "\t", specs[candidate].name, "\t", audit.agree, "\t", audit.disagree, "\t", audit.unknown, "\t", audit.first, "\t", audit.expected);
                }
            }
            var names: const u8[:][5] = ["-"; 5];
            for i in min(g.candidates, 5) { names[i] = specs[g.top[i].id].name; }
            if x.target < 0 {
                let decision = if x.malformed != 0 { "malformed" } else if x.distinct == 0 { "empty" }
                    else if e.accept { "movement" } else if g.candidates == 0 { "no_fit" } else { "abstain" };
                print("suggestion\t", specs[source].name, "\t", name, "\t", decision, "\t", g.candidates,
                    "\t", span.same, "\t", span.end - span.start, "\t", if e.id < 0 { "-" } else { specs[e.id].name },
                    "\t", e.support, "\t", e.runner, "\t", names[0], "\t", names[1], "\t", names[2], "\t", names[3], "\t", names[4]);
                continue;
            }
            if x.local { local.record(x, g); } else { external.record(x, g); }
            if h.ends.len > 0 && !x.local {
                if span.end > span.start { informative++; }
                var combined = g;
                if e.accept {
                    strong++;
                    if e.id == x.target { correct++; }
                    combined.promote(e.id);
                }
                augmented.record(x, combined);
                if span.same >= 0 {
                    print("movement\t", specs[source].name, "\t", name, "\t", span.same, "\t", span.end - span.start,
                        "\t", if e.id < 0 { "-" } else { specs[e.id].name }, "\t", e.support, "\t", e.runner,
                        "\t", e.accept, "\t", specs[x.target].name);
                }
            }
            let decision = if x.malformed != 0 { "malformed" } else if x.distinct == 0 { "empty" }
                else if !g.accept { "abstain" } else if g.hit(x.target, 1) { "match" } else { "miss" };
            print("recovery\t", specs[source].name, "\t", name, "\t", specs[x.target].name,
                "\t", decision, "\t", g.candidates, "\t", g.hit(x.target, 1), "\t", g.hit(x.target, 5),
                "\t", names[0], "\t", names[1], "\t", names[2], "\t", names[3], "\t", names[4]);
        }
    }
    metrics("external", external);
    metrics("self", local);
    if h.ends.len > 0 {
        metrics("combined", augmented);
        print("movement_summary\tchanged\t", informative, "\taccepted\t", strong, "\tcorrect\t", correct);
    }
}

// Time exhaustive, in-memory lookups separately from client I/O and TSV output.
fn benchmark(g: profiling::Graph&, reverse: bool) {
    var digest: u64 = 0;
    let before = clock_ns();
    for node in g.heads.len {
        g.each(node, reverse) { e =>
            digest += (if reverse { e.src } else { e.dst }) as u64 + 1;
        };
    }
    let elapsed = clock_ns() - before;
    print("lookup\t", if reverse { "incoming" } else { "outgoing" }, "\t", g.heads.len, "\t", digest, "\t", elapsed);
}

fn query(g: profiling::Graph&, specs: game::TableSpec[:], inputs: Input[:], a: u8[:][:]) {
    if a[4] == "investigate" {
        let counts = g.dependencies();
        for r, id in g.relations {
            let d = counts[id];
            let fields = words(specs[r.source].description);
            let column, encoding, found = split_once(fields[r.column], ':');
            var row = -1; var element = -1; var target = -1;
            if d.first >= 0 {
                let e = g.edges[d.first];
                row = e.src - g.bases[r.source];
                element = e.element;
                target = e.dst - g.bases[r.target];
            }
            print("dependency\t", specs[r.source].name, "\t", column, "\t", specs[r.target].name,
                "\t", d.sources, "\t", d.occurrences, "\t", row, "\t", element, "\t", target);
        }
        return;
    }
    if a[4] == "graph" {
        benchmark(g, false);
        benchmark(g, true);
        return;
    }
    if a[4] == "edges" {
        for r, id in g.relations { print("relation\t", id, "\t", r.source, "\t", r.column, "\t", r.target); }
        for e in g.edges { print("edge\t", e.src, "\t", e.dst, "\t", e.rel, "\t", e.element); }
        return;
    }
    let row, ok = parse_int(a[6]);
    for spec, i in specs {
        if spec.name != a[5] { continue; }
        if !ok || row < 0 || row >= inputs[i].rows { abort("unavailable graph row"); }
        let node = g.bases[i] + row;
        if a[4] == "impact" {
            let hops, valid = parse_int(a[7]);
            if !valid || hops < 1 { abort("expected positive hop count"); }
            print("query\timpact\t", spec.name, "\t", row, "\t", hops);
            g.impact(node, hops) { hit, depth =>
                let owner = g.owner(hit);
                print("impact\t", depth, "\t", specs[owner].name, "\t", hit - g.bases[owner]);
            };
        } else {
            print("query\treferences\t", spec.name, "\t", row);
            // High-fan-in targets often repeat a source relation thousands of times.
            var labels: const u8[:][>..] = [];
            labels.resize(g.relations.len, "");
            for reverse in [false, true] {
                g.each(node, reverse) { e =>
                    let r = g.relations[e.rel];
                    if labels[e.rel].len == 0 {
                        let tokens = words(specs[r.source].description);
                        let name, encoding, found = split_once(tokens[r.column], ':');
                        labels[e.rel] = name;
                    }
                    print("reference\t", if reverse { "incoming" } else { "outgoing" }, "\t",
                        specs[r.source].name, "\t", e.src - g.bases[r.source], "\t", labels[e.rel], "\t", e.element,
                        "\t", specs[r.target].name, "\t", e.dst - g.bases[r.target]);
                };
            }
        }
        return;
    }
    abort("unknown graph table (use full catalog name including .dat)");
}

// Do not retain directory paths and uncatalogued payloads during the DAT scan.
fn discover(root: u8[:], id: i64, patch: u8[:], paths: const u8[:][:], index: storage::Index&) {
    var scan = storage::DirectoryScan { game_id: id, tables_only: true };
    if !storage::index_data(root, paths, index, -1, scan) { abort("invalid bundle index"); }
    print("build\t", id, "\t", patch, "\t", game::layout_digest_for(id, patch));
    var known = dictionary<u64, bool> {};
    for path in paths { known.insert(storage::key(path, index.seed), true); }
    for path in scan.paths {
        if (ends_with(path, ".datc64") || ends_with(path, ".dat64") || ends_with(path, ".dat")) && !known.contains(storage::key(path, index.seed)) {
            var data: u8[>..] = [];
            if storage::load(root, path, index, data) {
                let rows, width = profiling::shape(data);
                print("uncatalogued\t", path, "\t", data.len, "\t", rows, "\t", width);
            } else { print("uncatalogued\t", path, "\t-1\t-1\t-1"); }
        }
    }
}

// Use only the earlier catalog, even if the current layout is already known.
fn evolution(a: u8[:][:], specs: game::TableSpec[:], paths: const u8[:][:], ends: i64[:], index: storage::Index&) {
    var prior = storage::Index {};
    if !storage::index_data(a[6], paths, prior) { abort("invalid historical index"); }
    var first = 0;
    for spec, i in specs {
        let input = inspect(a[3], paths[first..ends[i]], index, spec);
        first = ends[i];
        if input.status != "bad_layout" { continue; }
        var before: u8[>..] = [];
        var after:  u8[>..] = [];
        if !storage::load(a[3], input.path, index, after) { abort(input.path); }
        let rows, width = profiling::shape(after);
        if !storage::load(a[6], input.path, prior, before) {
            print("unpaired\t", spec.name, "\t", width);
            continue;
        }
        let word = if ends_with(input.path, ".dat") { 4 } else { 8 };
        let fields = game::layout(spec.description, word);
        let old = game::open_dat(before, fields, word);
        var count = 0;
        profiling::evolve(old, after) { change =>
            count++;
            print("candidate\t", spec.name, "\t", change.offset, "\t", change.kind, "\t", change.matched,
                "\t", change.same, "\t", change.compared);
        };
        print("stride\t", spec.name, "\t", old.width, "\t", width, "\t", rows, "\t", count);
    }
}

fn profile_command(a: u8[:][:]) {
    if a.len == 9 && a[4] == "kg" && a[5] == "align" { align_shapes(a); return; }
    if a.len >= 6 && a[4] == "kg" && (a[5] == "history" || a[5] == "compare") { series(a); }
    else { run_profile(a); }
}

fn run_profile(a: u8[:][:], timeline: profiling::Timeline? = null, shapes: profiling::Shapes? = null) {
    let begin = clock_ns();
    let evolve = a.len == 7 && a[4] == "evolve";
    let diff = a.len == 7 && a[4] == "diff";
    let trace = a.len == 9 && a[4] == "trace";
    let historical = trace || (a.len == 7 && (diff || evolve || a[4] == "history" || a[4] == "identify" || a[4] == "suggest" || a[4] == "investigate"));
    let investigate = historical && a[4] == "investigate";
    let payload = a.len == 5 && a[4] == "payload";
    let kg = a.len >= 6 && a[4] == "kg";
    let report = if kg { a[5] } else { "" };
    let summary = report == "coverage" || report == "unresolved";
    let knowledge = kg && ((report == "pareto" && a.len == 9) || (report == "connect" && a.len >= 8 && a.len <= 70) || (report == "replay" && a.len == 11) || (shapes != null && report == "align") || (a.len == 6 && (summary || report == "facts" || report == "snapshot")) ||
        (a.len == 7 && contains(["assets", "inspect", "history", "compare", "sources"], report)) ||
        (a.len == 8 && contains(["rank", "mine", "via", "route", "candidates", "path", "impact", "explain", "motifs"], report)) ||
        ((a.len == 8 || a.len == 9) && report == "proof"));
    let mode_ok = knowledge || payload || historical || a.len == 4 || (a.len == 5 && (a[4] == "graph" || a[4] == "edges" || a[4] == "recover" || a[4] == "suggest")) ||
        (a.len == 7 && a[4] == "references") || (a.len == 8 && a[4] == "impact");
    if !mode_ok || (a[1] != "1" && a[1] != "2") || !source::valid_patch(a[2]) || !is_dir(a[3]) {
        abort("expected GAME (1 or 2), PATCH and existing client directory [kg facts|kg snapshot|kg coverage|kg unresolved|kg inspect ENTITY|kg sources ENTITY|kg history ENTITY PATCH ROOT ...|kg compare ENTITY GAME PATCH ROOT|kg rank ENTITY TARGET_TABLE|kg motifs SOURCE_TABLE TARGET_TABLE|kg proof ENTITY TARGET_TABLE [WITHDRAWN_MIDDLE]|kg replay STAT OLD_PATCH OLD_ROOT OLD_VALUE CURRENT_VALUE|kg align TABLE OLD_PATCH OLD_ROOT|kg mine TABLE COLUMN|kg via ENTITY TABLE|kg assets ENTITY|kg connect PASSIVE PASSIVE ...|kg pareto PASSIVE PASSIVE FLAG|kg route PASSIVE PASSIVE|kg candidates ITEM LEVEL|kg path ENTITY ENTITY|kg explain ENTITY COLUMN|kg impact ENTITY HOPS|payload|graph|edges|recover|evolve OLD_PATCH OLD_ROOT|trace OLD_PATCH OLD_ROOT OLD_ROW NEW_ROW|diff OLD_PATCH OLD_ROOT|investigate OLD_PATCH OLD_ROOT|history OLD_PATCH OLD_ROOT|identify OLD_PATCH OLD_ROOT|suggest [OLD_PATCH OLD_ROOT]|references TABLE ROW|impact TABLE ROW HOPS]");
    }
    let id = if a[1] == "1" { 1 } else { 2 };
    let root = a[3];
    let build = source::client_build(root, a[2]);
    if build.failed { abort(build.text); }
    if report == "replay" { replay_stat(a, id); return; }
    if historical {
        if !source::valid_patch(a[5]) || !game::at_least(a[2], a[5]) || game::at_least(a[5], a[2]) || !is_dir(a[6]) || a[3] == a[6] { abort("expected an older client build and directory"); }
        let prior = source::client_build(a[6], a[5]);
        if prior.failed { abort(prior.text); }
    }
    let specs = game::catalog(id, if evolve { a[5] } else { a[2] });
    if report == "mine" { mine(root, specs, id, a); return; }
    var paths: const u8[:][>..] = [];
    var names: u8[>..]          = [];
    var ends:  i64[>..]         = [];
    for spec in specs {
        for path in game::candidates(spec.name, spec.name, id, "English") {
            let pos = names.len;
            names.append(path);
            paths.push(names[pos..]);
        }
        ends.push(paths.len);
    }
    var index = storage::Index {};
    if (diff && id == 2) || report == "inspect" { paths.append(rule_paths()); }
    if kg {
        if !storage::index_data(root, paths, index) { abort("invalid bundle index"); }
        print("build\t", id, "\t", a[2], "\t", game::layout_digest_for(id, a[2]));
    } else { discover(root, id, a[2], paths, index); }
    if evolve {
        print("baseline\t", a[5], "\t", game::layout_digest_for(id, a[5]));
        evolution(a, specs, paths, ends, index);
        return;
    }
    var inputs: Input[>..] = [];
    var positions = dictionary<const u8[:], i64> {};
    var start = 0;
    for spec, i in specs {
        let input = inspect(root, paths[start..ends[i]], index, spec);
        inputs.push(input);
        positions.insert(spec.name, i);
        start = ends[i];
        if !kg || report == "coverage" || (summary && input.rows < 0) { print("table\t", spec.name, "\t", input.status, "\t", input.path, "\t", input.rows); }
    }
    if trace {
        let before, left = parse_int(a[7]); let after, right = parse_int(a[8]);
        if !left || !right || before < 0 || after < 0 { abort("expected non-negative row numbers"); }
        var h = History {};
        var empty: profiling::Example[>..] = [];
        let probe = Trace { before, after };
        history(h, id, a, index, inputs, specs, paths, ends, empty, null, probe);
        for spec, i in specs {
            if inputs[i].rows <= after { continue; }
            let map = h.mapping[h.anchor_start(i)..h.ends[i]];
            let status = if map.len == 0 { "unresolved" } else { profiling::trace_row(map, before, after) };
            let actual = if before < map.len { map[before] as i64 } else { -1 };
            print("trace\t", spec.name, "\t", before, "\t", after, "\t", status, "\t", actual);
        }
        return;
    }
    let recover = historical || (a.len == 5 && (a[4] == "recover" || a[4] == "suggest"));
    var ids = profiling::Identities {};
    let indexed = diff || investigate || (a.len > 4 && !recover && !payload && !summary);
    var examples: profiling::Example[>..] = [];
    var graph = profiling::Graph {};
    if indexed {
        for input in inputs { graph.table(max(input.rows, 0)); }
    }
    var totals = Totals {};
    var count = 0;
    for input, i in inputs {
        if input.rows < 0 { continue; }
        if kg {
            if summary { scan_input(root, inputs, index, specs, i, positions, totals, null, null, false, null, null, report); }
            else { scan_input(root, inputs, index, specs, i, positions, totals, graph, null, false, null, ids, report); }
        } else if investigate {
            var spans: profiling::Payload[>..] = [];
            scan_input(root, inputs, index, specs, i, positions, totals, graph, examples, true, spans);
        } else if indexed { scan_input(root, inputs, index, specs, i, positions, totals, graph, null); }
        else if payload {
            var spans: profiling::Payload[>..] = [];
            scan_input(root, inputs, index, specs, i, positions, totals, null, null, false, spans);
        }
        else if recover { scan_input(root, inputs, index, specs, i, positions, totals, null, examples, a[4] == "suggest"); }
        else { scan_input(root, inputs, index, specs, i, positions, totals, null, null); }
        count++;
    }
    print("summary\trecords\t", totals.records, "\tcolumns\t", totals.columns, "\tunknown\t", totals.unknown,
        "\tcells\t", totals.cells, "\tvalues\t", totals.values, "\tnulls\t", totals.nulls, "\telements\t", totals.elements,
        "\tmalformed\t", totals.malformed, "\tdeclared\t", totals.declared, "\tunavailable\t", totals.unavailable,
        "\tchecked\t", totals.checked, "\tinvalid\t", totals.invalid);
    if indexed {
        let built = clock_ns();
        if graph.edges.len != totals.checked - totals.invalid || !graph.valid() { abort("inconsistent reference graph"); }
        let verified = clock_ns();
        let bytes = bytes_of(graph.bases).len + bytes_of(graph.heads).len + bytes_of(graph.relations).len + bytes_of(graph.edges).len;
        print("graph\t", graph.heads.len, "\t", graph.edges.len, "\t", bytes, "\t", built - begin, "\t", verified - built);
        if diff {
            var h = History {};
            history(h, id, a, index, inputs, specs, paths, ends, examples, graph);
        } else if kg {
            if ids.ends.len != graph.heads.len { abort("identity count"); }
            var view = View { graph, ids, specs, inputs, root, index };
            if shapes { view.shapes(view.required_table(a[6]), shapes); }
            else if report == "facts" { view.export_facts(""); }
            else if report == "snapshot" { view.export_facts(str(id, "@", a[2])); }
            else { view.investigate_entity(a, timeline); }
        } else { query(graph, specs, inputs, a); }
    }
    if recover && !diff {
        var h = History {};
        if historical { history(h, id, a, index, inputs, specs, paths, ends, examples); }
        evaluate(examples, specs, inputs, h);
    }
    print("end\t", count, "\t", specs.len);
}

fn read_tree(t: game::PassiveTree&, bytes: u8[:]) -> bool {
    var warnings: u8[>..] = [];
    fn group(id: i64, data: formats::PassiveGroup) {}
    let graph, error = formats::visit_passive_graph(bytes, warnings, group) { g, n =>
        let duplicate = t.ids.contains(n.skill);
        let links = t.node(n.skill);
        formats::psg_edges(n) { e => t.connect(links, e.target, duplicate); };
    };
    if error.len != 0 || warnings.len != 0 { return false; }
    t.complete();
    return true;
}

fn tree_inputs(p: Patch&, old: game::Table&, now: game::Table&, before: u8[:], after: u8[:]) {
    var map: i32[>..] = [];
    let joined = profiling::align(old, now, map);
    if !joined.valid { print("unresolved_input\tPassiveSkillTrees.dat"); return; }
    if joined.added + joined.removed + joined.moved > 0 { print("unresolved_input\ttree_membership_or_order"); }
    var store: u8[>..] = [];
    fn paths(t: game::Table&, idx: storage::Index&, root: u8[:]) -> const u8[:][>..] {
        var names: const u8[:][>..] = [];
        let graph = t.column("PassiveSkillGraph");
        for row in t.count {
            let name, ok = t.text(row, graph);
            if !ok || name.len == 0 { return []; }
            let at = store.len; store.append(name); store.append(".psg"); names.push(store[at..]);
        }
        if !storage::index_data(root, names, idx) { return []; }
        return names;
    }
    var prior = storage::Index {}; var current = storage::Index {};
    let a = paths(old, prior, before); let b = paths(now, current, after);
    if a.len != old.count || b.len != now.count { print("unresolved_input\tPassiveSkillGraph"); return; }
    for hit, row in map {
        if hit < 0 { continue; }
        var x: u8[>..] = []; var y: u8[>..] = [];
        var left = game::PassiveTree {}; var right = game::PassiveTree {};
        if !storage::load(before, a[row], prior, x) || !storage::load(after, b[hit], current, y) ||
           !read_tree(left, x) || !read_tree(right, y) {
            print("unresolved_input\tPassiveSkillTrees.dat\t", hit); continue;
        }
        fn check(id: u32) {
            let first = left.connections(id); let second = right.connections(id);
            if first[..] == second[..] { return; }
            p.nodes.insert(id, true);
            print("tree_input\t", row, "\t", hit, "\t", id);
        }
        for branch in left.rows { check(branch.id); }
        for branch in right.rows { if !left.ids.contains(branch.id) { check(branch.id); } }
    }
}

// Drop the large UTF-16 source before opening the other snapshot.
fn read_rules(root: u8[:], path: u8[:], index: storage::Index&, book: game::Descriptions&) -> bool {
    var raw: u8[>..] = [];
    return storage::load(root, path, index, raw) && book.index_utf16(path, raw, "English");
}

fn rule_inputs(g: profiling::Graph&, specs: game::TableSpec[:], t: game::Table&, base: i32, depth: i32[:],
               before: u8[:], previous: storage::Index&, after: u8[:], index: storage::Index&) {
    let key = t.column("Id");
    for path in rule_paths() {
        var a = game::Descriptions {}; var b = game::Descriptions {};
        if !read_rules(before, path, previous, a) || !read_rules(after, path, index, b) {
            print("unresolved_input\t", path); continue;
        }
        for row in t.count {
            let id, ok = t.text(row, key);
            if !ok { print("unresolved_input\tStats.dat\t", row); continue; }
            if profiling::same_rules(a, b, game::stat_alias(id)) { continue; }
            g.each(base + row, true) { e =>
                let i = g.relations[e.rel].source;
                let table = specs[i].name;
                if table == "Mods.dat" || table == "PassiveSkills.dat" || table == "GrantedEffectStatSets.dat" {
                    if depth[e.src] < 0 { depth[e.src] = 1; }
                    print("rule_input\t", path, "\t", row, "\t", table, "\t", e.src - g.bases[i]);
                }
            };
        }
    }
}
fn rule_paths() -> const u8[:][7] {
    return ["Data/StatDescriptions/gem_stat_descriptions.csd", "Data/StatDescriptions/meta_gem_stat_descriptions.csd",
            "Data/StatDescriptions/atlas_stat_descriptions.csd", "Data/StatDescriptions/stat_descriptions.csd", "Data/StatDescriptions/passive_skill_stat_descriptions.csd",
            "Data/StatDescriptions/map_stat_descriptions.csd", "Data/StatDescriptions/monster_stat_descriptions.csd"];
}

// Follow only the two ownership steps, not arbitrary dependencies of effects.
fn level_inputs(p: Patch&, g: profiling::Graph&, specs: game::TableSpec[:], inputs: Input[:], depth: i32[:]) {
    fn propagate(table: u8[:], target: u8[:], changed: bool[:]) {
        for spec, i in specs {
            if spec.name != table || inputs[i].rows < 0 { continue; }
            for row in inputs[i].rows {
                let node = g.bases[i] + row;
                if row < changed.len && changed[row] {
                    print("level_input\t", table, "\t", row);
                    if depth[node] < 0 { depth[node] = 1; }
                }
                if depth[node] < 0 { continue; }
                g.each(node, true) { e =>
                    if specs[g.relations[e.rel].source].name == target && depth[e.src] < 0 { depth[e.src] = depth[node] + 1; }
                };
            }
        }
    }
    propagate("GrantedEffectStatSets.dat", "GrantedEffects.dat", p.sets);
    propagate("GrantedEffects.dat", "GemEffects.dat", p.levels);
}

fn quality_inputs(p: Patch&, h: History&, specs: game::TableSpec[:], inputs: Input[:], previous: game::TableSpec, spec: game::TableSpec, old: game::Table&, now: game::Table&) -> bool {
    var effects = -1; var stats = -1;
    for s, i in specs {
        if !p.ready[i] { continue; }
        if s.name == "GrantedEffects.dat" { effects = i; }
        if s.name == "Stats.dat" { stats = i; }
    }
    if effects < 0 || stats < 0 { return false; }
    for table, side in [old, now] {
        let fields = identities(if side == 0 { previous } else { spec }, specs, false);
        var checked = 0;
        for c, i in table.columns {
            if c.name == "GrantedEffect" && c.encoding == "ref|out" && fields[i].target == effects { checked++; }
            if (c.name == "Stats" || c.name == "AltStats") && c.encoding == "ref|list|ref|out" && fields[i].target == stats { checked++; }
            if (c.name == "StatsValuesPermille" || c.name == "AltStatValuesPermille") && c.encoding == "ref|list|int" { checked++; }
        }
        if checked != 5 { return false; }
    }
    let owners = profiling::Anchor { h.mapping[h.anchor_start(effects)..h.ends[effects]], inputs[effects].rows };
    let refs = profiling::Anchor { h.mapping[h.anchor_start(stats)..h.ends[stats]], inputs[stats].rows };
    var edits: profiling::ComponentEdit[>..] = [];
    if !profiling::quality_edits(old, now, owners, refs, edits) { return false; }
    for e in edits {
        p.quality.push(p.bases[effects] + e.owner);
        if e.field < 0 { print("quality_input\t", e.owner, "\t", e.before, "\t", e.after); continue; }
        let c = now.columns[e.field];
        print("quality_change\t", e.owner, "\t", e.before, "\t", e.after, "\t", c.name, "\t", cell_json(old, e.before, old.column(c.name)), "\t", cell_json(now, e.after, c));
    }
    return true;
}

fn review_links(g: profiling::Graph&, specs: game::TableSpec[:], roots: i32[>..]&) {
    // Include secondary skills even when only their parent variant was seeded.
    var seen = dictionary<i32, bool> {};
    for node in roots { seen.insert(node, true); }
    for i in roots.len {
        let node = roots[i];
        if specs[g.owner(node)].name != "GemEffects.dat" { continue; }
        g.each(node, false) { e =>
            if specs[g.relations[e.rel].target].name == "GrantedEffects.dat" && seen.insert(e.dst, true) { roots.push(e.dst); }
        };
    }
    var names: const u8[:][>..] = [];
    for r in g.relations {
        let fields = words(specs[r.source].description);
        let column, rest, ok = split_once(fields[r.column], ':');
        names.push(column);
    }
    g.neighborhood(roots) { e =>
        let r = g.relations[e.rel];
        print("review_link\t", specs[r.source].name, "\t", e.src - g.bases[r.source], "\t", names[e.rel], "\t", e.element,
              "\t", specs[r.target].name, "\t", e.dst - g.bases[r.target]);
    };
}
