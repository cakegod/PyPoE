import formats from "../formats";
import std;
import binary;

fn contains_text(haystack: u8[:], needle: u8[:]) -> bool {
    return find(haystack, needle) >= 0;
}

fn sample() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 0);
    binary::write_u64le(raw, 0);
    binary::write_u64le(raw, 1);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 5);
    binary::write_u32le(raw, 0);
    binary::write_u16le(raw, 0);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u32le(raw, 0);
    binary::write_u16le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u16le(raw, 0);
    binary::write_u16le(raw, 65535);
    return raw;
}

fn expect_error(raw: u8[:], message: u8[:]) {
    var table = formats::MatTable {};
    if formats::parse_mat_table(raw, table) { abort(message); }
    if !contains_text(table.error, message) { print(table.error); abort(message); }
}

fn main() {
    let raw = sample();
    var table = formats::MatTable {};
    if !formats::parse_mat_table(raw, table) || table.records.len != 4 { abort("sample records"); }
    let r0 = table.records[0];
    if r0.kind != formats::MatKind.Pair || r0.key != 0 || r0.value != 0 { abort("pair 0"); }
    let r1 = table.records[1];
    if r1.kind != formats::MatKind.Pair || r1.key != 1 || r1.value != 0xffffffffffffffff { abort("pair 1"); }
    let r2 = table.records[2];
    if r2.kind != formats::MatKind.Span || r2.key != 5 || r2.start != 0 || r2.count != 0 { abort("empty span"); }
    let r3 = table.records[3];
    if r3.kind != formats::MatKind.Span || r3.key != 0xffffffffffffffff || r3.start != 0 || r3.count != 2 { abort("word span"); }
    if table.words[r3.first] != 0 || table.words[r3.first + 1] != 65535 { abort("unsigned words"); }

    for size in raw.len {
        var cut: u8[>..] = [];
        cut.append(raw[..size]);
        expect_error(cut, "Truncated");
    }
    var trailing: u8[>..] = [];
    trailing.append(raw);
    trailing.push(0);
    expect_error(trailing, "Trailing");

    for test in 6 {
        var mutated: u8[>..] = [];
        mutated.append(raw);
        if test == 0 {
            mutated[0] = 1;
            mutated[1] = 0;
        } else if test == 1 {
            mutated[24] = 0;
            mutated[25] = 0;
        } else if test == 2 {
            for j in 8 { mutated[58 + j] = 0; }
        } else if test == 3 {
            mutated[66] = 1;
            mutated[67] = 0;
        } else if test == 4 {
            mutated[70] = 1;
            mutated[71] = 0;
        } else {
            mutated[70] = 3;
            mutated[71] = 0;
        }
        let messages = ["layout", "pair keys", "span keys", "span", "Unreferenced", "Invalid"];
        expect_error(mutated, messages[test]);
    }

    let sizes = [1, 0, 7, 65535, 2];
    var spans:           u8[>..] = [];
    var words:           u8[>..] = [];
    var expected_starts: i64[5]  = [0; 5];
    var total:           i64     = 0;
    for size, i in sizes {
        let start = words.len / 2;
        expected_starts[i] = start;
        binary::write_u64le(spans, i as u64);
        binary::write_u32le(spans, start as u32);
        binary::write_u16le(spans, size as u16);
        for w in size {
            let low = (w * 2) % 256;
            let high = (w * 2 + 1) % 256;
            let value = low + high * 256;
            binary::write_u16le(words, value as u16);
        }
        total += size;
    }
    var mixed: u8[>..] = [];
    binary::write_u32le(mixed, 2);
    binary::write_u32le(mixed, 0);
    binary::write_u32le(mixed, 5);
    mixed.append(spans);
    binary::write_u32le(mixed, total as u32);
    mixed.append(words);
    var parsed = formats::MatTable {};
    if !formats::parse_mat_table(mixed, parsed) || parsed.records.len != 5 { abort("mixed spans"); }
    for size, i in sizes {
        let r = parsed.records[i];
        if r.kind != formats::MatKind.Span || r.key != i as u64 || r.start != expected_starts[i] as u64 || r.count != size { abort("mixed record"); }
        for w in size {
            let expected = ((w * 2) % 256) + ((w * 2 + 1) % 256) * 256;
            if parsed.words[r.first + w] != expected as u16 { abort("mixed word"); }
        }
    }
}
