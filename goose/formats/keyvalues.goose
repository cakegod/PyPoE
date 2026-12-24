namespace formats;
import std;
import os;

let KV_DEFAULT_ORDERED: const u8[:] = "Base\ttag\nMods\tenable_rarity";

enum KvKind { Missing, Scalar, Ordered, Appended }
enum KvScalarKind { KvText, KvInt, KvFloat, KvBool }

struct KvScalar {
    kind:        KvScalarKind = KvScalarKind.KvText,
    int_value:   i64          = 0,
    float_value: f64          = 0.0,
    text:        const u8[:]  = "",
    flag:        bool         = false,
}
struct KvValue {
    kind:     KvKind   = KvKind.Missing,
    scalar:   KvScalar = KvScalar {},
    head:     i64      = -1,
    tail:     i64      = -1,
    count:    i64      = 0,
    assigned: bool     = false,
}
struct KvField { key: const u8[:], value: i64, next: i64 }
struct KvSection { name: const u8[:], head: i64, tail: i64 }
struct KvItem { scalar: KvScalar, next: i64 }
struct KvRules {
    extension: const u8[:] = ".kv",
    ordered:   const u8[:] = KV_DEFAULT_ORDERED,
    appended:  const u8[:] = "",
}
struct KvPair { section: const u8[:], key: const u8[:], raw: const u8[:], chain: i64 }
struct KvHeader { version: i64 = -1, abstract: bool = false, extends: const u8[:] = "", lines: i64 = 0, valid: bool = false }

root struct KvFile {
    text:     u8[>..]          = [],
    sections: KvSection[>..]   = [],
    fields:   KvField[>..]     = [],
    values:   KvValue[>..]     = [],
    items:    KvItem[>..]      = [],
    version:  i64              = -1,
    extends:  const u8[:]      = "",
    abstract: bool             = false,
    warnings: const u8[:][>..] = [],
    error:    const u8[:]      = "",
}

fn kv_own(file: KvFile&, s: u8[:]) -> const u8[:] {
    let start = file.text.len;
    file.text.append(s);
    return file.text[start..];
}

fn same_scalar(a: KvScalar, b: KvScalar) -> bool {
    if a.kind != b.kind { return false; }
    if a.kind == KvScalarKind.KvInt { return a.int_value == b.int_value; }
    if a.kind == KvScalarKind.KvFloat { return a.float_value == b.float_value; }
    if a.kind == KvScalarKind.KvBool { return a.flag == b.flag; }
    return a.text == b.text;
}

fn kv_copy_scalar(file: KvFile&, s: KvScalar) -> KvScalar {
    if s.kind != KvScalarKind.KvText { return s; }
    return KvScalar { kind: KvScalarKind.KvText, text: kv_own(file, s.text) };
}

fn kv_in_rules(rules: u8[:], section: u8[:], key: u8[:]) -> bool {
    for line in split(rules, '\n') {
        if line.len == 0 { continue; }
        let a, b, ok = split_once(line, '\t');
        if ok && a == section && b == key { return true; }
    }
    return false;
}

fn kv_field_kind(rules: KvRules, section: u8[:], key: u8[:]) -> KvKind {
    if kv_in_rules(rules.ordered, section, key) { return KvKind.Ordered; }
    if kv_in_rules(rules.appended, section, key) { return KvKind.Appended; }
    return KvKind.Scalar;
}

fn kv_find_section(file: KvFile&, name: u8[:]) -> i64 {
    for section, i in file.sections {
        if section.name == name { return i; }
    }
    return -1;
}

fn kv_section(file: KvFile&, name: u8[:]) -> i64 {
    let found = kv_find_section(file, name);
    if found >= 0 { return found; }
    let index = file.sections.len;
    let stored = kv_own(file, name);
    file.sections.push(KvSection { stored, -1, -1 });
    return index;
}

fn kv_find_field(file: KvFile&, section_name: u8[:], key: u8[:]) -> i64 {
    let si = kv_find_section(file, section_name);
    if si < 0 { return -1; }
    var fi = file.sections[si].head;
    while fi >= 0 {
        if file.fields[fi].key == key { return fi; }
        fi = file.fields[fi].next;
    }
    return -1;
}

fn kv_add_field(file: KvFile&, si: i64, key: u8[:], kind: KvKind) -> i64 {
    let stored = kv_own(file, key);
    let vi = file.values.len;
    file.values.push(KvValue { kind });
    let fi = file.fields.len;
    file.fields.push(KvField { stored, vi, -1 });
    if file.sections[si].tail >= 0 { file.fields[file.sections[si].tail].next = fi; }
    else { file.sections[si].head = fi; }
    file.sections[si].tail = fi;
    return fi;
}

