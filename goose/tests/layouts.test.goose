import game from "../game";
import binary;
import std;
import testing;
import .layouts_helpers;
fn catalog_layouts(t: Test&) {
    for patch, i in ["poe1", "", "1.0.0.1", "1.0.0.4.3", "1.0.0.5.2", "1.0.1.1"] {
        let label: const u8[:] = if patch.len == 0 { "default" } else { patch };
        t.it(label) {
            let tables = game::catalog(if i == 0 { 1 } else { 2 }, patch);
            t.check(tables.len > 0);
            for word in [4, 8] {
                for table in tables {
                    if table.description.len != 0 { sample(t, table.name, table.description, word); }
                }
            }
        };
    }
}
