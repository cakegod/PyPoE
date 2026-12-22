import game from "../game";
import std;
import os;

// Re-read the checked-in PoE 1 English ItemClasses, excluding schema startup.
fn main() {
    let a = args();
    if a.len != 3 { abort("expected project|index and repetitions"); }
    let reps, valid = parse_int(a[2]);
    if !valid || reps < 1 { abort("expected positive repetitions"); }
    let bytes = embed_file("../../tests/fixtures/minimal_data/Data/ItemClasses.datc64");
    let fields = game::schema(1, "", "ItemClasses");
    let t = game::open_dat(bytes, fields, 8);
    let id = t.column("Id"); let name = t.column("Name");
    var total = 0;
    for repeat in reps {
        if a[1] == "project" {
            for row in t.count {
                for col in [id, name] {
                    let s, ok = t.text(row, col);
                    if !ok { abort("bad test fixture"); }
                    total += s.len;
                    if s.len > 0 { total += s[0]; }
                }
            }
        } else if a[1] == "index" {
            var idx = game::RowIndex {};
            if !idx.build(t, id) { abort("bad fixture index"); }
            total += idx.lookup("VisualBowArrow") + idx.count();
        } else { abort("expected project or index"); }
    }
    print(total);
}
