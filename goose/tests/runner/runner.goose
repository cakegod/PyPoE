import std;
import os;

// Generate inputs first, then check the captured process results and filesystem.
struct Suite { root: const u8[:], emit: bool, index: i64 = 0 }
fn load(path: u8[:]) -> u8[>..] {
    var data: u8[>..] = [];
    if !read_file(path, data) { abort(path); }
    return data;
}
fn save(path: u8[:], text: u8[:]) { if !write_file(path, text) { abort(path); } }
fn folder(s: Suite&) -> u8[>..] { str(s.root, "/", s.index, ".dir") }
fn run(s: Suite&, command: u8[:], code: i64 = 0, input: u8[:] = "") -> u8[>..], u8[>..] {
    let base = str(s.root, "/", s.index);
    if s.emit {
        if starts_with(command, "@poe1|") { print(command); }
        else {
            if !make_dir(s.folder()) { abort(base); }
            save(str(base, ".in"), input);
            if command.len == 0 { print("@work"); } else { print("@work|", command); }
        }
        s.index++;
        return [], [];
    }
    s.index++;
    let status = load(str(base, ".status"));
    if status != str(code) { abort(str(command, ": expected ", code, ", got ", status, ": ", load(str(base, ".err")))); }
    return load(str(base, ".out")), load(str(base, ".err"));
}
fn absent(path: u8[:]) { if file_exists(path) || is_dir(path) { abort(str("unexpected output: ", path)); } }
fn has(text: u8[:], part: u8[:]) { if find(text, part) < 0 { abort(str("expected ", part, " in ", text)); } }
fn lacks(text: u8[:], part: u8[:]) { if find(text, part) >= 0 { abort(str("unexpected ", part, " in ", text)); } }
fn entries(dir: u8[:]) -> u8[>..] {
    var names: u8[>..] = [];
    if !list_dir(dir, names) { abort(dir); }
    return names;
}
fn setup(s: Suite&, path: u8[:], contents: u8[:]) {
    if !s.emit { return; }
    let dir = s.folder();
    if !make_dir(dir) { abort(dir); }
    save(str(dir, "/", path), contents);
}
fn snapshot(names: u8[:], aliases: u8[:] = "{}") -> u8[>..] {
    var data = str("{\"uniques\":[");
    for name, i in split(names, '|') {
        if i > 0 { data.push(','); }
        format(data, "{\"name\":\"", name, "\",\"base_item\":\"Crude Bow\",\"class_id\":\"Bow\"}");
    }
    format(data, "],\"aliases\":", aliases, "}");
    return data;
}
fn failure(s: Suite&, cmd: u8[:], code: i64, reason: u8[:]) -> u8[>..] {
    let out, err = s.run(cmd, code);
    if !s.emit {
        if out.len > 0 { abort(str(cmd, ": unexpected stdout: ", out)); }
        has(err, reason);
        lacks(err, "Traceback");
    }
    return err;
}
fn install(s: Suite&, path: u8[:], contents: u8[:]) {
    if !s.emit { return; }
    let dir = s.folder();
    if !make_dir(dir) { abort(dir); }
    for c, i in path { if c == '/' && !make_dir(str(dir, "/", path[..i])) { abort(path); } }
    save(str(dir, "/", path), contents);
}
