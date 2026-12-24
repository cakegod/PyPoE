namespace game;
import std;
import dictionary;

fn each_layout<F>(game_id: i64, patch: u8[:]) {
    let source = embed_file("../data/schema.tsv");
    for line in split(source, '\n') {
        if line.len < 3 || line[0] != '0' + game_id { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        let table, description, found = split_once(entry, '\t');
        if found && at_least(patch, version) { F(table, description); }
    }
}

fn schema(game_id: i64, patch: u8[:], name: u8[:], word: i64 = 8) -> Column[>..] {
    var selected: const u8[:] = "";
    each_layout(game_id, patch) { table, description => if table == name { selected = description; } };
    return layout(selected, word, name);
}

struct TableSpec { name: const u8[:], header: i64, description: const u8[:] }

fn catalog(game_id: i64, patch: u8[:]) -> TableSpec[>..] {
    let source = embed_file("../data/tables.tsv");
    var result: TableSpec[>..] = [];
    var latest: const u8[:]    = "";
    let lines = split(source, '\n');
    for line in lines {
        if line.len < 3 || line[0] != '0' + game_id { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        if game::at_least(patch, version) { latest = version; }
    }
    var layouts = dictionary<const u8[:], const u8[:]> {};
    each_layout(game_id, patch) { name, description => layouts.insert(name, description); };
    for line in lines {
        if line.len < 3 || line[0] != '0' + game_id { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        if version != latest { continue; }
        let name, index, present = split_once(entry, '\t');
        let offset, valid = parse_int(index);
        let description = layouts.get(name[..name.len - 4]);
        guard description else { abort(name); }
        if !valid { abort("Invalid schema catalogue."); }
        result.push(TableSpec { name, offset, description });
    }
    return result;
}

fn layout_digest_for(game_id: i64, patch: u8[:]) -> const u8[:] {
    let source = embed_file("../data/layout-digests.tsv");
    var selected_version: const u8[:] = "-";
    var selected_digest:  const u8[:] = "";
    for line in split(source, '\n') {
        if line.len < 3 || line[0] != '0' + game_id || line[1] != '\t' { continue; }
        let version, digest, ok = split_once(line[2..], '\t');
        if !ok || !at_least(patch, version) { continue; }
        if selected_version != version { selected_version = version; selected_digest = ""; }
        selected_digest = digest;
    }
    return selected_digest;
}

fn schema_key(game_id: i64, patch: u8[:], table: u8[:]) -> const u8[:] {
    let source = embed_file("../data/schema-keys.tsv");
    var selected_version: const u8[:] = "-";
    var selected_key:     const u8[:] = "-";
    for line in split(source, '\n') {
        if line.len < 3 || line[0] != '0' + game_id || line[1] != '\t' { continue; }
        let version, rest, ok = split_once(line[2..], '\t');
        if !ok || !at_least(patch, version) { continue; }
        if selected_version != version { selected_version = version; selected_key = "-"; }
        let name, key, found = split_once(rest, '\t');
        if found && name == table { selected_key = key; }
    }
    if selected_key == "-" { return ""; }
    return selected_key;
}

fn candidates(name: u8[:], path: u8[:], id: i64, language: u8[:], prefer64: bool = true) -> u8[][>..] {
    var paths: u8[][>..] = [];
    if contains(path, '/') { paths.push(str(path)); return paths; }
    let stem = name[..name.len - 4];
    let only64 = ends_with(path, ".dat64") || ends_with(path, ".datc64");
    let suffixes = if prefer64 || only64 { [".datc64", ".dat64", ".dat"] } else { [".dat", ".datc64", ".dat64"] };
    for local in [true, false] {
        if local && language == "English" { continue; }
        for prefix in ["Data/Balance/", "Data/"] {
            if id == 1 && prefix != "Data/" { continue; }
            for suffix in suffixes {
                if suffix == ".dat" && only64 { continue; }
                let file = str(prefix, if local { language } else { "" }, if local { "/" } else { "" }, stem, suffix);
                paths.push(copy(file));
            }
        }
    }
    return paths;
}
