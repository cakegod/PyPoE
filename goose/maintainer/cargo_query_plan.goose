namespace maintainer;
import std;
import json;
import dictionary;
import source;
import profiling;

// This is a typed read-only query intent compiler, not a SQL parser. Source
// declarations, supplied lexical references and saved response observations
// describe different evidence levels. None authenticates live schema.
struct CargoOrder { owner: i32, field: const u8[:], descending: bool = false }
struct CargoOperand { owner: i32, field: const u8[:] }
struct CargoFilter {
    owner: i32, field: const u8[:], op: const u8[:], literal: json::Node? = null,
}
root struct CargoIntent {
    tables:  CargoAlias[>..]  = [], select: CargoColumn[>..] = [], joins: CargoJoin[>..] = [],
    filters: CargoFilter[>..] = [], order: CargoOrder[>..] = [], row_key: i32[>..] = [],
    limit:   i64              = 100, discover_limit: i64 = 128,
}
fn cargo_plan_object(n: json::Node?, keys: const u8[:][:]) -> bool {
    if !profiling::snapshot_visible(n) { return false; }
    guard n else { return false; }
    var child = n.first;
    while child {
        if !contains(keys, child.key) { return false; }
        child .= child.next;
    }
    return true;
}
fn cargo_plan_array(node: json::Node?, required: bool = false) -> bool {
    return if node { profiling::snapshot_array(node) } else { !required };
}
// SQL literals are generated, never escaped caller fragments. Refuse the
// small set that needs database-specific quoting or comment interpretation.
fn cargo_plan_literal(s: u8[:]) -> bool {
    if s.len > 1024 || !source::valid_utf8(s) || find(s, "--") >= 0 || find(s, "/*") >= 0 || find(s, "*/") >= 0 { return false; }
    for ch in s { if ch < 32 || ch == 127 || ch == '\'' || ch == '"' || ch == '\\' || ch == ';' || ch == '#' { return false; } }
    return true;
}
fn cargo_plan_join_equal(a: CargoJoin, b: CargoJoin) -> bool {
    return (a.lhs == b.lhs && a.rhs == b.rhs && a.lhs_field == b.lhs_field && a.rhs_field == b.rhs_field) ||
           (a.lhs == b.rhs && a.rhs == b.lhs && a.lhs_field == b.rhs_field && a.rhs_field == b.lhs_field);
}
fn cargo_parse_intent(root: json::Node?, p: CargoIntent&) -> bool {
    if !cargo_plan_object(root, ["tables", "select", "joins", "filters", "order", "row_key", "limit", "discover_limit"]) { return false; }
    let ts = json::member(root, "tables"); let ss = json::member(root, "select"); let js = json::member(root, "joins");
    let fs = json::member(root, "filters"); let os = json::member(root, "order"); let ks = json::member(root, "row_key");
    if !cargo_plan_array(ts, true) || !cargo_plan_array(ss) || !cargo_plan_array(js) || !cargo_plan_array(fs) || !cargo_plan_array(os) || !cargo_plan_array(ks) { return false; }
    guard ts else { return false; }
    for key in ["limit", "discover_limit"] {
        let n = json::member(root, key);
        if n { let value, ok = json::as_i64(n);
            if !ok || value < 1 || value > (if key == "limit" { 10000 } else { 512 }) { return false; }
            if key == "limit" { p.limit = value; } else { p.discover_limit = value; }
        }
    }
    var valid = true;
    json::each(ts) { node =>
        let table = change_text(node, "table"); let alias = change_text(node, "alias");
        if !cargo_plan_object(node, ["table", "alias"]) || !cidentifier(table) || !cidentifier(alias) || p.tables.len >= 16 { valid = false; }
        for known in p.tables { if wiki_equal_ci(known.alias, alias) { valid = false; } }
        if valid { p.tables.push(CargoAlias { table, alias }); }
    };
    if !valid { return false; }
    if ss { json::each(ss) { node =>
        let owner, field = cargo_qualified(p.tables, change_text(node, "field")); let alias = change_text(node, "as");
        if !cargo_plan_object(node, ["field", "as"]) || owner < 0 || !cidentifier(alias) || p.select.len >= 32 { valid = false; }
        for known in p.select { if wiki_equal_ci(known.label, alias) { valid = false; } }
        if valid { p.select.push(CargoColumn { owner as i32, field, alias }); }
    }; }
    if js { json::each(js) { node =>
        let lhs, lf = cargo_qualified(p.tables, change_text(node, "left")); let rhs, rf = cargo_qualified(p.tables, change_text(node, "right"));
        let join = CargoJoin { lhs as i32, lf, rhs as i32, rf };
        if !cargo_plan_object(node, ["left", "right"]) || lhs < 0 || rhs < 0 || lhs == rhs || p.joins.len >= 32 { valid = false; }
        for known in p.joins { if cargo_plan_join_equal(known, join) { valid = false; } }
        if valid { p.joins.push(join); }
    }; }
    if fs { json::each(fs) { node =>
        let owner, field = cargo_qualified(p.tables, change_text(node, "field")); let op = change_text(node, "op"); let literal = json::member(node, "value");
        if !cargo_plan_object(node, ["field", "op", "value"]) || owner < 0 || p.filters.len >= 32 ||
           !contains(["eq", "ne", "lt", "le", "gt", "ge", "is_null", "not_null"], op) { valid = false; }
        if op == "is_null" || op == "not_null" { if literal { valid = false; } }
        else {
            let text, is_text = json::as_string(literal); let number, is_number = json::as_i64(literal); let boolean, is_bool = json::as_bool(literal);
            if !literal || (!is_text && !is_number && !is_bool) ||
                (is_text && (!cargo_plan_literal(text) || (op != "eq" && op != "ne"))) ||
                (is_bool && op != "eq" && op != "ne") { valid = false; }
        }
        if valid { p.filters.push(CargoFilter { owner as i32, field, op, literal }); }
    }; }
    if os { json::each(os) { node =>
        let owner, field = cargo_qualified(p.tables, change_text(node, "field")); let direction = change_text(node, "direction");
        if !cargo_plan_object(node, ["field", "direction"]) || owner < 0 || !contains(["asc", "desc"], direction) || p.order.len >= 32 { valid = false; }
        for known in p.order { if known.owner == owner && known.field == field { valid = false; } }
        if valid { p.order.push(CargoOrder { owner as i32, field, direction == "desc" }); }
    }; }
    if ks { json::each(ks) { node =>
        let alias, ok = json::as_string(node); var at = -1;
        if ok { for col, i in p.select { if col.label == alias { at = i; break; } } }
        if at < 0 || p.row_key.len >= 16 || contains(p.row_key, at as i32) { valid = false; }
        if valid { p.row_key.push(at as i32); }
    }; }
    if !valid { return false; }
    if p.select.len == 0 {
        return p.joins.len == 0 && p.filters.len == 0 && p.order.len == 0 && p.row_key.len == 0;
    }
    if p.tables.len == 0 { return false; }
    var connected: u32 = 1;
    for i in p.tables.len { for j in p.joins {
        let pair = (1 as u32 << j.lhs) | (1 as u32 << j.rhs); if connected & pair != 0 { connected |= pair; }
    } }
    if connected != (1 as u32 << p.tables.len) - 1 { return false; }
    // Ensure an explicit deterministic key tie-breaker without asserting its
    // uniqueness. The observed sample must separately validate each key.
    for index in p.row_key {
        let col = p.select[index]; var exists = false;
        for o in p.order { if o.owner == col.owner && o.field == col.field { exists = true; break; } }
        if !exists {
            if p.order.len >= 32 { return false; }
            p.order.push(CargoOrder { col.owner, col.field });
        }
    }
    return true;
}

