namespace maintainer;
import std;
import json;
import dictionary;
import source;
import profiling;

// A source-only table reader, not MediaWiki rendering. Stable row keys and
// virtual columns are explicitly declared; unknown grammar is a review hold.
const table_review_max_rows = 10000;
const table_review_max_cells = 200000;
struct ReviewSpan { start: i64 = 0, end: i64 = 0 }
struct TableSlot { column: const u8[:], mode: const u8[:], field: const u8[:] }
struct TableRowRule {
    template:          const u8[:], identity_arg: const u8[:], selector_arg: const u8[:] = "", selector_value: const u8[:] = "",
    outputs:           const TableSlot[:], source_page: const u8[:]                      = "", source_revision: i64 = 0, source_sha256: const u8[:] = "",
    source_first_line: i64                                                               = 0, source_last_line: i64 = 0, witnesses: const (const u8[:])[:], observed: bool = false,
}
struct TableResolvedCell {
    key:  const u8[:], column: const u8[:], value: const u8[:], artifact: const u8[:], sha256: const u8[:], record: const u8[:], locator: const u8[:],
    held: bool = false, observed: bool = false, compare_mode: const u8[:] = "bytes", hold_reason: const u8[:] = "",
}
enum ReviewCellMode { Literal, Lookup, Argument, Unknown }
struct ReviewCell {
    value: const u8[:], attrs: const u8[:], raw: ReviewSpan, span: ReviewSpan,
    mode:  ReviewCellMode = ReviewCellMode.Literal, field: const u8[:] = "", rule: i32 = -1,
}
struct ReviewRow { key: const u8[:], attrs: const u8[:], raw: ReviewSpan, first: i32, count: i32, reason: const u8[:] = "", duplicate: bool = false }
root struct ReviewTable {
    raw:     ReviewSpan                   = ReviewSpan {}, attrs: const u8[:] = "", caption: const u8[:] = "", reason: const u8[:] = "",
    headers: ReviewCell[>..]              = [], rows: ReviewRow[>..] = [], cells: ReviewCell[>..] = [], keys: u8[>..] = [],
    by_key:  dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
}
struct PhysicalCell { raw: ReviewSpan, bare: bool = false }
struct PhysicalRow { raw: ReviewSpan, attrs: const u8[:], first: i32, count: i32, header: bool }

