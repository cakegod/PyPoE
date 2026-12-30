import std;
import os;
import testing;
import storage from "../storage";
import .common_helpers;

fn extract_to_rejects_unsafe_node_names(t: Test&) {
    let names = ["../escape", "dir/file", "dir\\file", ".", "..", ""];
    t.each(6) { index =>
        let name = names[index];
        let base = t.temp_dir("", Scratch.Fresh);
        let out = str(base, "/out");
        let entry = safe_entry();
        var entries: storage::ExtractEntry[1] = [entry];
        let error = storage::extract_tree(out[..], name, entries[..]);
        t.check(find(error[..], "Unsafe file system node name") >= 0);
        t.equal(is_dir(out), false);
        t.equal(is_dir(str(base, "/escape")), false);
    };
}

fn extract_to_rejects_absolute_node_name(t: Test&) {
    let base = t.temp_dir("", Scratch.Fresh);
    let out = str(base, "/out");
    let escape = str(base, "/escape");
    let entry = safe_entry();
    var entries: storage::ExtractEntry[1] = [entry];
    let error = storage::extract_tree(out[..], escape[..], entries[..]);
    t.check(find(error[..], "Unsafe file system node name") >= 0);
    t.equal(is_dir(out), false);
    t.equal(is_dir(escape), false);
}

fn extract_to_writes_a_safe_tree(t: Test&) {
    let base = t.temp_dir("", Scratch.Fresh);
    let out = str(base, "/out");
    var entries: storage::ExtractEntry[1] = [safe_entry()];
    let error = storage::extract_tree(out[..], "root", entries[..]);
    t.equal(error, "");
    let file = str(out, "/root/file.txt");
    t.equal(file_exists(file), true);
    var raw: u8[>..] = [];
    t.check(read_file(file, raw));
    t.equal(raw, "payload");
}
