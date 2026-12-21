namespace formats;
import std;

fn normalize_path(s: u8[:], out: u8[>..]&) {
    for c in s {
        if c == '\\' { out.push('/'); } else { out.push(c); }
    }
}

fn table_key(name: u8[:]) -> u8[>..] {
    var normalized: u8[>..] = [];
    normalize_path(name, normalized);
    var start = 0;
    for c, i in normalized { if c == '/' { start = i + 1; } }
    var base: const u8[:] = normalized[start..];
    for suffix in [".datc64", ".dat64", ".dat"] {
        if ends_with(base, suffix) { base = base[..base.len - suffix.len]; break; }
    }
    return str(base, ".dat");
}

fn table_is_64bit(path: u8[:]) -> bool {
    return ends_with(path, ".datc64") || ends_with(path, ".dat64");
}

fn table_candidates(name: u8[:], sequel: i64, language: u8[:], prefer_x64: i64, arena: u8[>..]&, out: const u8[:][>..]&) {
    if contains(name, '/') || contains(name, '\\') {
        let start = arena.len;
        normalize_path(name, arena);
        out.push(arena[start..]);
        return;
    }
    let key = table_key(name);
    let stem = key[..key.len - 4];
    var prefer = prefer_x64;
    if prefer < 0 { prefer = if sequel == 2 { 1 } else { 0 }; }
    var suffixes: const u8[:][>..] = [];
    if table_is_64bit(name) { suffixes.push(".datc64"); suffixes.push(".dat64"); }
    else if prefer != 0 { suffixes.push(".datc64"); suffixes.push(".dat64"); suffixes.push(".dat"); }
    else { suffixes.push(".dat"); suffixes.push(".datc64"); suffixes.push(".dat64"); }
    var roots: const u8[:][>..] = [];
    if sequel == 2 { roots.push("Data/Balance"); roots.push("Data"); }
    else { roots.push("Data"); }
    if language.len > 0 && language != "English" {
        for root in roots {
            let start = arena.len;
            format(arena, root, "/", language);
            out.push(arena[start..]);
        }
    }
    for root in roots {
        let start = arena.len;
        arena.append(root);
        let full = arena[start..];
        for suffix in suffixes {
            let s = arena.len;
            format(arena, full, "/", stem, suffix);
            out.push(arena[s..]);
        }
    }
}

fn find_table<F>(name: u8[:], sequel: i64, language: u8[:], prefer_x64: i64, arena: u8[>..]&, tried: const u8[:][>..]&) -> const u8[:] {
    var candidates: const u8[:][>..] = [];
    table_candidates(name, sequel, language, prefer_x64, arena, candidates);
    for path in candidates {
        tried.push(path);
        if F(path) { return path; }
    }
    return "";
}
