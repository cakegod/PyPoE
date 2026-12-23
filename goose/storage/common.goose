namespace storage;
import std;
import os;

// Match AbstractFileSystemNode._checked_extract_name.
fn unsafe_node_name(name: u8[:]) -> bool {
    if name.len == 0 || name == "." || name == ".." { return true; }
    if contains(name, '/') || contains(name, '\\') { return true; }
    if name[0] == '/' || name[0] == '\\' { return true; }
    if name.len >= 2 && name[1] == ':' {
        let c = name[0];
        if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') { return true; }
    }
    return false;
}

fn checked_extract_name(name: u8[:]) -> u8[>..] {
    if unsafe_node_name(name) { return str("Unsafe file system node name: '", name, "'"); }
    return str("");
}

struct ExtractEntry {
    path:    const u8[:] = "",
    data:    const u8[:] = "",
    is_file: bool        = true,
}

fn ensure_folders(path: u8[:]) -> bool {
    if path.len == 0 || is_dir(path) { return true; }
    var current: u8[>..] = [];
    for c, i in path {
        current.push(c);
        if c == '/' && i > 0 && current.len > 1 && !is_dir(current[..]) {
            if !make_dir(current[..]) { return false; }
        }
    }
    return make_dir(current[..]) || is_dir(current[..]);
}

// Validate the entire tree before writing, like Python extract_to().
fn extract_tree(target_dir: u8[:], root_name: u8[:], entries: ExtractEntry[:]) -> u8[>..] {
    let root_error = checked_extract_name(root_name);
    if root_error.len > 0 { return root_error; }
    for entry in entries {
        if entry.path.len == 0 { return str("Unsafe file system node name: ''"); }
        for part in split(entry.path, '/') {
            let error = checked_extract_name(part);
            if error.len > 0 { return error; }
        }
    }
    let root_path = str(target_dir, "/", root_name);
    if !ensure_folders(root_path[..]) { return str("Cannot create directory: ", root_path); }
    for entry in entries {
        let path = str(root_path, "/", entry.path);
        if entry.is_file {
            let cut = last_slash(entry.path);
            if cut > 0 {
                let parent = str(root_path, "/", entry.path[..cut]);
                if !ensure_folders(parent[..]) { return str("Cannot create directory: ", parent); }
            }
            if !write_file(path[..], entry.data) { return str("Short write for ", path); }
        } else {
            if !ensure_folders(path[..]) { return str("Cannot create directory: ", path); }
        }
    }
    return str("");
}

fn last_slash(path: u8[:]) -> i64 {
    var cut = path.len;
    while cut > 0 && path[cut - 1] != '/' { cut--; }
    return if cut > 0 { cut - 1 } else { 0 };
}
