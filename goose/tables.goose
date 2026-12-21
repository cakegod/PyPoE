import std;
import binary;
import os;

struct TableOptions {
    game_id: i64, compact: bool, objects: bool, ascii_only: bool, virtual: bool, lengths: bool, parquet: bool,
}

struct TableSpec { name: const u8[:], header: i64 }

fn catalog(game_id: i64, patch: u8[:]) -> TableSpec[>..] {
    let source = embed_file("../.cache/goose/tables.tsv");
    var result: TableSpec[>..] = [];
    var latest: const u8[:]    = "";
    let lines = split(source, '\n');
    for line in lines {
        if line.len < 3 || line[0] != '0' + game_id { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        if game::at_least(patch, version) { latest = version; }
    }
    for line in lines {
        if line.len < 3 || line[0] != '0' + game_id { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        if version != latest { continue; }
        let name, index, present = split_once(entry, '\t');
        let offset, valid = parse_int(index);
        if !valid { fail("Invalid schema catalogue."); }
        result.push(TableSpec { name, offset });
    }
    return result;
}

fn find_tables(opts: TableOptions&, patch: u8[:], args: const u8[:][:]) {
    if args.len > 1 { usage("table find", "Quote a name or search phrase as one argument."); }
    if patch.len > 0 && opts.game_id == 1 { usage("table find", "Table names vary by patch only for PoE 2."); }
    let build = if patch.len > 0 { patch } else { embed_file("../.cache/goose/default-build") };
    let tables = catalog(opts.game_id, build);
    var choices: Choice[>..] = [];
    var keys:    u8[>..]     = [];
    for table, i in tables {
        let start = keys.len;
        keys.append(folded(table.name));
        choices.push(Choice { table.name, i, keys[start..] });
    }
    let hits = search(choices, choices.len, if args.len == 1 { args[0] } else { "" });
    for hit in hits { print(choices[hit.index].name); }
    if hits.len == 0 { print(""); }
}
