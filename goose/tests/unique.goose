import os;
import std;
fn main() {
    var text: u8[>..] = [];
    read_stdin(text);
    if !starts_with(text, "{{Item\n|name = Widowhail\n") || !ends_with(text, "}}\n") { abort("expected one Widowhail item draft"); }
    for field in ["|base_item = Crude Bow\n", "|rarity_id = unique\n", "|explicit1_text = (150-250)% increased bonuses gained from Equipped Quiver\n"] {
        if find(text, field) < 0 { abort(str("missing field: ", field)); }
    }
}
