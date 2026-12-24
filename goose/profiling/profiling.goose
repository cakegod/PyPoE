namespace profiling;
import .graph;
import .routes;
import .logic;
import .learning;
import .constraints;
import .equality;
import .payload;
import .evolution;
import .recovery;
import .discovery;
import .history;
import .items;
import .render_inputs;
import .export_audit;
import .gem_audit;
import .semantic;
import .thaumaturgy;
import .skill_sources;
import .facts;
import .patterns;
import .claims;
import .prose;
import .supports;
import .contexts;
import .editor;
import .mechanic_checks;
import .revisions;
import game from "../game";
import dictionary;
import std;
import binary;

struct Profile {
    values:        i64 = 0, nulls: i64 = 0, distinct: i64 = 0, empty_lists: i64 = 0,
    malformed:     i64 = 0, checked: i64 = 0, invalid: i64 = 0,
    blank:         i64 = 0, unmatched_blank: i64 = 0, normal_f32: i64 = 0,
    low:           i64 = 0, high: i64 = 0, peak: i64 = 0, zeros: i64 = 0, minus_ones: i64 = 0,
    first_invalid: i64 = -1, first_element: i64 = -1, first_value: i64 = -1,
}

// A negative bound means no known row-index target. Zero is a real empty
// target. Borrow distinct keys from the DAT; discard the set after each field.
fn profile(t: game::Table&, c: game::Column, target_rows: i64, origin: i64 = 0, keys: game::RowIndex? = null, graph: Graph? = null, spans: Payload[>..]? = null, column: i64 = 0) -> Profile {
    var result = Profile {};
    // A scalar byte has no null sentinel or payload. When it isn't a join,
    // a strided histogram gives the exact statistics without decoding each cell.
    if !c.many && c.size == 1 && (c.kind == game::Kind.Flag || c.kind == game::Kind.Signed || c.kind == game::Kind.Unsigned)
        && target_rows < 0 && !keys && c.offset >= 0 && c.offset < t.width {
        var small: i64[256] = [0; 256];
        var at = 4 + c.offset;
        for row in t.count { small[t.data[at]]++; at += t.width; }
        for count, raw in small {
            if count == 0 { continue; }
            let n: i64 = if c.kind == game::Kind.Signed { (raw as u8) as! i8 } else { raw };
            if result.distinct == 0 || n < result.low { result.low = n; }
            if result.distinct == 0 || n > result.high { result.high = n; }
            result.distinct++; result.peak = max(result.peak, count);
        }
        result.values = t.count;
        result.zeros = small[0];
        if c.kind == game::Kind.Signed { result.minus_ones = small[255]; }
        return result;
    }
    var seen = dictionary<const u8[:], i64> {};
    for row in t.count {
        let cells, valid = t.values(row, c);
        if !valid { result.malformed++; continue; }
        if cells.count == 0 { result.empty_lists++; }
        if spans && cells.count > 0 && (c.many || c.kind == game::Kind.IntPointer) {
            let at = 4 + row * t.width + c.offset + (if c.many { t.word } else { 0 });
            let start = game::pointer(t.data, at, t.word);
            spans.push(Payload { start, start + cells.data.len, column as i32, row as i32, -1 });
        }
        for i in cells.count {
            var match_row = -1;
            var bad = false;
            var n = -1;
            if cells.kind == game::Kind.Text {
                let offset = cells.integer(i);
                if offset < 8 || offset > t.data.len - t.base - 4 { result.malformed++; continue; }
                let start = t.base + offset;
                var end = start;
                let text, ok = game::utf16(t.data, end, true);
                if !ok { result.malformed++; continue; }
                // utf16 leaves the cursor on the second zero unit.
                if spans {
                    spans.push(Payload { offset, end + 2 - t.base, column as i32, row as i32, if c.many { i as i32 } else { -1 } });
                }
                if text.len == 0 { result.blank++; }
                seen.update(t.data[start..end], 0) { count => count++; result.peak = max(result.peak, count); };
                if keys { result.checked++; match_row = keys.lookup(text); bad = match_row < 0; }
                if bad && text.len == 0 { result.unmatched_blank++; }
            } else {
                if cells.missing(i) { result.nulls++; continue; }
                let at = i * cells.size;
                // The second word in ref|out is not part of the row index.
                let width = if cells.kind == game::Kind.Ref { t.word } else { cells.size };
                seen.update(cells.data[at..at + width], 0) { count => count++; result.peak = max(result.peak, count); };
                if cells.kind != game::Kind.Float {
                    n = cells.integer(i);
                    // Alternative interpretation only: exclude zero, subnormal, NaN and infinity.
                    if cells.size == 4 && (cells.kind == game::Kind.Signed || cells.kind == game::Kind.Unsigned) {
                        let exponent = (n >> 23) & 255;
                        if exponent > 0 && exponent < 255 { result.normal_f32++; }
                    }
                    if result.values == 0 || n < result.low { result.low = n; }
                    if result.values == 0 || n > result.high { result.high = n; }
                    if n == 0 { result.zeros++; }
                    if n == -1 { result.minus_ones++; }
                    if keys { result.checked++; match_row = keys.lookup(n); bad = match_row < 0; }
                    else if target_rows >= 0 {
                        result.checked++;
                        // Compare before subtracting; the difference may exceed signed i64.
                        bad = n < origin || (n as! u64) - (origin as! u64) >= target_rows as u64;
                        if !bad { match_row = n - origin; }
                    }
                }
            }
            if bad {
                if result.invalid == 0 { result.first_invalid = row; result.first_element = i; result.first_value = n; }
                result.invalid++;
            }
            if graph && match_row >= 0 { graph.add(row, match_row, i); }
            result.values++;
        }
    }
    result.distinct = seen.count;
    return result;
}

// A plausible first marker is evidence of a stride, not proof of a schema.
fn shape(data: u8[:]) -> i64, i64 {
    let count, ok = binary::read_u32le(data, 0);
    if !ok || data.len < 12 { return -1, -1; }
    let bytes = find(data[4..], "\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb");
    if count == 0 && bytes == 0 { return 0, 0; }
    if count == 0 || bytes <= 0 || bytes % count != 0 { return -1, -1; }
    return count, bytes / count;
}
