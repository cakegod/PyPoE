import std;

// The legacy wiki builder retains row selection; Goose handles projection.
fn mod_rows_worker(root: u8[:], patch: u8[:], language: u8[:], kind: u8[:], input: u8[:][:]) {
    if kind != "lua" && kind != "template" { fail("Invalid draft format."); }
    if input.len == 0 || input.len > 250 { fail("Select between 1 and 250 modifier rows."); }
    var selected: i64[>..] = [];
    for token in input {
        let row, ok = parse_int(token);
        if !ok || row < 0 { fail(str("Invalid modifier row: ", token)); }
        selected.push(row);
    }
    var none: const u8[:][>..] = [];
    var r = WikiRequest { "mod", 1, none[..], none[..], none[..], none[..], "", false };
    var rows = RowOptions {}; var out = Drafts { [], [] };
    mod_export(root, table_build(root, patch), language_name(language), r, rows, kind == "lua", out, true, null, selected[..]);
}