struct CargoSchemaEntry {
    at:                i32, len: i32, declared: i32 = -1, referenced: i32 = -1, candidate: i32 = -1,
    observed_returned: bool                         = false, observed_operand: bool = false,
}
root struct CargoCatalog {
    arena: u8[>..]                      = [], entries: CargoSchemaEntry[>..] = [],
    ids:   dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
}
fn cargo_schema_name(db: CargoCatalog&, e: CargoSchemaEntry) -> const u8[:] { return db.arena[e.at..e.at + e.len]; }
fn cargo_schema_id(table: u8[:], field: u8[:] = "") -> u8[>..] {
    return if field.len > 0 { str("CargoField:", table, ".", field) } else { str("CargoTable:", table) };
}
fn cargo_schema_parts(entity: u8[:]) -> const u8[:], const u8[:], bool {
    if starts_with(entity, "CargoTable:") {
        let name = entity[11..]; return name, "", cidentifier(name);
    }
    if starts_with(entity, "CargoField:") {
        let table, field, ok = split_once(entity[11..], '.'); return table, field, ok && cidentifier(table) && cidentifier(field);
    }
    return "", "", false;
}
fn cargo_catalog_add(db: CargoCatalog&, entity: u8[:]) -> i64 {
    let found = db.ids.get(entity); if found { return found; }
    if db.entries.len >= 65536 { return -1; }
    let at = db.arena.len; db.arena.append(entity);
    let id = db.entries.len as i32; db.ids.insert(db.arena[at..], id);
    db.entries.push(CargoSchemaEntry { at as i32, entity.len as i32 }); return id;
}
fn cargo_catalog_claim(db: CargoCatalog&, w: PlanWiki&, entity: u8[:], fact: i32, strength: i32, declaration: bool) -> bool {
    let id = cargo_catalog_add(db, entity); if id < 0 { return false; }
    let e = &db.entries[id];
    if strength == 2 {
        // Lexical tie-breaking independent of supplied fact ordering.
        if declaration {
            if e.declared < 0 || compare(w.facts[fact].row, w.facts[e.declared].row) < 0 { e.declared = fact; }
        } else if e.referenced < 0 || compare(w.facts[fact].row, w.facts[e.referenced].row) < 0 { e.referenced = fact; }
    } else if e.candidate < 0 || compare(w.facts[fact].row, w.facts[e.candidate].row) < 0 { e.candidate = fact; }
    return true;
}
fn cargo_catalog_static(c: Corpus&, w: PlanWiki&, p: CargoIntent&, db: CargoCatalog&) -> bool {
    for f, i in w.facts {
        let src, role, dst, ok = plan_triple(f.row);
        let declaration = role == "declared_by" && starts_with(dst, "Page:");
        let writer = role == "populated_by" && starts_with(dst, "Page:");
        let reader = starts_with(src, "Page:") && contains(["queries", "stores", "attaches", "reads_field", "writes_field"], role);
        if !declaration && !writer && !reader { continue; }
        let entity = if declaration || writer { src } else { dst };
        let table, field, valid = cargo_schema_parts(entity); if !valid { continue; }
        var include = p.tables.len == 0;
        for t in p.tables { if t.table == table { include = true; break; } }
        if !include { continue; }
        let origin = if declaration || writer { dst[5..] } else { src[5..] };
        let strength = coverage_strength(c, w, i as i32, origin);
        if !cargo_catalog_claim(db, w, entity, i as i32, strength, declaration) { return false; }
        // Exact typed field references identify a table label, not a
        // table declaration. Keep that distinction in the witness.
        if field.len > 0 && !cargo_catalog_claim(db, w, cargo_schema_id(table), i as i32, strength, false) { return false; }
    }
    return true;
}
fn cargo_catalog_observed(db: CargoCatalog&, table: u8[:], field: u8[:], returned: bool) -> bool {
    let id = cargo_catalog_add(db, cargo_schema_id(table, field)); if id < 0 { return false; }
    if returned { db.entries[id].observed_returned = true; } else { db.entries[id].observed_operand = true; }
    return true;
}
fn cargo_catalog_strength(e: CargoSchemaEntry) -> i32 {
    if e.observed_returned { return 4; }
    if e.observed_operand { return 3; }
    if e.declared >= 0 { return 2; }
    if e.referenced >= 0 { return 1; }
    return 0;
}
fn cargo_catalog_get(db: CargoCatalog&, table: u8[:], field: u8[:] = "") -> CargoSchemaEntry {
    let found = db.ids.get(cargo_schema_id(table, field)); return if found { db.entries[found] } else { CargoSchemaEntry { at: 0, len: 0 } };
}
fn cargo_catalog_write(out: u8[>..]&, w: PlanWiki&, e: CargoSchemaEntry) {
    out.append(",\"status\":");
    let label = match cargo_catalog_strength(e) { 4 => "observed_returned", 3 => "observed_join_operand", 2 => "revision_bound_declaration_claim", 1 => "revision_bound_reference_claim", _ => if e.candidate >= 0 { "unconfirmed_lexical_claim" } else { "unknown" } };
    json::format_string(out, label);
    out.append(",\"declared_lexically\":"); change_bool(out, e.declared >= 0);
    out.append(",\"referenced_lexically\":"); change_bool(out, e.referenced >= 0);
    out.append(",\"captured_returned\":"); change_bool(out, e.observed_returned);
    out.append(",\"captured_join_operand\":"); change_bool(out, e.observed_operand);
    out.append(",\"witnesses\":["); var first = true;
    for f in [e.declared, e.referenced, e.candidate] {
        if f < 0 { continue; }
        if !first { out.push(','); } first = false;
        out.append("{\"basis\":"); json::format_string(out, if f == e.declared { "supplied_declaration_claim" } else if f == e.referenced { "supplied_reference_claim" } else { "unconfirmed_claim" });
        coverage_evidence(out, w, f); out.push('}');
    }
    out.push(']');
}
fn cargo_catalog_discover(out: u8[>..]&, db: CargoCatalog&, w: PlanWiki&, p: CargoIntent&) -> bool {
    var ids: i32[>..] = [];
    for e, i in db.entries {
        let table, field, valid = cargo_schema_parts(cargo_schema_name(db, e)); var include = p.tables.len == 0;
        for t in p.tables { if t.table == table { include = true; break; } }
        if include && valid { ids.push(i as i32); }
    }
    sort(ids) { a, b =>
        let a_name = cargo_schema_name(db, db.entries[a]); let b_name = cargo_schema_name(db, db.entries[b]);
        let a_table = starts_with(a_name, "CargoTable:"); let b_table = starts_with(b_name, "CargoTable:");
        if a_table != b_table { a_table } else if cargo_catalog_strength(db.entries[a]) != cargo_catalog_strength(db.entries[b]) {
            cargo_catalog_strength(db.entries[a]) > cargo_catalog_strength(db.entries[b])
        } else { compare(a_name, b_name) < 0 }
    };
    let emitted = min(ids.len, p.discover_limit);
    format(out, ",\"discovery_counts\":{\"total\":", ids.len, ",\"emitted\":", emitted, ",\"withheld\":", ids.len - emitted, "},\"schema_candidates\":[");
    for id, i in ids[..emitted] {
        if i > 0 { out.push(','); } let e = db.entries[id];
        out.append("{\"entity\":"); json::format_string(out, cargo_schema_name(db, e)); cargo_catalog_write(out, w, e); out.push('}');
        if out.len > 16 * 1024 * 1024 { return false; }
    }
    out.push(']'); return true;
}