fn review_trim(text: u8[:], r: ReviewSpan) -> ReviewSpan {
    let raw = text[r.start..r.end]; let at = r.start + raw.len - trim_start(raw).len; return ReviewSpan { at, at + trim(raw).len };
}
fn review_text(text: u8[:], r: ReviewSpan) -> const u8[:] { return text[r.start..r.end]; }
fn review_protected(ranges: ReviewSpan[:], at: i64) -> bool {
    var a = 0; var b = ranges.len;
    while a < b { let m = (a + b) / 2; if ranges[m].end <= at { a = m + 1; } else { b = m; } }
    return a < ranges.len && ranges[a].start <= at;
}
fn review_mask_starts(ranges: ReviewSpan[:], at: i64) -> bool {
    var a = 0; var b = ranges.len; while a < b { let m = (a + b) / 2; if ranges[m].start < at { a = m + 1; } else { b = m; } }
    return a < ranges.len && ranges[a].start == at;
}
fn review_masks(text: u8[:], out: ReviewSpan[>..]&) -> bool {
    var spans: ReviewSpan[>..] = []; var bounded = true;
    let balanced = each_construct(text, true) { s => if spans.len >= table_review_max_cells { bounded = false; } else { spans.push(ReviewSpan { s.start, s.end }); } };
    if !balanced || !bounded { return false; }
    var at = 0;
    while at < text.len {
        if text[at] == '<' {
            let end = wiki_opaque(text, at, true);
            if end > text.len { return false; }
            if end >= 0 { spans.push(ReviewSpan { at, end }); at = end; continue; }
            let end_tag, change, tag = wiki_html(text, at);
            if end_tag > text.len { return false; } if end_tag >= 0 { spans.push(ReviewSpan { at, end_tag }); at = end_tag; continue; }
        }
        at++; if spans.len > table_review_max_cells { return false; }
    }
    sort(spans) { a, b => a.start < b.start || (a.start == b.start && a.end > b.end) };
    for r in spans { if out.len > 0 && r.start <= out[out.len - 1].end { out[out.len - 1].end = max(out[out.len - 1].end, r.end); } else { out.push(r); } }
    return true;
}
fn review_find_table(text: u8[:], masks: ReviewSpan[:], number: i64) -> ReviewSpan, bool, bool {
    var depth = 0; var tables = 0; var select = -1; var nested = false; var at = 0;
    while at < text.len {
        let n = find(text[at..], "\n"); let end = if n < 0 { text.len } else { at + n }; let line = text[at..end];
        if !review_protected(masks, at) {
            if starts_with(line, "{|") {
                if depth == 0 { tables++; if tables == number { select = at; } } else if select >= 0 { nested = true; }
                depth++;
            } else if starts_with(line, "|}") {
                if depth == 0 { return ReviewSpan {}, false, false; } depth--;
                if depth == 0 && select >= 0 { return ReviewSpan { select, end }, true, nested || trim(line[2..]).len > 0; }
            }
        }
        at = end + 1;
    }
    return ReviewSpan {}, false, false;
}
fn review_cell(text: u8[:], masks: ReviewSpan[:], r: ReviewSpan) -> ReviewCell, bool {
    let trimmed = review_trim(text, r); var delim = -1;
    for i in trimmed.start..trimmed.end { if text[i] == '|' && !review_protected(masks, i) { if delim >= 0 { return default<ReviewCell>(), false; } delim = i; } }
    var attrs: const u8[:] = text[..0]; var value = trimmed;
    if delim >= 0 {
        attrs = trim(text[trimmed.start..delim]); if attrs.len == 0 || !contains(attrs, '=') { return default<ReviewCell>(), false; }
        var lower = str(attrs); to_lower(lower); if find(lower, "rowspan") >= 0 || find(lower, "colspan") >= 0 { return default<ReviewCell>(), false; }
        value = review_trim(text, ReviewSpan { delim + 1, trimmed.end });
    }
    return ReviewCell { review_text(text, value), attrs, r, value }, true;
}
fn review_physical(text: u8[:], masks: ReviewSpan[:], parsed: ReviewTable&, physical: PhysicalCell[>..]&, rows: PhysicalRow[>..]&) -> bool {
    let start_end = find(text[parsed.raw.start..parsed.raw.end], "\n"); if start_end < 0 { return false; }
    parsed.attrs = trim(text[parsed.raw.start + 2..parsed.raw.start + start_end]);
    var at = parsed.raw.start + start_end + 1; var first = 0; var row_start = at; var row_attrs: const u8[:] = text[..0]; var header = false; var caption = false;
    fn finish(end: i64) -> bool {
        if physical.len == first { return row_attrs.len == 0; }
        if rows.len >= table_review_max_rows { return false; }
        rows.push(PhysicalRow { ReviewSpan { row_start, end }, row_attrs, first as i32, (physical.len - first) as i32, header }); first = physical.len; return true;
    }
    while at < parsed.raw.end {
        let n = find(text[at..parsed.raw.end], "\n"); let end = if n < 0 { parsed.raw.end } else { at + n }; let line = text[at..end];
        let visible = !review_protected(masks, at) || (starts_with(line, "{{") && review_mask_starts(masks, at));
        if visible && starts_with(line, "|}") { return finish(at); }
        if visible && starts_with(line, "|-") {
            if !finish(at) { return false; } row_start = at; row_attrs = trim(line[2..]); header = false;
            var lower = str(row_attrs); to_lower(lower); if find(lower, "rowspan") >= 0 || find(lower, "colspan") >= 0 { return false; }
        } else if visible && starts_with(line, "|+") {
            if caption || physical.len > 0 || rows.len > 0 { return false; } caption = true; parsed.caption = trim(line[2..]);
        } else if visible && (starts_with(line, "!") || starts_with(line, "|") || starts_with(line, "{{")) {
            let bare = starts_with(line, "{{"); let h = starts_with(line, "!");
            if physical.len == first { header = h; } else if header != h || bare { return false; }
            let marker = if h { "!!" } else { "||" }; var cell_start = at + (if bare { 0 } else { 1 }); var pos = cell_start; var was_bare = bare;
            while pos + 1 < end {
                if text[pos..pos + 2] == marker && !review_protected(masks, pos) {
                    physical.push(PhysicalCell { ReviewSpan { cell_start, pos }, was_bare }); cell_start = pos + 2; pos = cell_start; was_bare = false;
                } else { pos++; }
            }
            physical.push(PhysicalCell { ReviewSpan { cell_start, end }, was_bare }); if physical.len > table_review_max_cells { return false; }
        } else if physical.len > first { physical[physical.len - 1].raw.end = end; }
        else if trim(line).len > 0 { return false; }
        at = end + 1;
    }
    return false;
}
fn review_key(kind: u8[:], id: u8[:]) -> u8[>..] {
    let forbidden = byte_set("{}[]<>|\r\n\t");
    if id.len == 0 || id.len > 1024 || trim(id) != id || find_any(id, forbidden) >= 0 { return []; }
    let key = str(kind, ":", id); return if identity_key_valid(key) { key } else { str("") };
}
fn review_expand(text: u8[:], cell: ReviewCell, rules: TableRowRule[:], header: ReviewCell[:], column: i64, kind: u8[:], cells: ReviewCell[>..]&, key: u8[>..]&) -> bool {
    if cell.attrs.len > 0 { return false; }
    var span = default<WikiSpan>(); var total = 0;
    let parsed = each_construct(cell.value, true) { s => if s.top { total++; if s.kind == WikiKind.Template { span = s; } } };
    if !parsed || total != 1 || span.start != 0 || span.end != cell.value.len || span.ambiguous || span.dynamic { return false; }
    let dest = wiki_destination(cell.value[span.head_start..span.head_end], true); if dest.len == 0 { return false; }
    var args = dictionary<const u8[:], ReviewSpan> {}; var valid = true;
    let complete = each_argument(cell.value, span) { a =>
        let name = trim(cell.value[a.key_start..a.key_end]); if !a.named || name.len == 0 || !args.insert(name, review_trim(cell.value, ReviewSpan { a.value_start, a.value_end })) { valid = false; }
    };
    if !complete || !valid { return false; }
    var found = -1;
    for rule, i in rules {
        if rule.template != dest { continue; }
        let selector = args.get(rule.selector_arg);
        if rule.selector_arg.len > 0 && (!selector || review_text(cell.value, selector) != rule.selector_value) { continue; }
        if found >= 0 { return false; } found = i;
    }
    if found < 0 { return false; } let rule = rules[found]; let id = args.get(rule.identity_arg); if !id || column + rule.outputs.len > header.len { return false; }
    let row_key = review_key(kind, review_text(cell.value, id)); if row_key.len == 0 || (key.len > 0 && key != row_key) { return false; }
    // Unknown override parameters can change the output, so do not project.
    args.each() { arg, range =>
        if arg != rule.identity_arg && arg != rule.selector_arg {
            var known = false; for slot in rule.outputs { if slot.mode == "argument" && slot.field == arg { known = true; } }
            if !known { valid = false; }
        }
    };
    if !valid { return false; }
    for slot, j in rule.outputs {
        if slot.column != header[column + j].value { return false; }
        if slot.mode == "lookup" { cells.push(ReviewCell { text[..0], text[..0], cell.raw, cell.span, ReviewCellMode.Lookup, slot.field, found as i32 }); }
        else {
            let a = args.get(slot.field); if !a { return false; }
            let range = ReviewSpan { cell.span.start + a.start, cell.span.start + a.end };
            cells.push(ReviewCell { review_text(text, range), text[..0], cell.raw, range, ReviewCellMode.Argument, slot.field, found as i32 });
        }
    }
    if key.len == 0 { key.append(row_key); } return true;
}
fn parse_review_table(text: u8[:], number: i64, rules: TableRowRule[:], key_kind: u8[:], identity_column: u8[:], parsed: ReviewTable&) -> bool {
    if text.len == 0 || text.len > context_max_page || number < 1 || number > table_review_max_rows || !source::valid_utf8(text) { return false; }
    var masks: ReviewSpan[>..] = [];
    if !review_masks(text, masks) { parsed.reason = "unbalanced source or unsupported markup"; return true; }
    let raw, found, nested = review_find_table(text, masks, number); if !found { parsed.reason = "selected explicit table not found"; return true; } parsed.raw = raw;
    if nested { parsed.reason = "nested table or unsupported closing markup"; return true; }
    var physical: PhysicalCell[>..] = []; var rows: PhysicalRow[>..] = [];
    if !review_physical(text, masks, parsed, physical, rows) || rows.len < 1 || !rows[0].header { parsed.reason = "unsupported table shape or rowspan/colspan"; return true; }
    var header_names = dictionary<const u8[:], bool> {}; var identity = -1;
    for p, i in physical[rows[0].first..rows[0].first + rows[0].count] {
        let c, ok = review_cell(text, masks, p.raw); if !ok || p.bare || c.value.len == 0 || !header_names.insert(c.value, true) || parsed.headers.len >= 128 { parsed.reason = "ambiguous or unsupported header"; return true; }
        parsed.headers.push(c); if c.value == identity_column { identity = i; }
    }
    if identity_column.len > 0 && identity < 0 { parsed.reason = "declared identity column not found"; return true; }
    for r in rows[1..] {
        var reason: const u8[:] = ""; var key = str(""); let start = parsed.cells.len;
        if r.header { reason = "multiple header rows unsupported"; }
        for p in physical[r.first..r.first + r.count] {
            let c, ok = review_cell(text, masks, p.raw); if !ok { reason = "ambiguous cell attributes or rowspan/colspan"; break; }
            if p.bare {
                if !review_expand(text, c, rules, parsed.headers[..], parsed.cells.len - start, key_kind, parsed.cells, key) { reason = "unknown or ambiguous row template/arguments"; break; }
            } else { parsed.cells.push(c); }
        }
        let count = parsed.cells.len - start;
        if count != parsed.headers.len { reason = "row does not match declared logical column count"; }
        if reason.len == 0 && identity >= 0 {
            let c = parsed.cells[start + identity]; let manual = review_key(key_kind, c.value);
            if c.mode == ReviewCellMode.Lookup || manual.len == 0 || (key.len > 0 && key != manual) { reason = "ambiguous or invalid explicit row identity"; }
            else if key.len == 0 { key.append(manual); }
        }
        if key.len == 0 && reason.len == 0 { reason = "no explicit stable row identity"; }
        let at = parsed.keys.len; parsed.keys.append(key); let stored = parsed.keys[at..]; let index = parsed.rows.len as i32; var duplicate = false;
        if stored.len > 0 {
            let previous = parsed.by_key.get(stored);
            if previous { parsed.rows[previous].duplicate = true; duplicate = true; } else { parsed.by_key.insert(stored, index); }
        }
        parsed.rows.push(ReviewRow { stored, r.attrs, r.raw, start as i32, count as i32, reason, duplicate }); if parsed.cells.len > table_review_max_cells { return false; }
    }
    return true;
}

