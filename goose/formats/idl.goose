namespace formats;
import std;

struct IdlRecord { destination: const u8[:], source: const u8[:], x1: i64, y1: i64, x2: i64, y2: i64 }

root struct IdlFile {
    text:     u8[>..]          = [],
    records:  IdlRecord[>..]   = [],
    sources:  const u8[:][>..] = [],
    warnings: const u8[:][>..] = [],
}

fn idl_width(r: IdlRecord) -> i64 { return r.x2 - r.x1; }
fn idl_height(r: IdlRecord) -> i64 { return r.y2 - r.y1; }
fn same_record(a: IdlRecord, b: IdlRecord) -> bool {
    a.destination == b.destination && a.source == b.source && a.x1 == b.x1 && a.y1 == b.y1 && a.x2 == b.x2 && a.y2 == b.y2
}

fn idl_chars(s: u8[:]) -> bool {
    if s.len == 0 { return false; }
    for c in s {
        if !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '/' || c == ' ') { return false; }
    }
    return true;
}

fn idl_quoted(line: u8[:], pos: i64&) -> const u8[:], bool {
    if pos >= line.len || line[pos] != '"' { return line[..0], false; }
    pos += 1;
    let start = pos;
    while pos < line.len && line[pos] != '"' { pos += 1; }
    if pos >= line.len { return line[..0], false; }
    let value = line[start..pos];
    pos += 1;
    if !idl_chars(value) { return line[..0], false; }
    return value, true;
}

fn idl_spaces(line: u8[:], pos: i64&) -> bool {
    let start = pos;
    while pos < line.len && line[pos] == ' ' { pos += 1; }
    return pos > start;
}

fn idl_number(line: u8[:], pos: i64&) -> i64, bool {
    let start = pos;
    while pos < line.len && line[pos] >= '0' && line[pos] <= '9' { pos += 1; }
    if pos == start { return 0, false; }
    return parse_int(line[start..pos]);
}

fn parse_idl_line(line: u8[:]) -> const u8[:], const u8[:], i64, i64, i64, i64, bool {
    let empty = line[..0];
    var pos = 0;
    let destination, a = idl_quoted(line, pos);
    if !a || !idl_spaces(line, pos) { return empty, empty, 0, 0, 0, 0, false; }
    let source, b = idl_quoted(line, pos);
    if !b || !idl_spaces(line, pos) { return empty, empty, 0, 0, 0, 0, false; }
    let x1, c = idl_number(line, pos);
    if !c || !idl_spaces(line, pos) { return empty, empty, 0, 0, 0, 0, false; }
    let y1, d = idl_number(line, pos);
    if !d || !idl_spaces(line, pos) { return empty, empty, 0, 0, 0, 0, false; }
    let x2, e = idl_number(line, pos);
    if !e || !idl_spaces(line, pos) { return empty, empty, 0, 0, 0, 0, false; }
    let y2, f = idl_number(line, pos);
    if !f { return empty, empty, 0, 0, 0, 0, false; }
    while pos < line.len && line[pos] == ' ' { pos += 1; }
    if pos != line.len { return empty, empty, 0, 0, 0, 0, false; }
    return destination, source, x1, y1, x2, y2, true;
}

fn append_repr(out: u8[>..]&, s: u8[:]) {
    var has_single = false;
    var has_double = false;
    for c in s {
        if c == 39 { has_single = true; }
        if c == '"' { has_double = true; }
    }
    let quote: u8 = if has_single && !has_double { '"' } else { 39 };
    out.push(quote);
    for c in s {
        if c == 92 { out.append("\\\\"); }
        else if c == 10 { out.append("\\n"); }
        else if c == 13 { out.append("\\r"); }
        else if c == 9 { out.append("\\t"); }
        else if c == quote { out.push(92); out.push(c); }
        else if c < 32 || c == 127 { format(out, "\\x", if c < 16 { "0" } else { "" }, str(c)); }
        else { out.push(c); }
    }
    out.push(quote);
}

fn parse_idl(raw: u8[:], file: IdlFile&) -> bool {
    file.records.clear();
    file.sources.clear();
    file.warnings.clear();
    let base = file.text.len;
    if !decode_utf16(raw, file.text) { return false; }
    let text = file.text[base..];
    let lines = split(text, '\n');
    for rawline, index in lines {
        var line = rawline;
        if line.len > 0 && line[line.len - 1] == '\r' { line = line[..line.len - 1]; }
        let destination, source, x1, y1, x2, y2, ok = parse_idl_line(line);
        if ok {
            var interned: const u8[:] = source;
            var found = false;
            for existing in file.sources {
                if existing == source { interned = existing; found = true; break; }
            }
            if !found { file.sources.push(source); }
            file.records.push(IdlRecord { destination, interned, x1, y1, x2, y2 });
        } else {
            let trimmed = trim(line);
            if trimmed.len > 0 && !starts_with(trimmed, "//") {
                let wstart = file.text.len;
                format(file.text, "Malformed IDL line ", index + 1, ": ");
                append_repr(file.text, line);
                file.warnings.push(file.text[wstart..]);
            }
        }
    }
    return true;
}

fn write_idl(file: IdlFile&, out: u8[>..]&) {
    var text: u8[>..] = [];
    for r in file.records {
        format(text, "\"", r.destination, "\" \"", r.source, "\" ", r.x1, " ", r.y1, " ", r.x2, " ", r.y2, "\n");
    }
    encode_utf16le(text, out, true);
}

// Validate the whole batch before changing any of the destination's arrays.
// The source may be released as soon as the append has finished.
fn extend_idl<Accept>(file: IdlFile&, records: IdlRecord[:]) -> bool {
    for record, i in records { if !Accept(record, i) { return false; } }
    for record in records {
        let start = file.text.len;
        file.text.append(record.destination);
        let destination = file.text[start..];
        let index = find_index(file.sources) { it == record.source };
        if index < 0 {
            let from = file.text.len;
            file.text.append(record.source);
            file.sources.push(file.text[from..]);
        }
        let source = file.sources[if index < 0 { file.sources.len - 1 } else { index }];
        file.records.push(IdlRecord { destination, source, record.x1, record.y1, record.x2, record.y2 });
    }
    return true;
}