struct CargoSample {
    provided:             bool     = false, rows: i64 = 0, warned: bool = false, continued: bool = false,
    compatible_shape:     bool     = false, same_filter_expression: bool = false, requested_limit: i64 = 0, key_mapped: bool = false, distinct_keys: i64 = 0,
    duplicate_key_rows:   i64      = 0, missing_key_rows: i64 = 0, mixed_key_types: bool = false,
    matching_filter_rows: i64      = 0, contradictory_filter_rows: i64 = 0, unobservable_filter_rows: i64 = 0,
    join_observed:        bool[32] = [false; 32], join_stats: CargoJoinObservation[32] = [CargoJoinObservation {}; 32],
}
fn cargo_observed_table(p: CargoAlias, observed: CargoAlias[:]) -> i64 {
    for t, i in observed { if t.table == p.table && t.alias == p.alias { return i; } }
    var at = -1;
    for t, i in observed { if t.table == p.table { if at >= 0 { return -1; } at = i; } }
    return at;
}
fn cargo_observed_key(col: CargoColumn, owner: i64, observed: CargoColumn[:]) -> i64 {
    if owner < 0 { return -1; }
    var at = -1;
    for c, i in observed { if c.owner == owner && c.field == col.field { if at >= 0 { return -1; } at = i; } }
    return at;
}
// Compare returned raw scalars where a filter operand was projected. This
// is a conservative consistency check, NOT a SQL evaluator: no collation,
// coercion or unreturned field is inferred. A contradiction holds the sample.
fn cargo_filter_consistency(f: CargoFilter, value: CargoValue, arena: u8[:]) -> i32 {
    if f.op == "is_null" { return if value.kind == CargoValueKind.Null { 1 } else { 0 }; }
    if f.op == "not_null" { return if value.kind == CargoValueKind.Null { 0 } else { 1 }; }
    if value.kind == CargoValueKind.Null { return 0; }
    let text, is_text = json::as_string(f.literal); let number, is_number = json::as_i64(f.literal);
    let boolean, is_bool = json::as_bool(f.literal);
    if is_text {
        if value.kind != CargoValueKind.Text { return -1; }
        let equal = arena[value.at..value.at + value.len] == text;
        return if (f.op == "eq") == equal { 1 } else { 0 };
    }
    var number_value: i64 = 0;
    if value.kind == CargoValueKind.Integer { number_value = value.number; }
    else if value.kind == CargoValueKind.True || value.kind == CargoValueKind.False { number_value = if value.kind == CargoValueKind.True { 1 } else { 0 }; }
    else if value.kind == CargoValueKind.Text {
        let raw = arena[value.at..value.at + value.len]; let n, ok = parse_int(raw);
        if !ok || str(n) != raw { return -1; } number_value = n;
    } else { return -1; }
    let expected = if is_number { number } else if is_bool { if boolean { 1 } else { 0 } } else { return -1; };
    if is_bool && number_value != 0 && number_value != 1 { return -1; }
    let matches = if f.op == "eq" { number_value == expected } else if f.op == "ne" { number_value != expected }
        else if f.op == "lt" { number_value < expected } else if f.op == "le" { number_value <= expected }
        else if f.op == "gt" { number_value > expected } else { number_value >= expected };
    return if matches { 1 } else { 0 };
}
fn cargo_sample_observe(p: CargoIntent&, db: CargoCatalog&, capture: CargoCapture, request: u8[:], response: u8[:], sample: CargoSample&) -> bool {
    if !cargo_capture_valid(capture, request, response) { return false; }
    var nodes:  json::Node[>..] = []; var decoded = str(""); let root, error = json::parse(request, nodes, decoded);
    var tables: CargoAlias[>..] = []; var columns: CargoColumn[>..] = []; var joins: CargoJoin[>..] = [];
    let requested = cargo_request(root, tables, columns, joins); if requested < 0 { return false; }
    var mapping: i32[16] = [-1; 16]; var seen: u32 = 0;
    var same_shape = p.tables.len == tables.len && p.joins.len == joins.len;
    for table, i in p.tables {
        let at = cargo_observed_table(table, tables); mapping[i] = at as i32;
        if at < 0 { same_shape = false; }
        else if seen & (1 as u32 << at) != 0 { same_shape = false; mapping[i] = -1; }
        else { seen |= 1 as u32 << at; }
    }
    var join_index: i32[32] = [-1; 32];
    for j, i in p.joins {
        let a = mapping[j.lhs]; let b = mapping[j.rhs];
        if a >= 0 && b >= 0 {
            let mapped = CargoJoin { a, j.lhs_field, b, j.rhs_field };
            for existing, k in joins { if cargo_plan_join_equal(mapped, existing) { sample.join_observed[i] = true; join_index[i] = k as i32; break; } }
        }
        if !sample.join_observed[i] { same_shape = false; }
    }
    sample.compatible_shape = same_shape;
    sample.requested_limit = requested;
    if same_shape {
        var where = str(""); cargo_filter_expression(where, p, tables, mapping);
        sample.same_filter_expression = where == change_text(root, "where");
    }
    var key_fields: i32[16] = [-1; 16]; var key_types: CargoValueKind[16] = [CargoValueKind.Null; 16];
    sample.key_mapped = same_shape && p.row_key.len > 0;
    for index, i in p.row_key {
        let column = p.select[index]; let at = cargo_observed_key(column, mapping[column.owner], columns);
        key_fields[i] = at as i32; if at < 0 { sample.key_mapped = false; }
    }
    var filter_fields: i32[32] = [-1; 32];
    for f, i in p.filters {
        filter_fields[i] = cargo_observed_key(CargoColumn { f.owner, f.field, "" }, mapping[f.owner], columns) as i32;
    }
    var keys = dictionary<const u8[:], bool> {}; var key_arena = str("");
    var join_stats: CargoJoinObservation[32] = [CargoJoinObservation {}; 32];
    let valid, count, warned, continued = cargo_capture_rows_stats(response, tables, columns, requested, joins, join_stats[..joins.len]) { ordinal, values, arena, pids =>
        var check: i32 = 1;
        for f, i in p.filters {
            let at = filter_fields[i]; let state = if at < 0 { -1 } else { cargo_filter_consistency(f, values[at], arena) };
            if state == 0 { check = 0; break; } if state < 0 { check = -1; }
        }
        if check == 0 { sample.contradictory_filter_rows++; } else if check < 0 { sample.unobservable_filter_rows++; } else { sample.matching_filter_rows++; }
        if sample.key_mapped {
            var key = str(""); var available = true;
            for k, i in key_fields[..p.row_key.len] {
                let value = values[k];
                if value.kind == CargoValueKind.Null || (value.kind == CargoValueKind.Text && value.len == 0) { available = false; break; }
                let system_id = columns[k].field == "_pageID" || columns[k].field == "_ID";
                let kind = if system_id { CargoValueKind.Integer } else if value.kind == CargoValueKind.True { CargoValueKind.False } else { value.kind };
                // Known system IDs share one canonical numeric key even
                // when the response mixes integer and decimal-string forms.
                if key_types[i] != CargoValueKind.Null && key_types[i] != kind { sample.mixed_key_types = true; }
                key_types[i] = kind;
                if system_id { format(key, cargo_id(value, arena)); } else { cargo_value_json(key, value, arena); }
                key.push('\n');
            }
            if !available { sample.missing_key_rows++; }
            else if keys.contains(key) { sample.duplicate_key_rows++; }
            else {
                let at = key_arena.len; key_arena.append(key); keys.insert(key_arena[at..], true);
            }
        }
        key_arena.len <= 32 * 1024 * 1024
    };
    if !valid { return false; }
    sample.provided = true; sample.rows = count; sample.warned = warned; sample.continued = continued; sample.distinct_keys = keys.count;
    for at, i in join_index[..p.joins.len] { if at >= 0 { sample.join_stats[i] = join_stats[at]; } }
    // An empty result doesn't establish that any field was returned.
    if count == 0 {
        for &observed in sample.join_observed { observed = false; }
        return true;
    }
    for table in tables {
        if !cargo_catalog_observed(db, table.table, "", true) { return false; }
    }
    for col in columns {
        if !cargo_catalog_observed(db, tables[col.owner].table, col.field, true) { return false; }
    }
    for j in joins {
        if !cargo_catalog_observed(db, tables[j.lhs].table, j.lhs_field, false) ||
           !cargo_catalog_observed(db, tables[j.rhs].table, j.rhs_field, false) { return false; }
    }
    return true;
}
fn cargo_sample_key_status(p: CargoIntent&, s: CargoSample) -> const u8[:] {
    return if p.row_key.len == 0 { "missing_row_key" } else if !s.provided || !s.key_mapped || s.rows == 0 { "unverified" }
        else if s.duplicate_key_rows > 0 { "duplicate_observed_key" }
        else if s.missing_key_rows > 0 { "missing_observed_key" }
        else if s.mixed_key_types { "mixed_observed_key_types" }
        else if s.distinct_keys == s.rows { "unique_in_captured_sample_only" } else { "unverified" };
}
fn cargo_field_expression(out: u8[>..]&, p: CargoIntent&, owner: i32, field: u8[:]) {
    format(out, p.tables[owner].alias, ".", field);
}
// Format only typed operators and literals, with a known safe alias map.
fn cargo_filter_expression(where: u8[>..]&, p: CargoIntent&, tables: CargoAlias[:], mapping: i32[:] = []) {
    for f, i in p.filters {
        if i > 0 { where.append(" AND "); }
        let owner = if mapping.len > 0 { mapping[f.owner] } else { f.owner };
        format(where, tables[owner].alias, ".", f.field);
        if f.op == "is_null" { where.append(" IS NULL"); }
        else if f.op == "not_null" { where.append(" IS NOT NULL"); }
        else {
            where.append(if f.op == "eq" { "=" } else if f.op == "ne" { "<>" } else if f.op == "lt" { "<" } else if f.op == "le" { "<=" } else if f.op == "gt" { ">" } else { ">=" });
            let value, is_text = json::as_string(f.literal); let number, is_number = json::as_i64(f.literal); let boolean, is_bool = json::as_bool(f.literal);
            if is_text { where.push('\''); where.append(value); where.push('\''); }
            else if is_number { format(where, number); }
            else if is_bool { where.push(if boolean { '1' } else { '0' }); }
            else { abort("validated Cargo filter"); }
        }
    }
}
fn cargo_validation_request(out: u8[>..]&, p: CargoIntent&) {
    var tables = str(""); var fields = str(""); var joins = str(""); var where = str(""); var order = str("");
    for table, i in p.tables { if i > 0 { tables.push(','); } tables.append(table.table); if table.alias != table.table { format(tables, "=", table.alias); } }
    for col, i in p.select { if i > 0 { fields.push(','); } cargo_field_expression(fields, p, col.owner, col.field); format(fields, "=", col.label); }
    for join, i in p.joins {
        if i > 0 { joins.push(','); }
        cargo_field_expression(joins, p, join.lhs, join.lhs_field); joins.push('='); cargo_field_expression(joins, p, join.rhs, join.rhs_field);
    }
    cargo_filter_expression(where, p, p.tables);
    for item, i in p.order { if i > 0 { order.push(','); } cargo_field_expression(order, p, item.owner, item.field); order.append(if item.descending { " DESC" } else { " ASC" }); }
    out.append("{\"action\":\"cargoquery\",\"format\":\"json\",\"tables\":"); json::format_string(out, tables);
    out.append(",\"fields\":"); json::format_string(out, fields);
    if joins.len > 0 { out.append(",\"join_on\":"); json::format_string(out, joins); }
    if where.len > 0 { out.append(",\"where\":"); json::format_string(out, where); }
    if order.len > 0 { out.append(",\"order_by\":"); json::format_string(out, order); }
    format(out, ",\"limit\":", p.limit, "}");
}
fn cargo_requirement(out: u8[>..]&, db: CargoCatalog&, w: PlanWiki&, p: CargoIntent&, owner: i32, field: u8[:], role: u8[:], first: bool&, unknown: i64&) {
    let table = p.tables[owner]; let e = cargo_catalog_get(db, table.table, field);
    if cargo_catalog_strength(e) == 0 { unknown++; }
    if !first { out.push(','); } first = false;
    out.append("{\"role\":"); json::format_string(out, role);
    out.append(",\"table\":"); json::format_string(out, table.table);
    out.append(",\"alias\":"); json::format_string(out, table.alias);
    out.append(",\"field\":"); if field.len > 0 { json::format_string(out, field); } else { out.append("null"); }
    cargo_catalog_write(out, w, e); out.push('}');
}
fn plan_cargo_query(c: Corpus&, intent_json: u8[:], wiki_facts: u8[:], evidence: u8[:], out: u8[>..]&,
    capture: CargoCapture? = null, request: u8[:] = "", response: u8[:] = "") -> bool {
    if intent_json.len == 0 || intent_json.len > 65536 || !source::valid_utf8(intent_json) || !coverage_inputs(wiki_facts, evidence) ||
       (!capture && (request.len > 0 || response.len > 0)) || (capture && (request.len == 0 || response.len == 0)) { return false; }
    var nodes: json::Node[>..] = []; var decoded = str(""); let root, error = json::parse(intent_json, nodes, decoded);
    var p = CargoIntent {}; if !cargo_parse_intent(root, p) { return false; }
    var w = PlanWiki {}; if !plan_load_wiki(w, wiki_facts, evidence) { return false; }
    var db = CargoCatalog {}; if !cargo_catalog_static(c, w, p, db) { return false; }
    var sample = CargoSample {};
    if capture && !cargo_sample_observe(p, db, capture, request, response, sample) { return false; }
    var stage = str("{\"schema\":\"maintainer.cargo_query_plan.v1\",\"policy\":\"read_only_validation_review\",\"live_schema_verified\":false,\"semantic_completeness\":\"not_asserted\",\"row_unit\":\"raw_joined_rows_no_grouping\",\"join_cardinality_asserted\":false,\"source_binding\":\"supplied_revision_and_line_claims_not_source_reproduction\"");
    stage.append(",\"capture\":");
    if capture {
        stage.append("{\"request_sha256\":"); json::format_string(stage, capture.request_sha256);
        stage.append(",\"response_sha256\":"); json::format_string(stage, capture.response_sha256);
        stage.append(",\"captured_at\":"); json::format_string(stage, capture.captured_at);
        format(stage, ",\"returned_rows\":", sample.rows, ",\"requested_limit\":", sample.requested_limit, ",\"warned\":"); change_bool(stage, sample.warned);
        stage.append(",\"continued\":"); change_bool(stage, sample.continued);
        stage.append(",\"same_source_join_shape\":"); change_bool(stage, sample.compatible_shape);
        stage.append(",\"same_filter_expression\":"); change_bool(stage, sample.same_filter_expression);
        format(stage, ",\"raw_filter_consistency\":{\"matching_rows\":", sample.matching_filter_rows,
            ",\"contradictory_rows\":", sample.contradictory_filter_rows, ",\"unobservable_rows\":", sample.unobservable_filter_rows,
            ",\"sql_semantics_asserted\":false}"); stage.push('}');
    } else { stage.append("null"); }
    if !cargo_catalog_discover(stage, db, w, p) { return false; }
    stage.append(",\"requirements\":["); var first = true; var unknown: i64 = 0;
    for table, i in p.tables { cargo_requirement(stage, db, w, p, i as i32, "", "table", first, unknown); }
    for col in p.select { cargo_requirement(stage, db, w, p, col.owner, col.field, "projection", first, unknown); }
    for j in p.joins {
        cargo_requirement(stage, db, w, p, j.lhs, j.lhs_field, "join_operand", first, unknown);
        cargo_requirement(stage, db, w, p, j.rhs, j.rhs_field, "join_operand", first, unknown);
    }
    for f in p.filters { cargo_requirement(stage, db, w, p, f.owner, f.field, "filter", first, unknown); }
    for o in p.order { cargo_requirement(stage, db, w, p, o.owner, o.field, "order", first, unknown); }
    stage.append("],\"joins\":["); var unknown_joins = 0; var join_operands_fully_observed = true;
    for j, i in p.joins {
        if i > 0 { stage.push(','); }
        stage.append("{\"left\":"); json::format_string(stage, str(p.tables[j.lhs].alias, ".", j.lhs_field));
        stage.append(",\"right\":"); json::format_string(stage, str(p.tables[j.rhs].alias, ".", j.rhs_field));
        stage.append(",\"status\":"); json::format_string(stage, if sample.join_observed[i] { "paired_join_in_captured_request" } else { "unverified_join_pair" });
        let stats = sample.join_stats[i];
        let fully_observed = sample.join_observed[i] && sample.rows > 0 && stats.matching_rows == sample.rows && stats.unobservable_rows == 0;
        format(stage, ",\"raw_numeric_matching_rows\":", stats.matching_rows, ",\"raw_numeric_unobservable_rows\":",
            if sample.join_observed[i] { stats.unobservable_rows } else { sample.rows },
            ",\"raw_numeric_equality_fully_observed\":"); change_bool(stage, fully_observed);
        if !fully_observed { join_operands_fully_observed = false; }
        stage.push('}'); if !sample.join_observed[i] { unknown_joins++; }
    }
    stage.append("],\"row_key\":{\"columns\":[");
    for index, i in p.row_key { if i > 0 { stage.push(','); } json::format_string(stage, p.select[index].label); }
    let key_status = cargo_sample_key_status(p, sample);
    stage.append("],\"status\":"); json::format_string(stage, key_status);
    format(stage, ",\"sample_rows\":", sample.rows, ",\"distinct_keys\":", sample.distinct_keys, ",\"duplicate_key_rows\":", sample.duplicate_key_rows,
        ",\"missing_key_rows\":", sample.missing_key_rows, ",\"mixed_key_types\":"); change_bool(stage, sample.mixed_key_types); stage.push('}');
    let discovery = p.select.len == 0;
    let prepared = !discovery && unknown == 0 && unknown_joins == 0;
    let sample_valid = key_status == "unique_in_captured_sample_only" && sample.same_filter_expression && sample.contradictory_filter_rows == 0 && join_operands_fully_observed && !sample.warned && !sample.continued;
    stage.append(",\"status\":");
    json::format_string(stage, if discovery { "schema_discovery" } else if !prepared { "hold_schema_or_join" } else if !sample_valid { "validation_request_row_key_unverified" } else { "validation_request_sample_key_checked" });
    format(stage, ",\"unknown_requirements\":", unknown, ",\"unverified_join_pairs\":", unknown_joins,
        ",\"sample_key_checked\":"); change_bool(stage, sample_valid);
    stage.append(",\"sample_join_operands_fully_observed\":"); change_bool(stage, join_operands_fully_observed);
    stage.append(",\"request\":");
    if prepared { cargo_validation_request(stage, p); } else { stage.append("null"); }
    stage.append(",\"request_executed\":false,\"future_row_uniqueness_asserted\":false}\n");
    if stage.len > 16 * 1024 * 1024 { return false; } out.append(stage); return true;
}
