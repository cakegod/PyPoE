namespace maintainer;
import std;
import json;
import dictionary;
import source;
import profiling;

// Captured Cargo result rows are observations, never authoritative live
// schema, writer provenance, exact render revision, or a completeness claim.
struct CargoCapture {
    site: const u8[:], captured_at: const u8[:], request_sha256: const u8[:], response_sha256: const u8[:],
}
struct CargoAlias { table: const u8[:], alias: const u8[:] }
struct CargoColumn { owner: i32, field: const u8[:], label: const u8[:] }
struct CargoJoin { lhs: i32, lhs_field: const u8[:], rhs: i32, rhs_field: const u8[:] }
fn cargo_alias_at(tables: CargoAlias[:], name: u8[:]) -> i64 {
    for row, i in tables { if row.alias == name { return i; } } return -1;
}
fn cargo_qualified(tables: CargoAlias[:], raw: u8[:]) -> i64, const u8[:] {
    let owner, field, ok = split_once(trim(raw), '.');
    let table = cargo_alias_at(tables, trim(owner)); let name = trim(field);
    return if ok && cidentifier(name) { table } else { -1 }, name;
}
fn cargo_request(root: json::Node?, tables: CargoAlias[>..]&, columns: CargoColumn[>..]&, joins: CargoJoin[>..]&) -> i64 {
    if !profiling::snapshot_visible(root) || change_text(root, "action") != "cargoquery" { return -1; }
    guard root else { return -1; }
    var node = root.first;
    while node {
        if !contains(["action", "tables", "fields", "join_on", "where", "order_by", "limit", "offset", "format", "formatversion"], node.key) { return -1; }
        node .= node.next;
    }
    for key in ["where", "order_by", "join_on", "format"] {
        let v = json::member(root, key); if v { let s, ok = json::as_string(v); if !ok || (key == "format" && s != "json") { return -1; } }
    }
    let table_text = change_text(root, "tables"); let field_text = change_text(root, "fields");
    for token in split(table_text, ',') {
        let raw, alias, present = split_once(token, '=');
        let table = trim(raw); let label = if present { trim(alias) } else { table };
        if !cidentifier(table) || !cidentifier(label) || tables.len >= 16 { return -1; }
        for existing in tables { if wiki_equal_ci(existing.alias, label) { return -1; } }
        tables.push(CargoAlias { table, label });
    }
    for token in split(field_text, ',') {
        let expr, label, present = split_once(token, '='); let name = trim(label);
        let owner, field = cargo_qualified(tables, expr);
        if !present || owner < 0 || !cidentifier(name) || columns.len >= 32 { return -1; }
        for existing in columns { if wiki_equal_ci(existing.label, name) { return -1; } }
        columns.push(CargoColumn { owner as i32, field, name });
    }
    let join_text = change_text(root, "join_on");
    if join_text.len > 0 {
        for token in split(join_text, ',') {
            let lhs, rhs, present = split_once(token, '=');
            let a, af = cargo_qualified(tables, lhs); let b, bf = cargo_qualified(tables, rhs);
            if !present || a < 0 || b < 0 || a == b || joins.len >= 32 { return -1; }
            joins.push(CargoJoin { a as i32, af, b as i32, bf });
        }
    }
    if tables.len == 0 || columns.len == 0 { return -1; }
    var connected: u32 = 1;
    for i in tables.len {
        for j in joins {
            let pair = (1 as u32 << j.lhs) | (1 as u32 << j.rhs);
            if connected & pair != 0 { connected |= pair; }
        }
    }
    if connected != (1 as u32 << tables.len) - 1 { return -1; }
    var limit = 10000;
    for key in ["limit", "offset", "formatversion"] {
        let value = json::member(root, key); if !value { continue; }
        let text, is_text = json::as_string(value); let n, ok = json::as_i64(value);
        let int = if is_text { plan_natural(text) } else if ok { n } else { -1 };
        if int < 0 || (key == "formatversion" && int != 2 && int != 1) { return -1; }
        if key == "limit" { if int <= 0 || int > 10000 { return -1; } limit = int; }
    }
    return limit;
}
enum CargoValueKind { Null, Text, Integer, False, True }
struct CargoValue { kind: CargoValueKind = CargoValueKind.Null, number: i64 = 0, at: i32 = 0, len: i32 = 0 }
fn cargo_read_value(r: json::Reader&, arena: u8[>..]&, scratch: u8[>..]&, value: CargoValue&) -> bool {
    let next = json::peek(r);
    if next == '"' {
        scratch.clear(); let v = json::read_string(r, scratch);
        if !source::valid_utf8(v) || v.len > 65536 { return false; }
        value.kind = CargoValueKind.Text; value.at = arena.len as i32; value.len = v.len as i32; arena.append(v);
    } else if next == 'n' { json::word(r, "null"); }
    else if next == 't' || next == 'f' { value.kind = if json::read_bool(r) { CargoValueKind.True } else { CargoValueKind.False }; }
    else if next == '-' || ascii::is_digit(next) { value.kind = CargoValueKind.Integer; value.number = json::read_int(r); }
    else { return false; }
    return r.error.len == 0;
}
fn cargo_value_json(out: u8[>..]&, v: CargoValue, arena: u8[:]) {
    match v.kind {
        Null => out.append("null"), Text => json::format_string(out, arena[v.at..v.at + v.len]),
        Integer => format(out, v.number), False => out.append("false"), True => out.append("true"),
    };
}
fn cargo_id(v: CargoValue, arena: u8[:]) -> i64 {
    if v.kind == CargoValueKind.Integer { return v.number; }
    if v.kind != CargoValueKind.Text { return -1; }
    let raw = arena[v.at..v.at + v.len];
    // System row/page IDs are positive canonical decimal identities.
    // "01" must not become a second textual key for page 1.
    if raw.len == 0 || raw[0] == '0' { return -1; }
    return plan_natural(raw);
}
struct CargoClaim { fact: i32, next: i32 }
fn cargo_write_row(out: u8[>..]&, c: Corpus&, w: PlanWiki&, tables: CargoAlias[:], columns: CargoColumn[:],
    values: CargoValue[:], arena: u8[:], heads: i32[:], claims: CargoClaim[:], ordinal: i64, pids: i64[:]) {
    format(out, "{\"ordinal\":", ordinal, ",\"values\":{");
    for col, i in columns {
        if i > 0 { out.push(','); } json::format_key(out, col.label); cargo_value_json(out, values[i], arena);
    }
    out.append("},\"page_contexts\":["); var first = true;
    for id, owner in pids {
        if id <= 0 { continue; }
        if !first { out.push(','); } first = false;
        out.append("{\"alias\":"); json::format_string(out, tables[owner].alias); format(out, ",\"pageid\":", id);
        let page = c.ids.get(id);
        if page {
            let p = c.pages[page]; out.append(",\"title\":"); json::format_string(out, c.corpus_title(p));
            format(out, ",\"captured_revision\":", p.revision, ",\"revision_binding\":\"corpus_context_only_not_cargo_row_revision\",\"explicit_claims\":[");
            var cursor = heads[page]; var emitted = 0; var exact = 0;
            while cursor >= 0 {
                let found = claims[cursor]; let src, role, dst, valid = plan_triple(w.facts[found.fact].row);
                if role == "game identity" && !plan_page_hold(w, src) && coverage_strength(c, w, found.fact, c.corpus_title(p)) == 2 { exact++; }
                if emitted < 16 {
                    if emitted > 0 { out.push(','); } emitted++;
                    out.push('{'); plan_write_triple(out, w.facts[found.fact].row);
                    out.append(",\"revision_bound_lexical_claim\":"); change_bool(out, coverage_strength(c, w, found.fact, c.corpus_title(p)) > 0);
                    var equality = false;
                    if starts_with(role, "game dependency ") {
                        let kind, raw, colon = split_once(dst, ':');
                        for col, j in columns {
                            let value = values[j];
                            if col.owner == owner && role[16..] == col.field && value.kind == CargoValueKind.Text && arena[value.at..value.at + value.len] == raw { equality = true; }
                        }
                    }
                    out.append(",\"same_name_selected_field_text_match\":"); change_bool(out, equality); out.push('}');
                }
                cursor = found.next;
            }
            format(out, "],\"exact_identity_claims\":", exact, ",\"identity_held\":"); change_bool(out, plan_page_hold(w, str("Page:", c.corpus_title(p))));
        } else { out.append(",\"captured_revision\":null,\"revision_binding\":\"pageid_not_in_supplied_corpus\""); }
        out.push('}');
    }
    out.append("]}");
}
// Both source and query descriptors are caller-declared and SHA-pinned.
// A well-formed response is not proof of server origin or current schema.
fn cargo_capture_valid(capture: CargoCapture, request: u8[:], response: u8[:]) -> bool {
    return (capture.site == corpus_site || capture.site == "https://www.poe2wiki.net") && observed_timestamp(capture.captured_at) &&
        request.len > 0 && request.len <= 65536 && response.len > 0 && response.len <= 16 * 1024 * 1024 &&
        source::valid_utf8(request) && source::sha256_hex(request) == capture.request_sha256 &&
        source::sha256_hex(response) == capture.response_sha256;
}
struct CargoJoinObservation { matching_rows: i64 = 0, unobservable_rows: i64 = 0 }
struct CargoJoinColumns { left: i32 = -1, right: i32 = -1 }
fn cargo_join_column(columns: CargoColumn[:], owner: i32, field: u8[:]) -> i32 {
    var found: i32 = -1;
    for col, i in columns {
        if col.owner == owner && col.field == field {
            if found >= 0 { return -1; }
            found = i as i32;
        }
    }
    return found;
}
fn cargo_numeric_join_value(value: CargoValue, arena: u8[:]) -> i64, bool {
    if value.kind == CargoValueKind.Integer { return value.number, true; }
    if value.kind == CargoValueKind.Text {
        let raw = arena[value.at..value.at + value.len]; let n, ok = parse_int(raw);
        if ok && str(n) == raw { return n, true; }
    }
    return 0, false;
}
fn cargo_numeric_join_state(pair: CargoJoinColumns, values: CargoValue[:], arena: u8[:]) -> i32 {
    // Don't infer equality for text, nulls, ambiguous duplicate projections,
    // implicit operands or DB-dependent coercion/collation. A projected
    // canonical integer contradiction, however, cannot certify equality.
    if pair.left < 0 || pair.right < 0 { return -1; }
    let a, known_a = cargo_numeric_join_value(values[pair.left], arena);
    let b, known_b = cargo_numeric_join_value(values[pair.right], arena);
    return if !known_a || !known_b { -1 } else if a == b { 1 } else { 0 };
}
// Stream validated scalar rows once; caller stages results until success.
// Every selected label must occur exactly once, including rows above UI cap.
fn cargo_capture_rows_stats<F>(response: u8[:], tables: CargoAlias[:], columns: CargoColumn[:], requested: i64,
    joins: CargoJoin[:], join_stats: CargoJoinObservation[:]) -> bool, i64, bool, bool {
    if response.len == 0 || response.len > 16 * 1024 * 1024 || !source::valid_utf8(response) || tables.len == 0 || tables.len > 16 ||
       columns.len == 0 || columns.len > 32 || requested <= 0 || requested > 10000 { return false, 0, false, false; }
    for col in columns { if col.owner < 0 || col.owner >= tables.len { return false, 0, false, false; } }
    if joins.len > 32 || (join_stats.len > 0 && join_stats.len != joins.len) { return false, 0, false, false; }
    var pairs: CargoJoinColumns[32] = [CargoJoinColumns {}; 32];
    for j, i in joins {
        if j.lhs < 0 || j.lhs >= tables.len || j.rhs < 0 || j.rhs >= tables.len || j.lhs == j.rhs { return false, 0, false, false; }
        pairs[i] = CargoJoinColumns { cargo_join_column(columns, j.lhs, j.lhs_field), cargo_join_column(columns, j.rhs, j.rhs_field) };
        if join_stats.len > 0 { join_stats[i] = CargoJoinObservation {}; }
    }
    var reader = json::reader(response); var total = 0; var seen = false; var continued = false; var warned = false;
    var arena = str(""); var scratch = str(""); var flags: u32 = 0;
    json::each_member(reader) { key =>
        if key == "cargoquery" && !seen {
            seen = true;
            json::each_element(reader) {
                if total >= requested || total >= 10000 { json::fail(reader, "too many Cargo rows"); }
                else {
                    arena.clear(); scratch.clear(); var values: CargoValue[32] = [CargoValue {}; 32]; var mask: u32 = 0; var title_seen = false;
                    json::each_member(reader) { member =>
                        if member != "title" || title_seen { json::fail(reader, "expected one row title object"); }
                        else {
                            title_seen = true;
                            json::each_member(reader) { label =>
                                var ix = -1; for column, i in columns { if column.label == label { ix = i; break; } }
                                if ix < 0 || mask & (1 as u32 << ix) != 0 { json::fail(reader, "missing or duplicate Cargo alias"); }
                                else {
                                    mask |= 1 as u32 << ix;
                                    if !cargo_read_value(reader, arena, scratch, values[ix]) { json::fail(reader, "invalid Cargo scalar"); }
                                }
                            };
                        }
                    };
                    let all_mask = if columns.len == 32 { 4294967295 as u32 } else { (1 as u32 << columns.len) - 1 };
                    if !title_seen || mask != all_mask { json::fail(reader, "incomplete Cargo row"); }
                    var pids: i64[16] = [0; 16];
                    for col, i in columns {
                        if col.field == "_pageID" || col.field == "_ID" {
                            let id = cargo_id(values[i], arena);
                            if id <= 0 { json::fail(reader, "invalid Cargo ID"); }
                            else if col.field == "_pageID" {
                                if pids[col.owner] != 0 && pids[col.owner] != id { json::fail(reader, "conflicting Cargo page IDs"); }
                                pids[col.owner] = id;
                            }
                        }
                    }
                    total++;
                    if reader.error.len == 0 {
                        for pair, i in pairs[..joins.len] {
                            let state = cargo_numeric_join_state(pair, values[..columns.len], arena);
                            if state == 0 { json::fail(reader, "contradictory projected numeric Cargo join"); break; }
                            if join_stats.len > 0 {
                                if state == 1 { join_stats[i].matching_rows++; } else { join_stats[i].unobservable_rows++; }
                            }
                        }
                    }
                    if reader.error.len == 0 && !F(total - 1, values[..columns.len], arena, pids[..tables.len]) {
                        json::fail(reader, "Cargo row rejected by consumer");
                    }
                }
            };
        } else if key == "warnings" && !warned { warned = true; json::skip(reader); }
        else if key == "continue" && !continued { continued = true; json::skip(reader); }
        else if key == "batchcomplete" && flags == 0 { flags = 1; json::skip(reader); }
        else { json::fail(reader, "unsupported or duplicate Cargo response key"); }
    };
    return seen && json::finish(reader), total, warned, continued;
}

