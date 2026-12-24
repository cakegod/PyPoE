import std;

// The temporary Python selection adapter supplies client row IDs, not names.
fn monster_rows_worker(root: u8[:], patch: u8[:], language: u8[:], game_id: u8[:], kind: u8[:], input: u8[:][:]) {
    if kind != "lua" && kind != "template" { fail("Invalid draft format."); }
    if game_id != "1" && game_id != "2" { fail("Invalid monster draft game."); }
    if input.len == 0 || input.len > 250 { fail("Select between 1 and 250 monster rows."); }
    var selected: i64[>..] = [];
    for token in input {
        let row, ok = parse_int(token);
        if !ok || row < 0 { fail(str("Invalid monster row: ", token)); }
        selected.push(row);
    }
    var none: const u8[:][>..] = [];
    var r = WikiRequest { "monster", if game_id == "1" { 1 } else { 2 }, none[..], none[..], none[..], none[..], "", false };
    var out = Drafts { [], [] }; var rows = RowOptions {};
    monster_export(root, table_build(root, patch), language_name(language), r, rows, kind == "lua", out, null, true, selected[..]);
}
