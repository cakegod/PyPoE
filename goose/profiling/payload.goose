namespace profiling;
import std;

// Marker-relative half-open ranges, collected only after the reader validates
// the complete payload. Element -1 identifies the list itself or a scalar.
struct Payload { start: i64, end: i64, column: i32, row: i32, element: i32 }
struct Coverage { shared: i64 = 0, overlaps: i64 = 0, unclaimed: i64 = 0 }

// Keep the furthest end, not just the previous end: a short nested range
// must not hide a second collision. Exact aliases count once toward coverage.
fn audit<F>(spans: Payload[>..]&, limit: i64) -> Coverage {
    sort(spans) { a, b =>
        if a.start != b.start { a.start < b.start }
        else if a.end != b.end { a.end > b.end }
        else if a.column != b.column { a.column < b.column }
        else if a.row != b.row { a.row < b.row }
        else { a.element < b.element }
    };
    var result = Coverage {};
    var owner = Payload { 8, 8, -1, -1, -1 };
    for span, i in spans {
        if i > 0 && span.start == spans[i - 1].start && span.end == spans[i - 1].end {
            result.shared++;
            continue;
        }
        if span.start != owner.end {
            if span.start < owner.end { result.overlaps++; }
            else { result.unclaimed += span.start - owner.end; }
            F(owner, span);
        }
        if span.end > owner.end { owner = span; }
    }
    if limit > owner.end {
        result.unclaimed += limit - owner.end;
        F(owner, Payload { limit, limit, -1, -1, -1 });
    }
    return result;
}