fn table_string(node: json::Node?, name: u8[:]) -> const u8[:] { let v, ok = json::as_string(json::member(node, name)); return if ok { v } else { "" }; }
fn table_optional_string(node: json::Node?, name: u8[:]) -> bool { let n = json::member(node, name); if !n { return true; } let value, ok = json::as_string(n); return ok; }
fn table_integer(node: json::Node?, name: u8[:]) -> i64 { let v, ok = json::as_i64(json::member(node, name)); return if ok { v } else { -1 }; }
fn table_mode(mode: ReviewCellMode) -> const u8[:] { return match mode { Literal => "authored_wikitext", Lookup => "declared_lookup", Argument => "declared_argument", Unknown => "unknown" }; }
fn review_lines(text: u8[:]) -> i32[>..] { var lines: i32[>..] = []; lines.push(0); for c, i in text { if c == '\n' { lines.push((i + 1) as i32); } } return lines; }
fn review_line(lines: i32[:], at: i64) -> i64 { var low = 0; var high = lines.len; while low < high { let m = (low + high) / 2; if lines[m] <= at { low = m + 1; } else { high = m; } } return low; }
fn table_span_json(out: u8[>..]&, name: u8[:], span: ReviewSpan, lines: i32[:]) {
    out.push(','); json::format_key(out, name); format(out, "{\"start_byte\":", span.start, ",\"end_byte\":", span.end, ",\"line\":", review_line(lines, span.start), "}");
}
fn table_cell_json(out: u8[>..]&, cell: ReviewCell, lines: i32[:], header: u8[:]) {
    out.append("{\"column\":"); json::format_string(out, header); context_field(out, "mode", table_mode(cell.mode)); context_field(out, "attributes", cell.attrs);
    out.append(",\"value\":"); if cell.mode == ReviewCellMode.Lookup { out.append("null"); } else { json::format_string(out, cell.value); }
    if cell.rule >= 0 { format(out, ",\"rule\":", cell.rule + 1); context_field(out, "field", cell.field); }
    table_span_json(out, "raw_span", cell.raw, lines); table_span_json(out, "value_span", cell.span, lines);
}
// A single plain label or static internal link label is only a lexical
// observation; equal labels do not imply equal link targets or rendering.
fn review_label(raw: u8[:]) -> const u8[:], bool {
    var label: const u8[:] = trim(raw);
    if starts_with(label, "[[") && ends_with(label, "]]") && label.len > 4 {
        let inner = label[2..label.len - 2]; let target, display, pipe = split_once(inner, '|');
        if !wiki_static_title(trim(target)) || contains(display, '|') { return raw[..0], false; }
        let prefix, rest, colon = split_once(trim(target), ':'); let ns = wiki_namespace(prefix); if colon && (ns == "File" || ns == "Category" || ns == "Media" || prefix.len == 0) { return raw[..0], false; }
        label = trim(if pipe { display } else { target });
    }
    let forbidden = byte_set("{}[]<>|&\r\n\t");
    if label.len == 0 || find_any(label, forbidden) >= 0 || find(label, "''") >= 0 { return raw[..0], false; }
    return label, true;
}
fn review_compare(a: ReviewCell, b: ReviewCell, left: u8[:], right: u8[:]) -> const u8[:] {
    if a.attrs != b.attrs { return "different_cell_attributes"; }
    if a.mode == ReviewCellMode.Unknown || b.mode == ReviewCellMode.Unknown { return "unresolved"; }
    if a.mode == ReviewCellMode.Lookup || b.mode == ReviewCellMode.Lookup {
        if a.mode != b.mode || a.field != b.field { return "unresolved_projection"; }
        return if review_text(left, a.raw) == review_text(right, b.raw) { "same_invocation" } else { "same_declared_projection" };
    }
    if a.value == b.value { return "same_authored_value"; }
    let left_label, left_ok = review_label(a.value); let right_label, right_ok = review_label(b.value);
    return if left_ok && right_ok && left_label == right_label { "same_label_different_markup" } else { "different_authored_value" };
}
fn review_headers_equal(a: ReviewTable&, b: ReviewTable&) -> bool {
    if a.headers.len != b.headers.len { return false; }
    for c, i in a.headers { if c.value != b.headers[i].value || c.attrs != b.headers[i].attrs { return false; } } return true;
}
enum ResolvedComparison { Absent, Lookup, Exact, LabelEqual, LabelDifferent, Unknown, Held, Missing, ByteDifferent }
fn resolved_index(c: ResolvedComparison) -> i64 { return match c { Absent => 0, Lookup => 1, Exact => 2, LabelEqual => 3, LabelDifferent => 4, Unknown => 5, Held => 6, Missing => 7, ByteDifferent => 8 }; }
fn resolved_compare(cell: ReviewCell, value: u8[:], held: bool, mode: u8[:]) -> ResolvedComparison {
    if held { return ResolvedComparison.Held; }
    if cell.mode == ReviewCellMode.Lookup { return ResolvedComparison.Lookup; }
    if cell.value == value { return ResolvedComparison.Exact; }
    if mode != "literal_link_label" { return ResolvedComparison.ByteDifferent; }
    let a, ok = review_label(cell.value); let b, known = review_label(value);
    return if ok && known && b == trim(value) { if a == b { ResolvedComparison.LabelEqual } else { ResolvedComparison.LabelDifferent } } else { ResolvedComparison.Unknown };
}
fn resolved_comparison_name(c: ResolvedComparison) -> const u8[:] { return match c {
    Absent => "no_source_observation", Lookup => "lookup_value_not_rendered", Exact => "same_supplied_source_bytes", LabelEqual => "same_supplied_source_label", LabelDifferent => "different_supplied_source_label", Unknown => "different_bytes_rendered_value_unresolved", Held => "held", Missing => "missing_supplied_source", ByteDifferent => "different_supplied_source_bytes",
}; }
fn table_resolved_json(out: u8[>..]&, index: IdentityIndex&, resolved: TableResolvedCell[:], key: u8[:], column: u8[:], cell: ReviewCell) -> ResolvedComparison {
    out.append(",\"resolved\":");
    if key.len == 0 || !index.scopes.contains(column) { out.append("null"); return ResolvedComparison.Absent; }
    let matched = index.identity_lookup(column, key); var comparison = ResolvedComparison.Absent;
    out.append("{\"status\":"); json::format_string(out, match matched.status { Unique => "unique", Missing => "missing", Ambiguous => "ambiguous", Held => "held", Invalid => "invalid" }); format(out, ",\"candidate_count\":", matched.count);
    if matched.status == IdentityStatus.Unique || matched.status == IdentityStatus.Held {
        let record = index.records[matched.record]; let value = resolved[record.ordinal]; let a = index.sources[record.source];
        context_field(out, "value", value.value); context_field(out, "artifact", a.artifact); context_field(out, "sha256", a.sha256); context_field(out, "record", record.record); context_field(out, "locator", value.locator);
        context_field(out, "binding", if value.observed { "trusted_adapter_source_observation" } else { "declared_source_claim" });
        context_field(out, "compare_mode", value.compare_mode); if matched.status == IdentityStatus.Held && value.hold_reason.len > 0 { context_field(out, "hold_reason", value.hold_reason); } comparison = resolved_compare(cell, value.value, matched.status == IdentityStatus.Held, value.compare_mode); context_field(out, "comparison", resolved_comparison_name(comparison));
        out.append(",\"locators\":["); var count = 0; let valid = index.identity_evidence(matched.record) { e => if count < 8 { if count > 0 { out.push(','); } json::format_string(out, e.locator); } count++; }; format(out, "],\"locator_count\":", count, ",\"locators_omitted\":", max(0, count - 8));
    } else if matched.status == IdentityStatus.Missing { comparison = ResolvedComparison.Missing; }
    else if matched.status == IdentityStatus.Ambiguous {
        comparison = ResolvedComparison.Held; out.append(",\"alternatives\":["); var shown = 0;
        let valid = index.identity_records(column, key) { i =>
            if shown < 8 { if shown > 0 { out.push(','); } let row = index.records[i]; let a = index.sources[row.source]; let value = resolved[row.ordinal]; out.append("{\"value\":"); json::format_string(out, value.value); context_field(out, "artifact", a.artifact); context_field(out, "sha256", a.sha256); context_field(out, "record", row.record); context_field(out, "locator", value.locator); format(out, ",\"held\":", row.held); if row.held && value.hold_reason.len > 0 { context_field(out, "hold_reason", value.hold_reason); } out.push('}'); shown++; }
        };
        format(out, "],\"alternatives_omitted\":", matched.count - shown);
    }
    out.push('}'); return comparison;
}
fn review_table_packet(title: u8[:], revision: i64, latest: i64, source_sha: u8[:], request_sha: u8[:], text: u8[:], old: ReviewTable&, candidate: u8[:], fresh: ReviewTable&, has_candidate: bool, rules: TableRowRule[:], resolved: TableResolvedCell[:], limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    if limit < 1 || limit > 1000 || byte_limit < 256 || byte_limit > context_max_bytes || resolved.len > table_review_max_cells { return false; }
    var idx = IdentityIndex {}; var sources = dictionary<const u8[:], i32> {}; var keys = str(""); var resolver_selected = 0; var payload_keys = dictionary<const u8[:], i64> {};
    for r, i in resolved {
        if !identity_key_valid(r.key) || !identity_text(r.column) || !source::valid_utf8(r.value) || r.value.len > 65536 || !contains(["bytes", "literal_link_label"], r.compare_mode) || (r.hold_reason.len > 0 && (!r.held || !identity_text(r.hold_reason))) { return false; }
        let pair = str(r.column, "\t", r.artifact); var s: i32 = -1; { let prior = sources.get(pair); if prior { s = prior; } }
        if s >= 0 { if idx.sources[s].sha256 != r.sha256 { return false; } }
        else { s = idx.identity_source(r.column, r.artifact, r.sha256); if s < 0 { return false; } let at = keys.len; keys.append(pair); sources.insert(keys[at..], s); }
        let local = str(s, "\t", r.record); var ordinal = -1; { let previous = payload_keys.get(local); if previous { ordinal = previous; } }
        if ordinal >= 0 { let prior = resolved[ordinal]; if prior.key != r.key || prior.value != r.value || prior.observed != r.observed || prior.compare_mode != r.compare_mode || prior.hold_reason != r.hold_reason { return false; } }
        else { ordinal = i; let start = keys.len; keys.append(local); payload_keys.insert(keys[start..], i); }
        if !idx.identity_add(s, r.key, r.record, r.locator, ordinal, r.held) { return false; }
        let owner = old.by_key.get(r.key); if owner { for h in old.headers { if h.value == r.column { resolver_selected++; break; } } }
    }
    let source_lines = review_lines(text); let candidate_lines = review_lines(candidate);
    var prefix = str("{\"format\":\"maintainer.table_review.v1\",\"untrusted_data\":true,\"publish_authorized\":false,\"rendered_equivalence\":\"not_executed\",\"page\":"); json::format_string(prefix, title); format(prefix, ",\"revision\":", revision); if latest > 0 { format(prefix, ",\"captured_latest_revision\":", latest); } context_field(prefix, "snapshot_freshness", if latest > revision { "historical" } else if latest == revision { "latest_at_capture" } else { "latest_unknown" }); context_field(prefix, "capture_sha256", source_sha); context_field(prefix, "request_sha256", request_sha); context_field(prefix, "page_sha256", source::sha256_hex(text));
    format(prefix, ",\"byte_limit\":", byte_limit); context_field(prefix, "table_status", if old.reason.len > 0 { "held" } else { "parsed_source" }); if old.reason.len > 0 { context_field(prefix, "hold_reason", old.reason); }
    table_span_json(prefix, "table_span", old.raw, source_lines); context_field(prefix, "attributes", old.attrs); context_field(prefix, "caption", old.caption);
    prefix.append(",\"headers\":["); for c, i in old.headers { if i > 0 { prefix.push(','); } table_cell_json(prefix, c, source_lines, c.value); prefix.push('}'); } prefix.append("],\"rules\":[");
    for r, i in rules {
        if i > 0 { prefix.push(','); } prefix.append("{\"template\":"); json::format_string(prefix, r.template); context_field(prefix, "identity_arg", r.identity_arg); context_field(prefix, "selector_arg", r.selector_arg); context_field(prefix, "selector_value", r.selector_value);
        context_field(prefix, "binding", if r.observed { "captured_lexical_contract_declared_outputs" } else { "declared_unexecuted" });
        if r.source_page.len > 0 { context_field(prefix, "source_page", r.source_page); format(prefix, ",\"source_revision\":", r.source_revision); context_field(prefix, "source_sha256", r.source_sha256); format(prefix, ",\"source_first_line\":", r.source_first_line, ",\"source_last_line\":", r.source_last_line); }
        prefix.append(",\"outputs\":["); for s, j in r.outputs { if j > 0 { prefix.push(','); } prefix.append("{\"column\":"); json::format_string(prefix, s.column); context_field(prefix, "mode", s.mode); context_field(prefix, "field", s.field); prefix.push('}'); } prefix.append("]}");
    }
    let header_same = has_candidate && review_headers_equal(old, fresh); let attrs_same = has_candidate && old.attrs == fresh.attrs && old.caption == fresh.caption;
    var order_same = has_candidate && old.rows.len == fresh.rows.len; var added = 0; var missing = 0; var held = 0; var candidate_held = 0; var different = 0; var conditional = 0; var exact = 0; var unknown = 0; var included = 0; var label_only = 0; var comparisons: i64[9] = [0; 9];
    if has_candidate {
        prefix.append("],\"candidate\":{\"sha256\":"); json::format_string(prefix, source::sha256_hex(candidate)); context_field(prefix, "status", if fresh.reason.len > 0 { "held" } else { "parsed_source" }); if fresh.reason.len > 0 { context_field(prefix, "hold_reason", fresh.reason); } format(prefix, ",\"same_headers\":", header_same, ",\"same_table_attributes_and_caption\":", attrs_same, "},\"rows\":[");
        for r, i in fresh.rows { if r.reason.len > 0 || r.duplicate { candidate_held++; } if r.key.len == 0 || !old.by_key.contains(r.key) { added++; } if i >= old.rows.len || r.key != old.rows[i].key { order_same = false; } }
    } else { prefix.append("],\"candidate\":null,\"rows\":["); }
    const reserve = 1600; if prefix.len + reserve > byte_limit { return false; }
    var report = str("");
    for r in old.rows {
        let hit = fresh.by_key.get(r.key); let matched = if hit { hit } else { -1 }; let paired = has_candidate && r.key.len > 0 && matched >= 0 && !r.duplicate && r.reason.len == 0 && !fresh.rows[matched].duplicate && fresh.rows[matched].reason.len == 0 && header_same;
        if has_candidate && matched < 0 { missing++; } if r.reason.len > 0 || r.duplicate || (has_candidate && !paired) { held++; }
        var row = str("{\"key\":"); json::format_string(row, r.key); context_field(row, "status", if r.duplicate || r.reason.len > 0 { "held" } else { "explicit_identity" }); if r.reason.len > 0 { context_field(row, "hold_reason", r.reason); } format(row, ",\"duplicate_identity\":", r.duplicate); context_field(row, "attributes", r.attrs); table_span_json(row, "row_span", r.raw, source_lines); context_field(row, "raw_wikitext", review_text(text, r.raw));
        if paired { let f = fresh.rows[matched]; context_field(row, "candidate_raw_wikitext", review_text(candidate, f.raw)); table_span_json(row, "candidate_row_span", f.raw, candidate_lines); format(row, ",\"same_row_attributes\":", r.attrs == f.attrs); if r.attrs != f.attrs { different++; } }
        row.append(",\"cells\":[");
        for c, i in old.cells[r.first..r.first + r.count] {
            if i > 0 { row.push(','); } let column = if i < old.headers.len { old.headers[i].value } else { "" }; table_cell_json(row, c, source_lines, column);
            let comparison = table_resolved_json(row, idx, resolved, r.key, column, c); comparisons[resolved_index(comparison)]++;
            if paired && i < fresh.rows[matched].count {
                let other = fresh.cells[fresh.rows[matched].first + i]; let status = review_compare(c, other, text, candidate); context_field(row, "comparison", status); row.append(",\"candidate\":"); table_cell_json(row, other, candidate_lines, column); row.push('}');
                if status == "same_authored_value" { exact++; } else if status == "same_invocation" || status == "same_declared_projection" { conditional++; } else if status == "same_label_different_markup" { different++; label_only++; } else if starts_with(status, "different") { different++; } else { unknown++; }
            } else if has_candidate { unknown++; context_field(row, "comparison", "unresolved_row_or_header"); }
            row.push('}');
        }
        row.append("]}");
        if included < limit && prefix.len + report.len + row.len + reserve + 1 <= byte_limit { if report.len > 0 { report.push(','); } report.append(row); included++; }
    }
    var candidate_included = 0;
    if has_candidate {
        for r in fresh.rows {
            if r.key.len > 0 && old.by_key.contains(r.key) { continue; }
            var row = str("{\"key\":"); json::format_string(row, r.key); context_field(row, "status", "candidate_only"); if r.reason.len > 0 { context_field(row, "hold_reason", r.reason); }
            context_field(row, "candidate_raw_wikitext", review_text(candidate, r.raw)); table_span_json(row, "candidate_row_span", r.raw, candidate_lines); row.append(",\"cells\":[");
            for c, i in fresh.cells[r.first..r.first + r.count] { if i > 0 { row.push(','); } let column = if i < fresh.headers.len { fresh.headers[i].value } else { "" }; table_cell_json(row, c, candidate_lines, column); row.push('}'); } row.append("]}");
            if included + candidate_included < limit && prefix.len + report.len + row.len + reserve + 1 <= byte_limit { if report.len > 0 { report.push(','); } report.append(row); candidate_included++; }
        }
    }
    // New keys stay explicit in coverage even under a small byte budget.
    let semantic = has_candidate && old.reason.len == 0 && fresh.reason.len == 0 && candidate_held == 0 && header_same && attrs_same && order_same && added == 0 && missing == 0 && held == 0 && different == 0 && unknown == 0;
    var footer = str("],\"migration\":{\"status\":\""); let candidate_status = if old.reason.len > 0 || held > 0 || (has_candidate && (fresh.reason.len > 0 || candidate_held > 0)) { "held" } else if has_candidate { if semantic { if conditional > 0 { "conditional_source_equivalence" } else { "authored_value_equivalence" } } else { "review_differences" } } else { "declaration_only" };
    footer.append(if candidate_status == "held" { "held" } else if comparisons[resolved_index(ResolvedComparison.LabelDifferent)] > 0 { "review_source_discrepancies" } else if comparisons[resolved_index(ResolvedComparison.Held)] > 0 || comparisons[resolved_index(ResolvedComparison.Unknown)] > 0 || comparisons[resolved_index(ResolvedComparison.Missing)] > 0 || comparisons[resolved_index(ResolvedComparison.ByteDifferent)] > 0 { "review_unresolved_sources" } else { candidate_status });
    footer.push('"'); context_field(footer, "candidate_equivalence", candidate_status);
    footer.append(",\"recommended_renderer\":\"shared_renderer_with_explicit_row_identity_and_column_contract\",\"preserve_authored_values_and_order\":true,\"rendered_validation_required\":true,\"publish_authorized\":false},\"coverage\":{");
    format(footer, "\"source_rows\":", old.rows.len, ",\"included_rows\":", included, ",\"omitted_rows\":", old.rows.len - included, ",\"candidate_rows\":", fresh.rows.len, ",\"added_keys\":", added, ",\"included_candidate_only_rows\":", candidate_included, ",\"omitted_candidate_only_rows\":", added - candidate_included, ",\"missing_keys\":", missing, ",\"same_row_order\":", order_same, ",\"held_rows\":", held, ",\"held_candidate_rows\":", candidate_held, ",\"same_authored_cells\":", exact, ",\"conditional_projection_cells\":", conditional, ",\"different_cells_or_attributes\":", different, ",\"unresolved_cells\":", unknown, ",\"same_label_changed_markup_cells\":", label_only, ",\"resolver_exact_cells\":", comparisons[resolved_index(ResolvedComparison.Exact)], ",\"resolver_label_equal_cells\":", comparisons[resolved_index(ResolvedComparison.LabelEqual)], ",\"resolver_label_different_cells\":", comparisons[resolved_index(ResolvedComparison.LabelDifferent)], ",\"resolver_lookup_cells\":", comparisons[resolved_index(ResolvedComparison.Lookup)], ",\"resolver_unresolved_cells\":", comparisons[resolved_index(ResolvedComparison.Unknown)], ",\"resolver_held_cells\":", comparisons[resolved_index(ResolvedComparison.Held)], ",\"resolver_missing_cells\":", comparisons[resolved_index(ResolvedComparison.Missing)], ",\"resolver_bytes_different_cells\":", comparisons[resolved_index(ResolvedComparison.ByteDifferent)], ",\"supplied_resolver_rows\":", resolved.len, ",\"resolver_rows_in_selected_scope\":", resolver_selected, ",\"resolver_rows_outside_selected_scope\":", resolved.len - resolver_selected, "}}\n");
    if prefix.len + report.len + footer.len > byte_limit { return false; } out.append(prefix); out.append(report); out.append(footer); return true;
}

