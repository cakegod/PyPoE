namespace formats;
import std;
import binary;

enum MatKind { Pair, Span }
struct MatRecord { kind: MatKind, key: u64, value: u64, start: u64, first: i64, count: i64 }

root struct MatTable {
    records: MatRecord[>..] = [],
    words:   u16[>..]       = [],
    error:   const u8[:]    = "",
}

fn parse_mat_table(raw: u8[:], table: MatTable&) -> bool {
    table.records.clear();
    table.words.clear();
    table.error = "";
    var pos: i64 = 0;
    let layout, a = binary::read_u32le(raw, pos);
    if !a { table.error = "Truncated mat_table header"; return false; }
    if layout != 2 { table.error = "Unknown mat_table layout"; return false; }
    pos += 4;
    let pair_count, b = binary::read_u32le(raw, pos);
    if !b { table.error = "Truncated mat_table header"; return false; }
    pos += 4;
    let pair_bytes = (pair_count as i64) * 16;
    if pair_bytes < 0 || pos + pair_bytes > raw.len { table.error = "Truncated mat_table section"; return false; }
    let pairs_start = pos;
    pos += pair_bytes;
    let span_count, c = binary::read_u32le(raw, pos);
    if !c { table.error = "Truncated mat_table header"; return false; }
    pos += 4;
    let span_bytes = (span_count as i64) * 14;
    if span_bytes < 0 || pos + span_bytes > raw.len { table.error = "Truncated mat_table section"; return false; }
    let spans_start = pos;
    pos += span_bytes;
    let word_count, d = binary::read_u32le(raw, pos);
    if !d { table.error = "Truncated mat_table header"; return false; }
    pos += 4;
    let word_bytes = (word_count as i64) * 2;
    if word_bytes < 0 || pos + word_bytes > raw.len { table.error = "Truncated mat_table section"; return false; }
    let words_start = pos;
    pos += word_bytes;
    if pos != raw.len { table.error = "Trailing mat_table bytes"; return false; }

    var previous: u64 = 0;
    var has_previous = false;
    for i in pair_count as i64 {
        let at = pairs_start + i * 16;
        let key, ok = binary::read_u64le(raw, at);
        let value, valid = binary::read_u64le(raw, at + 8);
        if !ok || !valid { table.error = "Truncated mat_table section"; return false; }
        if has_previous && key <= previous { table.error = "Unordered mat_table pair keys"; return false; }
        table.records.push(MatRecord { MatKind.Pair, key, value, 0, 0, 0 });
        previous = key;
        has_previous = true;
    }

    previous = 0;
    has_previous = false;
    var cursor: i64 = 0;
    for i in span_count as i64 {
        let at = spans_start + i * 14;
        let key, ok = binary::read_u64le(raw, at);
        let start, ok2 = binary::read_u32le(raw, at + 8);
        let size, ok3 = binary::read_u16le(raw, at + 12);
        if !ok || !ok2 || !ok3 { table.error = "Truncated mat_table section"; return false; }
        if has_previous && key <= previous { table.error = "Unordered mat_table span keys"; return false; }
        if start != cursor || (start + size) * 2 > word_bytes { table.error = "Invalid mat_table span"; return false; }
        let first = table.words.len;
        for j in size as i64 {
            let word, good = binary::read_u16le(raw, words_start + (start + j) * 2);
            if !good { table.error = "Invalid mat_table span"; return false; }
            table.words.push(word);
        }
        table.records.push(MatRecord { MatKind.Span, key, 0, start, first, size });
        previous = key;
        has_previous = true;
        cursor += size;
    }
    if cursor * 2 != word_bytes { table.error = "Unreferenced mat_table words"; return false; }
    return true;
}
