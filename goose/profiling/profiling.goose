namespace profiling;
import game from "../game";
import dictionary;
import std;

struct Profile {
    values: i64 = 0, nulls: i64 = 0, distinct: i64 = 0, empty_lists: i64 = 0,
    malformed: i64 = 0, checked: i64 = 0, invalid: i64 = 0,
    first_invalid: i64 = -1, first_element: i64 = -1, first_value: i64 = -1,
}

// A negative bound means no known row-index target. Zero is a real empty
// target. Borrow distinct keys from the DAT; discard the set after each field.
fn profile(t: game::Table&, c: game::Column, target_rows: i64) -> Profile {
    var result = Profile {};
    var seen = dictionary<const u8[:], bool> {};
    for row in t.count {
        let cells, valid = t.values(row, c);
        if !valid { result.malformed++; continue; }
        if cells.count == 0 { result.empty_lists++; }
        for i in cells.count {
            if cells.kind == game::Kind.Text {
                let offset = cells.integer(i);
                if offset < 8 || offset > t.data.len - t.base - 4 { result.malformed++; continue; }
                let start = t.base + offset;
                var end = start;
                let text, ok = game::utf16(t.data, end, true);
                if !ok { result.malformed++; continue; }
                seen.insert(t.data[start..end], true);
            } else {
                if cells.missing(i) { result.nulls++; continue; }
                let at = i * cells.size;
                // The second word in ref|out is not part of the row index.
                let width = if cells.kind == game::Kind.Ref { t.word } else { cells.size };
                seen.insert(cells.data[at..at + width], true);
                if target_rows >= 0 {
                    result.checked++;
                    let n = cells.integer(i);
                    if n < 0 || n >= target_rows {
                        if result.invalid == 0 { result.first_invalid = row; result.first_element = i; result.first_value = n; }
                        result.invalid++;
                    }
                }
            }
            result.values++;
        }
    }
    result.distinct = seen.count;
    return result;
}
