import json;
import std;
import os;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing;

fn decode<T>(t: T&, fields: GemField[:], expected: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    var p = GemProgression {};
    let reason = decode_gem(fields, p);
    t.equal(reason, expected, "", Site { file, line });
}

fn roundtrip<T>(t: T&, path: u8[:]) {
    var raw: u8[>..] = [];
    if !read_file(path, raw) { t.check(false, path); }
    let text = trim_end(raw);
    if !starts_with(text, "{{Item\n|") || !ends_with(text, "\n}}") { t.check(false, path); }
    var input:  GemField[>..] = [];
    var output: GemField[>..] = [];
    var store:  u8[>..]       = [];
    for part in split(text[8..text.len - 3], "\n|") {
        let name, raw_value, ok = split_once(part, '=');
        let key = trim_end(name);
        if !ok { t.check(false, path); }
        let value = if starts_with(raw_value, " ") { raw_value[1..] } else { raw_value };
        let f = GemField { key, value };
        input.push(f);
        if !gem_table_field(key) && key != "gem_level_count" && key != "gem_fixed_level" && key != "gem_format" { output.push(f); }
    }
    if gem_value(input, "gem_format").len == 0 {
        t.bytes_equal(wiki_item(input), text);
        return;
    }
    var p = GemProgression {};
    let reason = decode_gem(input, p);
    t.equal(reason, "");
    let error = pack_gem(p, output, store);
    t.equal(error, "");
    let draft = gem_format_fields(output);
    if draft != text {
        { t.bytes_equal(draft, text); }
    }
}