fn kv_ensure_field(file: KvFile&, section_name: u8[:], key: u8[:], rules: KvRules) -> i64 {
    let existing = kv_find_field(file, section_name, key);
    if existing >= 0 { return existing; }
    let si = kv_section(file, section_name);
    let kind = kv_field_kind(rules, section_name, key);
    return kv_add_field(file, si, key, kind);
}

fn kv_item_add(file: KvFile&, vi: i64, scalar: KvScalar) {
    let copied = kv_copy_scalar(file, scalar);
    let node = file.items.len;
    file.items.push(KvItem { copied, -1 });
    if file.values[vi].tail >= 0 { file.items[file.values[vi].tail].next = node; }
    else { file.values[vi].head = node; }
    file.values[vi].tail = node;
    file.values[vi].count += 1;
}

fn kv_ordered_add(file: KvFile&, vi: i64, scalar: KvScalar) {
    var node = file.values[vi].head;
    while node >= 0 {
        if same_scalar(file.items[node].scalar, scalar) { return; }
        node = file.items[node].next;
    }
    kv_item_add(file, vi, scalar);
}

fn kv_append_add(file: KvFile&, vi: i64, scalar: KvScalar) {
    kv_item_add(file, vi, scalar);
}

fn kv_assign_scalar(file: KvFile&, section: u8[:], key: u8[:], value: KvScalar, rules: KvRules) {
    let field = kv_ensure_field(file, section, key, rules);
    let vi = file.fields[field].value;
    let kind = file.values[vi].kind;
    if kind == KvKind.Ordered { kv_ordered_add(file, vi, value); return; }
    if kind == KvKind.Appended { kv_append_add(file, vi, value); return; }
    file.values[vi].scalar = kv_copy_scalar(file, value);
    file.values[vi].assigned = true;
}

fn kv_assign_int(file: KvFile&, section: u8[:], key: u8[:], value: i64, rules: KvRules) {
    kv_assign_scalar(file, section, key, KvScalar { kind: KvScalarKind.KvInt, int_value: value }, rules);
}

fn kv_assign_text(file: KvFile&, section: u8[:], key: u8[:], value: u8[:], rules: KvRules) {
    kv_assign_scalar(file, section, key, KvScalar { kind: KvScalarKind.KvText, text: value }, rules);
}

fn kv_assign_bool(file: KvFile&, section: u8[:], key: u8[:], value: bool, rules: KvRules) {
    kv_assign_scalar(file, section, key, KvScalar { kind: KvScalarKind.KvBool, flag: value }, rules);
}

fn kv_assign_float(file: KvFile&, section: u8[:], key: u8[:], value: f64, rules: KvRules) {
    kv_assign_scalar(file, section, key, KvScalar { kind: KvScalarKind.KvFloat, float_value: value }, rules);
}

fn kv_scalar(file: KvFile&, section: u8[:], key: u8[:]) -> KvScalar {
    let field = kv_find_field(file, section, key);
    if field < 0 { return KvScalar {}; }
    return file.values[file.fields[field].value].scalar;
}

fn kv_kind(file: KvFile&, section: u8[:], key: u8[:]) -> KvKind {
    let field = kv_find_field(file, section, key);
    if field < 0 { return KvKind.Missing; }
    return file.values[file.fields[field].value].kind;
}

fn kv_count(file: KvFile&, section: u8[:], key: u8[:]) -> i64 {
    let field = kv_find_field(file, section, key);
    if field < 0 { return 0; }
    return file.values[file.fields[field].value].count;
}

fn kv_item(file: KvFile&, section: u8[:], key: u8[:], index: i64) -> KvScalar {
    let field = kv_find_field(file, section, key);
    if field < 0 { return KvScalar {}; }
    var node = file.values[file.fields[field].value].head;
    var i = 0;
    while node >= 0 {
        if i == index { return file.items[node].scalar; }
        node = file.items[node].next;
        i += 1;
    }
    return KvScalar {};
}

fn kv_strip_cr(line: u8[:]) -> const u8[:] {
    if line.len > 0 && line[line.len - 1] == '\r' { return line[..line.len - 1]; }
    return line;
}

fn kv_word(s: u8[:]) -> bool {
    if s.len == 0 { return false; }
    for c in s {
        if !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_') { return false; }
    }
    return true;
}

fn kv_no_space(s: u8[:]) -> bool {
    for c in s { if c == ' ' || c == '\t' || c == '\r' || c == '\n' { return false; } }
    return true;
}