struct ReviewCapturePage { title: const u8[:], revision: i64, latest: i64, model: const u8[:], text: const u8[:] }
fn table_line_range(text: u8[:], first: i64, last: i64) -> ReviewSpan, bool {
    if first < 1 || last < first || last - first >= 200 { return ReviewSpan {}, false; }
    var line = 1; var at = 0; var start = -1;
    while at <= text.len {
        let n = find(text[at..], "\n"); let end = if n < 0 { text.len } else { at + n + 1 }; if line == first { start = at; }
        if line == last { return ReviewSpan { start, end }, start >= 0; } if n < 0 { break; } at = end; line++;
    } return ReviewSpan {}, false;
}
fn review_tables(snapshot: u8[:], request: u8[:], limit: i64, byte_limit: i64, out: u8[>..]&, resolved: TableResolvedCell[:] = []) -> bool {
    if snapshot.len == 0 || snapshot.len > context_max_snapshot || request.len == 0 || request.len > 4 * 1024 * 1024 || !source::valid_utf8(snapshot) || !source::valid_utf8(request) { return false; }
    var nodes: json::Node[>..] = []; var decoded = str(""); let root, error = json::parse(request, nodes, decoded);
    if !profiling::snapshot_object(root) { return false; }
    let page = table_string(root, "page"); let revision = table_integer(root, "revision"); let capture_sha = table_string(root, "source_sha256"); let number = table_integer(root, "table"); let key_kind = table_string(root, "key_kind"); let identity = table_string(root, "identity_column");
    if !context_title(page) || revision <= 0 || !source::valid_sha256(capture_sha) || capture_sha != source::sha256_hex(snapshot) || number < 1 || !table_optional_string(root, "identity_column") || !identity_key_valid(str(key_kind, ":X")) { return false; }
    let rule_nodes = json::member(root, "rules"); if rule_nodes && !profiling::snapshot_array(rule_nodes) { return false; }
    var rules: TableRowRule[>..] = []; var slots: TableSlot[>..] = []; var witnesses: const u8[:][>..] = []; var valid = true;
    if rule_nodes { json::each(rule_nodes) { row =>
        if !profiling::snapshot_object(row) || rules.len >= 128 { valid = false; }
        else if valid {
            let template = table_string(row, "template"); let id = table_string(row, "identity_arg"); let selector = table_string(row, "selector_arg"); let selection = table_string(row, "selector_value"); let outputs = json::member(row, "outputs");
            if !starts_with(template, "Template:") || !context_title(template) || !wiki_static_key(id) || !table_optional_string(row, "selector_arg") || !table_optional_string(row, "selector_value") || (selector.len > 0 && !wiki_static_key(selector)) || (selector.len > 0) != (selection.len > 0) || id == selector || !profiling::snapshot_array(outputs) { valid = false; }
            else if outputs {
                let first = slots.len; json::each(outputs) { s =>
                    let column = table_string(s, "column"); let mode = table_string(s, "mode"); let field = table_string(s, "field");
                    if !profiling::snapshot_object(s) || !identity_text(column) || !identity_text(field) || !contains(["lookup", "argument"], mode) || (mode == "argument" && !wiki_static_key(field)) || slots.len - first >= 128 { valid = false; }
                    else { slots.push(TableSlot { column, mode, field }); }
                };
                if slots.len == first { valid = false; }
                var rule = TableRowRule { template: template, identity_arg: id, selector_arg: selector, selector_value: selection, outputs: slots[first..], witnesses: witnesses[..0] };
                let contract = json::member(row, "contract");
                if contract {
                    rule.source_page = table_string(contract, "page"); rule.source_revision = table_integer(contract, "revision"); rule.source_sha256 = table_string(contract, "sha256"); rule.source_first_line = table_integer(contract, "first_line"); rule.source_last_line = table_integer(contract, "last_line");
                    let ws = json::member(contract, "witnesses"); if !profiling::snapshot_object(contract) || !context_title(rule.source_page) || rule.source_revision <= 0 || !source::valid_sha256(rule.source_sha256) || !profiling::snapshot_array(ws) { valid = false; }
                    else if ws { let start = witnesses.len; json::each(ws) { w => let value, ok = json::as_string(w); if !ok || value.len == 0 || value.len > 4096 || witnesses.len - start >= 32 { valid = false; } else { witnesses.push(value); } }; if witnesses.len == start { valid = false; } rule.witnesses = witnesses[start..]; }
                }
                rules.push(rule);
            }
        }
    }; }
    if !valid { return false; }
    var content = str(""); var captured: ReviewCapturePage[>..] = []; var titles = dictionary<const u8[:], bool> {}; var revisions = dictionary<i64, bool> {}; var page_ids = dictionary<i64, bool> {}; var names = str("");
    let parsed = profiling::wiki_snapshot_pages_ids(snapshot, true) { title, ns, pid, latest, rev, model, raw =>
        if !context_title(title) || !wiki_api_title(ns, title) || pid < 0 || latest < 0 || (latest > 0 && latest < rev) || !source::valid_utf8(raw) || raw.len > context_max_page || titles.contains(title) || revisions.contains(rev) || (pid > 0 && page_ids.contains(pid)) { valid = false; }
        else { let start = names.len; names.append(title); titles.insert(names[start..], true); revisions.insert(rev, true); if pid > 0 { page_ids.insert(pid, true); }
            var wanted = title == page; for r in rules { if r.source_page == title { wanted = true; } }
            if wanted { let at = content.len; content.append(title); let a = content.len; content.append(model); let b = content.len; content.append(raw); captured.push(ReviewCapturePage { content[at..a], rev, latest, content[a..b], content[b..] }); }
        }
    };
    if !parsed || !valid { return false; }
    var text: const u8[:] = content[..0]; var got = false; var latest = 0;
    for c in captured { if c.title == page { if c.revision != revision || c.model != "wikitext" { return false; } text = c.text; latest = c.latest; got = true; } }
    if !got { return false; }
    for &r in rules {
        if r.source_page.len == 0 { continue; }
        for c in captured { if c.title == r.source_page {
            if c.revision != r.source_revision || source::sha256_hex(c.text) != r.source_sha256 { return false; }
            let span, ok = table_line_range(c.text, r.source_first_line, r.source_last_line); if !ok { return false; } let excerpt = review_text(c.text, span);
            for witness in r.witnesses { if find(excerpt, witness) < 0 { return false; } } r.observed = true;
        } }
        if !r.observed { return false; }
    }
    var old = ReviewTable {}; if !parse_review_table(text, number, rules, key_kind, identity, old) { return false; }
    var fresh = ReviewTable {}; let candidate = json::member(root, "candidate"); let candidate_text = table_string(candidate, "text");
    if candidate { if !profiling::snapshot_object(candidate) { return false; } let selected = table_integer(candidate, "table"); if !parse_review_table(candidate_text, selected, rules, key_kind, identity, fresh) { return false; } }
    let manual = json::member(root, "resolved"); var cells: TableResolvedCell[>..] = [];
    if manual { if resolved.len > 0 || !profiling::snapshot_array(manual) { return false; } json::each(manual) { row =>
        let value, ok = json::as_string(json::member(row, "value")); let hold, known = json::as_bool(json::member(row, "held")); let mode = if json::member(row, "compare_mode") { table_string(row, "compare_mode") } else { "bytes" };
        if !profiling::snapshot_object(row) || !ok || json::member(row, "observed") || !contains(["bytes", "literal_link_label"], mode) || (json::member(row, "held") && !known) || cells.len >= table_review_max_cells { valid = false; }
        else { cells.push(TableResolvedCell { table_string(row, "key"), table_string(row, "column"), value, table_string(row, "artifact"), table_string(row, "sha256"), table_string(row, "record"), table_string(row, "locator"), hold, false, mode, table_string(row, "hold_reason") }); }
    }; }
    if !valid { return false; }
    return review_table_packet(page, revision, latest, capture_sha, source::sha256_hex(request), text, old, candidate_text, fresh, candidate != null, rules, if manual { cells[..] } else { resolved }, limit, byte_limit, out);
}
