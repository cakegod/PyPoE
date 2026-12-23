import std;
import os;
import testing from "../../tools/vendor/goose-test/testing";
import storage from "../storage";

fn safe_entry() -> storage::ExtractEntry {
    return storage::ExtractEntry { "file.txt", "payload", true };
}

fn test_extract_to_rejects_unsafe_node_names(t: Test&) {
    let names = ["../escape", "dir/file", "dir\\file", ".", "..", ""];
    t.cases(6) { index =>
        let name = names[index];
        let base = t.sandbox();
        let out = str(base, "/out");
        let entry = safe_entry();
        var entries: storage::ExtractEntry[1] = [entry];
        let error = storage::extract_tree(out[..], name, entries[..]);
        t.contains(error[..], "Unsafe file system node name");
        t.equal(is_dir(out), false);
        t.equal(is_dir(str(base, "/escape")), false);
    };
}

fn test_extract_to_rejects_absolute_node_name(t: Test&) {
    let base = t.sandbox();
    let out = str(base, "/out");
    let escape = str(base, "/escape");
    let entry = safe_entry();
    var entries: storage::ExtractEntry[1] = [entry];
    let error = storage::extract_tree(out[..], escape[..], entries[..]);
    t.contains(error[..], "Unsafe file system node name");
    t.equal(is_dir(out), false);
    t.equal(is_dir(escape), false);
}

fn test_extract_to_writes_a_safe_tree(t: Test&) {
    let base = t.sandbox();
    let out = str(base, "/out");
    var entries: storage::ExtractEntry[1] = [safe_entry()];
    let error = storage::extract_tree(out[..], "root", entries[..]);
    t.equal(error, "");
    let file = str(out, "/root/file.txt");
    t.equal(file_exists(file), true);
    var raw: u8[>..] = [];
    t.truth(read_file(file, raw));
    t.equal(raw, "payload");
}