fn kv_header(text: u8[:]) -> KvHeader {
    let bad = KvHeader {};
    let lines = split(text, '\n');
    if lines.len < 2 { return bad; }
    let version_line = kv_strip_cr(lines[0]);
    if !starts_with(version_line, "version ") || version_line.len == 8 { return bad; }
    let digits = version_line[8..];
    for c in digits { if c < '0' || c > '9' { return bad; } }
    let version, ok = parse_int(digits);
    if !ok { return bad; }
    var index = 1;
    var abstract = false;
    if index < lines.len && kv_strip_cr(lines[index]) == "abstract" { abstract = true; index += 1; }
    if index >= lines.len { return bad; }
    let extends_line = kv_strip_cr(lines[index]);
    if !starts_with(extends_line, "extends \"") || !ends_with(extends_line, "\"") || extends_line.len < 10 { return bad; }
    let value = extends_line[9..extends_line.len - 1];
    if value.len == 0 { return bad; }
    for c in value {
        if !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '/') { return bad; }
    }
    return KvHeader { version, abstract, value, index + 1, true };
}

fn kv_pair_line(line: u8[:]) -> const u8[:], const u8[:], bool {
    let t = trim(line);
    let empty = t[..0];
    if t.len == 0 { return empty, empty, false; }
    let eq = find(t, "=");
    if eq < 0 { return empty, empty, false; }
    let key = trim(t[..eq]);
    if key.len == 0 || !kv_no_space(key) { return empty, empty, false; }
    let rest = trim(t[eq + 1..]);
    if rest.len == 0 { return empty, empty, false; }
    if rest[0] == '"' {
        if rest.len < 2 || rest[rest.len - 1] != '"' { return empty, empty, false; }
        if find(rest[1..rest.len - 1], "\"") >= 0 { return empty, empty, false; }
    } else if !kv_no_space(rest) { return empty, empty, false; }
    return key, rest, true;
}

fn kv_scan_pairs(text: u8[:], header_lines: i64, chain: i64, pairs: KvPair[>..]&) {
    let lines = split(text, '\n');
    var i = header_lines;
    while i < lines.len {
        let name_line = kv_strip_cr(lines[i]);
        if i + 1 >= lines.len { break; }
        let brace = kv_strip_cr(lines[i + 1]);
        if kv_word(name_line) && starts_with(brace, "{") {
            var j = i + 2;
            while j < lines.len && !starts_with(kv_strip_cr(lines[j]), "}") { j += 1; }
            if j >= lines.len { break; }
            for k in i + 2..j {
                let key, raw, ok = kv_pair_line(kv_strip_cr(lines[k]));
                if ok { pairs.push(KvPair { name_line, key, raw, chain }); }
            }
            i = j + 1;
            continue;
        }
        i += 1;
    }
}

fn kv_parse_scalar(raw: u8[:]) -> KvScalar {
    var value = raw;
    if value.len >= 2 && value[0] == '"' && value[value.len - 1] == '"' { value = value[1..value.len - 1]; }
    if value == "true" { return KvScalar { kind: KvScalarKind.KvBool, flag: true }; }
    if value == "false" { return KvScalar { kind: KvScalarKind.KvBool, flag: false }; }
    let n, ok = parse_int(value);
    if ok { return KvScalar { kind: KvScalarKind.KvInt, int_value: n }; }
    let f, valid = parse_flt(value);
    if valid { return KvScalar { kind: KvScalarKind.KvFloat, float_value: f }; }
    return KvScalar { kind: KvScalarKind.KvText, text: value };
}

fn kv_same_ci(a: u8[:], b: u8[:]) -> bool {
    if a.len != b.len { return false; }
    for c, i in a {
        let x = c;
        let y = b[i];
        let lx = if x >= 'A' && x <= 'Z' { x + 32 } else { x };
        let ly = if y >= 'A' && y <= 'Z' { y + 32 } else { y };
        if lx != ly { return false; }
    }
    return true;
}

