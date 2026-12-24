namespace profiling;
import std;
import json;

fn wiki_metadata(text: u8[:]) -> const u8[:] {
    var id: const u8[:] = text[..0];
    for line in split(text, '\n') {
        let key, value, found = split_once(line, '=');
        if !found || (trim(key) != "|metadata_id" && trim(key) != "|base_item_id") { continue; }
        if id.len > 0 || !starts_with(trim(value), "Metadata/") { return ""; }
        id = trim(value);
    }
    return id;
}

// Read formatversion=2 main slots. Missing articles have no revision.
fn wiki_snapshot<F>(text: u8[:]) -> bool {
    var nodes: json::Node[>..] = []; var decoded = str("");
    let root, error = json::parse(text, nodes, decoded);
    if !root || json::member(root, "error") || json::member(root, "continue") || json::member(root, "warnings") { return false; }
    let pages = json::member(json::member(root, "query"), "pages"); guard pages else { return false; }
    var valid = true; var count = 0;
    json::each(pages) { page =>
        let title, ok = json::as_string(json::member(page, "title"));
        let ns, present = json::as_i64(json::member(page, "ns"));
        let revisions = json::member(page, "revisions");
        if !ok || !present || title.len == 0 || contains(title, '\t') || contains(title, '\n') { valid = false; }
        else if ns != 0 || json::member(page, "missing") { F(title, 0, ""); count++; }
        else if revisions {
            let rev = revisions.first;
            if !rev || rev.next { valid = false; }
            let id, number = json::as_i64(json::member(rev, "revid"));
            let slot = json::member(json::member(rev, "slots"), "main");
            let content, found = json::as_string(json::member(slot, "content"));
            if !found || !number || id <= 0 { valid = false; }
            else { F(title, id, content); count++; }
        } else { valid = false; }
    };
    return valid && count > 0;
}