fn cargo_capture_rows<F>(response: u8[:], tables: CargoAlias[:], columns: CargoColumn[:], requested: i64,
    joins: CargoJoin[:] = []) -> bool, i64, bool, bool {
    var no_stats: CargoJoinObservation[0] = [];
    return cargo_capture_rows_stats(response, tables, columns, requested, joins, no_stats[..], F);
}
fn audit_cargo_capture(c: Corpus&, request: u8[:], response: u8[:], capture: CargoCapture, wiki_facts: u8[:], evidence: u8[:], limit: i64, out: u8[>..]&) -> bool {
    if !cargo_capture_valid(capture, request, response) || limit < 0 || limit > 10000 || !coverage_inputs(wiki_facts, evidence) { return false; }
    var nodes:  json::Node[>..] = []; var decoded = str(""); let root, error = json::parse(request, nodes, decoded);
    var tables: CargoAlias[>..] = []; var columns: CargoColumn[>..] = []; var joins: CargoJoin[>..] = [];
    let requested = cargo_request(root, tables, columns, joins); if requested < 0 { return false; }
    var w = PlanWiki {}; if !plan_load_wiki(w, wiki_facts, evidence) { return false; }
    var heads: i32[>..] = []; heads.resize(c.pages.len, -1); var claims: CargoClaim[>..] = [];
    var stage = str("{\"schema\":\"maintainer.cargo_observed.v1\",\"semantic_completeness\":\"not_asserted\",\"site_binding\":\"declared\",\"policy\":\"review_only\",\"request_sha256\":");
    json::format_string(stage, capture.request_sha256); stage.append(",\"response_sha256\":"); json::format_string(stage, capture.response_sha256);
    stage.append(",\"captured_at\":"); json::format_string(stage, capture.captured_at);
    stage.append(",\"tables\":["); for row, i in tables { if i > 0 { stage.push(','); } stage.append("{\"table\":"); json::format_string(stage, row.table); stage.append(",\"alias\":"); json::format_string(stage, row.alias); stage.push('}'); }
    stage.append("],\"fields\":["); for row, i in columns { if i > 0 { stage.push(','); } stage.append("{\"alias\":"); json::format_string(stage, tables[row.owner].alias); stage.append(",\"field\":"); json::format_string(stage, row.field); stage.append(",\"label\":"); json::format_string(stage, row.label); stage.push('}'); }
    stage.append("],\"join_on\":"); json::format_string(stage, change_text(root, "join_on"));
    stage.append(",\"where_opaque\":"); json::format_string(stage, change_text(root, "where")); stage.append(",\"order_by_opaque\":"); json::format_string(stage, change_text(root, "order_by"));
    stage.append(",\"schema_claims\":["); var declared = 0;
    for fact, i in w.facts {
        let src, role, dst, valid = plan_triple(fact.row);
        if starts_with(src, "Page:") && (plan_explicit_mapping(role) || role == "game identity unresolved") {
            let p = c.titles.get(src[5..]); if p { claims.push(CargoClaim { i as i32, heads[p] }); heads[p] = (claims.len - 1) as i32; }
        }
        if role == "declared_by" && starts_with(dst, "Page:") {
            var relevant = false;
            for table in tables { if src == str("CargoTable:", table.table) { relevant = true; break; } }
            if !relevant { for col in columns { if src == str("CargoField:", tables[col.owner].table, ".", col.field) { relevant = true; break; } } }
            if relevant && declared < 256 {
                if declared > 0 { stage.push(','); } declared++;
                stage.push('{'); plan_write_triple(stage, fact.row); stage.append(",\"wiki_evidence\":"); plan_write_evidence(stage, w, i as i32); stage.push('}');
                if stage.len > 16 * 1024 * 1024 { return false; }
            }
        }
    }
    stage.append("],\"rows\":[");
    var emitted = 0; var join_stats: CargoJoinObservation[32] = [CargoJoinObservation {}; 32];
    let valid, total, warned, continued = cargo_capture_rows_stats(response, tables, columns, requested, joins, join_stats[..joins.len]) { ordinal, values, arena, pids =>
        if emitted < limit {
            if emitted > 0 { stage.push(','); } emitted++;
            cargo_write_row(stage, c, w, tables, columns, values, arena, heads, claims, ordinal, pids);
        }
        stage.len <= 16 * 1024 * 1024
    };
    if !valid { return false; }
    format(stage, "],\"counts\":{\"returned_rows\":", total, ",\"emitted_rows\":", emitted, ",\"withheld_rows\":", total - emitted,
        "},\"warned\":"); change_bool(stage, warned); stage.append(",\"continued\":"); change_bool(stage, continued);
    if joins.len > 0 {
        stage.append(",\"raw_numeric_join_consistency\":[");
        for j, i in joins {
            if i > 0 { stage.push(','); } stage.append("{\"left\":"); json::format_string(stage, str(tables[j.lhs].alias, ".", j.lhs_field));
            stage.append(",\"right\":"); json::format_string(stage, str(tables[j.rhs].alias, ".", j.rhs_field));
            format(stage, ",\"matching_rows\":", join_stats[i].matching_rows, ",\"unobservable_rows\":", join_stats[i].unobservable_rows,
                ",\"sql_semantics_asserted\":false}");
        }
        stage.push(']');
    }
    stage.append("}\n"); if stage.len > 16 * 1024 * 1024 { return false; } out.append(stage); return true;
}