fn read_kv_with<Read>(file: KvFile&, raw: u8[:], allow_parent: bool, rules: KvRules) -> bool {
    file.sections.clear();
    file.fields.clear();
    file.values.clear();
    file.items.clear();
    file.warnings.clear();
    file.error = "";
    file.version = -1;
    file.extends = "";
    file.abstract = false;
    let own_start = file.text.len;
    if !decode_utf16(raw, file.text) { file.error = "Invalid UTF-16 text"; return false; }
    var starts:       i64[>..] = [];
    var ends:         i64[>..] = [];
    var header_lines: i64[>..] = [];
    starts.push(own_start);
    ends.push(file.text.len);
    let own_text = file.text[own_start..];
    let head = kv_header(own_text);
    if !head.valid { file.error = "File is not a valid KeyValues file."; return false; }
    file.version = head.version;
    file.abstract = head.abstract;
    var next_name: const u8[:] = if head.extends == "nothing" { "" } else { head.extends };
    file.extends = next_name;
    header_lines.push(head.lines);
    var paths: const u8[:][>..] = [];
    var depth = 0;
    while next_name.len > 0 {
        depth += 1;
        if depth > 64 {
            let es = file.text.len;
            format(file.text, "Cyclic inheritance at ", next_name, rules.extension);
            file.error = file.text[es..];
            return false;
        }
        let ps = file.text.len;
        format(file.text, next_name, rules.extension);
        let path = file.text[ps..];
        var repeated = false;
        for old in paths { if kv_same_ci(old, path) { repeated = true; break; } }
        if repeated {
            let es = file.text.len;
            format(file.text, "Cyclic inheritance at ", path);
            file.error = file.text[es..];
            return false;
        }
        paths.push(path);
        if !allow_parent {
            let es = file.text.len;
            format(file.text, "File extends \"", next_name, "\", but no parent was supplied.");
            file.error = file.text[es..];
            return false;
        }
        var parent_raw: u8[>..] = [];
        if !Read(path, parent_raw) {
            let es = file.text.len;
            format(file.text, "Cannot read parent ", path);
            file.error = file.text[es..];
            return false;
        }
        let start = file.text.len;
        if !decode_utf16(parent_raw, file.text) { file.error = "Invalid UTF-16 text"; return false; }
        let end = file.text.len;
        let ptext = file.text[start..end];
        let ph = kv_header(ptext);
        if !ph.valid { file.error = "File is not a valid KeyValues file."; return false; }
        starts.push(start);
        ends.push(end);
        header_lines.push(ph.lines);
        next_name = if ph.extends == "nothing" { "" } else { ph.extends };
    }

    var pairs: KvPair[>..] = [];
    for c in starts.len {
        let text = file.text[starts[c]..ends[c]];
        kv_scan_pairs(text, header_lines[c], c, pairs);
    }
    for pair in pairs {
        let field = kv_ensure_field(file, pair.section, pair.key, rules);
        if field < 0 { return false; }
    }
    for ci in starts.len {
        let c = starts.len - 1 - ci;
        for pair in pairs {
            if pair.chain != c { continue; }
            let field = kv_find_field(file, pair.section, pair.key);
            if field < 0 { continue; }
            let vi = file.fields[field].value;
            if file.values[vi].kind != KvKind.Scalar { continue; }
            file.values[vi].scalar = kv_parse_scalar(pair.raw);
            file.values[vi].assigned = true;
        }
    }
    for pair in pairs {
        let field = kv_find_field(file, pair.section, pair.key);
        if field < 0 { continue; }
        let vi = file.fields[field].value;
        if file.values[vi].kind != KvKind.Ordered { continue; }
        kv_ordered_add(file, vi, kv_parse_scalar(pair.raw));
    }
    for ci in starts.len {
        let c = starts.len - 1 - ci;
        for pair in pairs {
            if pair.chain != c { continue; }
            let field = kv_find_field(file, pair.section, pair.key);
            if field < 0 { continue; }
            let vi = file.fields[field].value;
            if file.values[vi].kind != KvKind.Appended { continue; }
            kv_append_add(file, vi, kv_parse_scalar(pair.raw));
        }
    }
    return true;
}

// Load inherited files through the same provider as the child. The filesystem
// wrapper keeps the standalone format API available to tools and tests.
fn read_kv(file: KvFile&, raw: u8[:], root: u8[:], rules: KvRules) -> bool {
    return read_kv_with(file, raw, root.len > 0, rules) { path, out =>
        read_file(str(root, "/", path), out)
    };
}

