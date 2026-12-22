// Accessors for heterogeneous JSON documents, including service responses.
// Strings are borrowed from the parsed document. Only output is copied.
namespace wire;
import std;
import json;
import base64;
fn size(n: json::Node?) -> i64 {
    guard n else { return 0; }
    match n.val { Arr a => { return a.count; }, Obj o => { return o.count; }, _ => { return 0; }, }
}
fn at(n: json::Node?, i: i64) -> json::Node? {
    guard n else { return null; }
    var child = n.first;
    var left = if i < 0 { size(n) + i } else { i };
    if left < 0 { return null; }
    while child && left > 0 { child .= child.next; left--; }
    return child;
}
fn at(n: json::Node?, key: u8[:]) -> json::Node? { json::member(n, key) }
fn missing(n: json::Node?) -> bool {
    guard n else { return true; }
    return match n.val { Null => true, _ => false };
}
fn object(n: json::Node?) -> bool {
    guard n else { return false; }
    return match n.val { Obj => true, _ => false };
}
fn array(n: json::Node?) -> bool {
    guard n else { return false; }
    return match n.val { Arr => true, _ => false };
}
fn text(n: json::Node?) -> bool {
    guard n else { return false; }
    return match n.val { Str => true, _ => false };
}
fn string(n: json::Node?, fallback: u8[:] = "") -> const u8[:] {
    let v, ok = json::as_string(n);
    return if ok { v } else { fallback };
}
fn integer(n: json::Node?, fallback: i64 = 0) -> i64 {
    let v, ok = json::as_i64(n);
    return if ok { v } else { fallback };
}
fn boolean(n: json::Node?, fallback: bool = false) -> bool {
    let v, ok = json::as_bool(n);
    return if ok { v } else { fallback };
}
fn number(n: json::Node?, fallback: f64 = 0.0) -> f64 {
    let v, ok = json::as_f64(n);
    return if ok { v } else { fallback };
}
fn bytes(n: json::Node?) -> u8[>..] {
    var data: u8[>..] = [];
    if !base64::decode(data, string(n)) { data.clear(); }
    return data;
}
fn each<F>(n: json::Node?) {
    guard n else { return; }
    var child = n.first;
    while child { F(child); child .= child.next; }
}
fn enumerate<F>(n: json::Node?) {
    var i = 0;
    each(n) { v => F(v, i); i++; };
}
fn strings(n: json::Node?) -> const u8[:][>..] {
    var result: const u8[:][>..] = [];
    each(n) { v => result.push(string(v)); };
    return result;
}
fn integers(n: json::Node?) -> i64[>..] {
    var result: i64[>..] = [];
    each(n) { v => result.push(integer(v)); };
    return result;
}
recursive fn serialize(out: u8[>..]&, n: json::Node?) {
    guard n else { out.append("null"); return; }
    match n.val {
        Null => { out.append("null"); },
        Str s => { json::format_string(out, s.s); },
        Bool v => { json::format_bool(out, v.v); },
        Num v => { json::format_number(out, v.v); },
        Int v => { format(out, v.v); },
        _ => {
            let obj = object(n);
            out.push(if obj { '{' } else { '[' });
            var first = true;
            var c = n.first;
            while c {
                if !first { out.push(','); }
                if obj { json::format_key(out, c.key); }
                serialize(out, c);
                first = false;
                c .= c.next;
            }
            out.push(if obj { '}' } else { ']' });
        },
    }
}
fn encode(n: json::Node?) -> u8[>..] {
    var out: u8[>..] = [];
    serialize(out, n);
    return out;
}

// A compact JSON writer. A value's separator is determined by the previous
// structural character, so nested arrays and objects need no extra stack.
root struct Writer { out: u8[>..] = [] }
fn separate(w: Writer&) {
    if w.out.len > 0 {
        let c = w.out[w.out.len - 1];
        if c != ':' && c != '[' && c != '{' { w.out.push(','); }
    }
}
fn key(w: Writer&, name: u8[:]) { w.separate(); json::format_key(w.out, name); }
fn raw(w: Writer&, encoded: u8[:]) { w.separate(); w.out.append(encoded); }
fn begin(w: Writer&) { w.raw("["); }
fn end(w: Writer&) { w.out.push(']'); }
fn open(w: Writer&) { w.raw("{"); }
fn close(w: Writer&) { w.out.push('}'); }
fn none(w: Writer&) { w.raw("null"); }
fn add(w: Writer&, v: u8[:]) { w.separate(); json::format_string(w.out, v); }
fn add(w: Writer&, v: i64) { w.separate(); format(w.out, v); }
fn unsigned(w: Writer&, v: u64) { w.separate(); format(w.out, v); }
fn add(w: Writer&, v: bool) { w.separate(); json::format_bool(w.out, v); }
fn add(w: Writer&, v: f64) { w.separate(); json::format_number(w.out, v); }
fn add(w: Writer&, n: json::Node?) { w.separate(); serialize(w.out, n); }
fn blob(w: Writer&, data: u8[:]) {
    w.separate(); w.out.push('"'); base64::encode(w.out, data); w.out.push('"');
}
fn put(w: Writer&, name: u8[:], v) { w.key(name); w.add(v); }
fn list(w: Writer&, values) { w.begin(); for v in values { w.add(v); } w.end(); }