fn merge_kv(child: KvFile&, parent: KvFile&, rules: KvRules) {
    for ps in parent.sections {
        let cs = kv_section(child, ps.name);
        var pfi = ps.head;
        while pfi >= 0 {
            let pfield = parent.fields[pfi];
            let pvalue = parent.values[pfield.value];
            let existing = kv_find_field(child, ps.name, pfield.key);
            if pvalue.kind == KvKind.Ordered {
                if existing < 0 {
                    let nf = kv_add_field(child, cs, pfield.key, KvKind.Ordered);
                    let cv = child.fields[nf].value;
                    var node = pvalue.head;
                    while node >= 0 {
                        kv_ordered_add(child, cv, parent.items[node].scalar);
                        node = parent.items[node].next;
                    }
                } else {
                    let cv = child.fields[existing].value;
                    if child.values[cv].kind == KvKind.Ordered {
                        var node = pvalue.head;
                        while node >= 0 {
                            kv_ordered_add(child, cv, parent.items[node].scalar);
                            node = parent.items[node].next;
                        }
                    }
                }
            } else if pvalue.kind == KvKind.Appended {
                if existing < 0 {
                    let nf = kv_add_field(child, cs, pfield.key, KvKind.Appended);
                    let cv = child.fields[nf].value;
                    var node = pvalue.head;
                    while node >= 0 {
                        kv_append_add(child, cv, parent.items[node].scalar);
                        node = parent.items[node].next;
                    }
                } else {
                    let cv = child.fields[existing].value;
                    if child.values[cv].kind == KvKind.Appended {
                        var rebuilt: KvScalar[>..] = [];
                        var node = pvalue.head;
                        while node >= 0 {
                            rebuilt.push(kv_copy_scalar(child, parent.items[node].scalar));
                            node = parent.items[node].next;
                        }
                        node = child.values[cv].head;
                        while node >= 0 {
                            rebuilt.push(child.items[node].scalar);
                            node = child.items[node].next;
                        }
                        child.values[cv].head = -1;
                        child.values[cv].tail = -1;
                        child.values[cv].count = 0;
                        for s in rebuilt { kv_append_add(child, cv, s); }
                    }
                }
            } else if pvalue.kind == KvKind.Scalar {
                if existing < 0 {
                    let nf = kv_add_field(child, cs, pfield.key, KvKind.Scalar);
                    let cv = child.fields[nf].value;
                    child.values[cv].scalar = kv_copy_scalar(child, pvalue.scalar);
                    child.values[cv].assigned = true;
                }
            }
            pfi = pfield.next;
        }
    }
}

fn kv_equal(a: KvFile&, b: KvFile&) -> bool {
    if a.sections.len != b.sections.len { return false; }
    for sa, i in a.sections {
        let sb = b.sections[i];
        if sa.name != sb.name { return false; }
        var fa = sa.head;
        var fb = sb.head;
        while fa >= 0 && fb >= 0 {
            let ka = a.fields[fa];
            let kb = b.fields[fb];
            if ka.key != kb.key { return false; }
            let va = a.values[ka.value];
            let vb = b.values[kb.value];
            if va.kind != vb.kind { return false; }
            if va.kind == KvKind.Scalar {
                if !same_scalar(va.scalar, vb.scalar) { return false; }
            } else {
                if va.count != vb.count { return false; }
                var na = va.head;
                var nb = vb.head;
                while na >= 0 && nb >= 0 {
                    if !same_scalar(a.items[na].scalar, b.items[nb].scalar) { return false; }
                    na = a.items[na].next;
                    nb = b.items[nb].next;
                }
                if na >= 0 || nb >= 0 { return false; }
            }
            fa = ka.next;
            fb = kb.next;
        }
        if fa >= 0 || fb >= 0 { return false; }
    }
    return true;
}

fn kv_write_scalar(text: u8[>..]&, s: KvScalar) {
    if s.kind == KvScalarKind.KvBool { text.append(if s.flag { "true" } else { "false" }); }
    else if s.kind == KvScalarKind.KvInt { format(text, s.int_value); }
    else if s.kind == KvScalarKind.KvFloat { format(text, s.float_value); }
    else { text.append(s.text); }
}

fn write_kv(file: KvFile&, out: u8[>..]&) {
    var text: u8[>..] = [];
    format(text, "version ", file.version);
    if file.abstract { text.append("\nabstract"); }
    text.append("\nextends \"nothing\"");
    for section in file.sections {
        format(text, "\n\n", section.name, "\n{");
        var fi = section.head;
        while fi >= 0 {
            let field = file.fields[fi];
            let value = file.values[field.value];
            if value.kind == KvKind.Ordered || value.kind == KvKind.Appended {
                var node = value.head;
                while node >= 0 {
                    let item = file.items[node];
                    format(text, "\n\t", field.key, " = \"");
                    kv_write_scalar(text, item.scalar);
                    text.append("\"");
                    node = item.next;
                }
            } else {
                format(text, "\n\t", field.key, " = \"");
                kv_write_scalar(text, value.scalar);
                text.append("\"");
            }
            fi = field.next;
        }
        text.append("\n}");
    }
    encode_utf16le(text, out, false);
}
