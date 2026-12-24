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

// A strict import must never select one of several definitions of a field.
fn snapshot_object(n: json::Node?) -> bool {
    guard n else { return false; }
    match n.val { Obj o => { if o.count > 64 { return false; } }, _ => { return false; } }
    var a = n.first; while a {
        var b = a.next; while b {
            if a.key == b.key { return false; }
            b .= b.next;
        }
        a .= a.next;
    }
    return true;
}
// Visible captures must not contain any suppression/missing marker, even
// when a malformed producer also supplied visible content or false flags.
fn snapshot_visible(n: json::Node?) -> bool {
    if !snapshot_object(n) { return false; }
    for key in ["missing", "invalid", "suppressed", "titlehidden", "revidhidden", "actionhidden", "loghidden", "texthidden", "contenthidden"] {
        if json::member(n, key) { return false; }
    }
    return true;
}
fn snapshot_array(n: json::Node?) -> bool {
    guard n else { return false; }
    return match n.val { Arr => true, _ => false };
}

// The complete snapshot mode exposes namespace and content model and requires
// every page to have exactly one revision with a visible main slot.
fn wiki_snapshot_pages_ids<F>(text: u8[:], all_namespaces: bool) -> bool {
    var nodes: json::Node[>..] = []; var decoded = str("");
    let root, error = json::parse(text, nodes, decoded);
    if !root || json::member(root, "error") || json::member(root, "continue") || json::member(root, "warnings") { return false; }
    let query = json::member(root, "query");
    let pages = json::member(query, "pages"); guard pages else { return false; }
    if all_namespaces && (!snapshot_visible(root) || !snapshot_visible(query) || !snapshot_array(pages) ||
        json::member(root, "errors") || json::member(root, "warning")) { return false; }
    var valid = true; var count = 0;
    json::each(pages) { page =>
        let title, ok = json::as_string(json::member(page, "title"));
        let ns, present = json::as_i64(json::member(page, "ns"));
        let revisions = json::member(page, "revisions");
        let page_id_node = json::member(page, "pageid");
        let page_id, pid_ok = json::as_i64(page_id_node);
        let observed_id = if !page_id_node { 0 } else if pid_ok && page_id > 0 { page_id } else { -1 };
        let latest_node = json::member(page, "lastrevid");
        let latest, latest_ok = json::as_i64(latest_node);
        let observed_latest = if !latest_node { 0 } else if latest_ok && latest > 0 { latest } else { -1 };
        if !ok || !present || title.len == 0 || contains(title, '\t') || contains(title, '\n') { valid = false; }
        else if !all_namespaces && (ns != 0 || json::member(page, "missing")) { F(title, ns, 0, 0, 0, "", ""); count++; }
        else if revisions {
            let rev = revisions.first;
            if !rev || rev.next { valid = false; }
            let id, number = json::as_i64(json::member(rev, "revid"));
            let slots = json::member(rev, "slots");
            let slot = json::member(slots, "main");
            let content, found = json::as_string(json::member(slot, "content"));
            let model, known = json::as_string(json::member(slot, "contentmodel"));
            if !found || !number || id <= 0 { valid = false; }
            else if all_namespaces && (
                ns < 0 || !known || model.len == 0 || !snapshot_visible(page) ||
                !snapshot_array(revisions) || !snapshot_visible(rev) ||
                !snapshot_visible(slots) || !snapshot_visible(slot)
            ) { valid = false; }
            else { F(title, ns, observed_id, observed_latest, id, model, content); count++; }
        } else { valid = false; }
    };
    return valid && count > 0;
}

// The original API intentionally tolerates snapshots without a page ID.
// Corpus callers use the ID-aware variant and require positive identities.
fn wiki_snapshot_pages<F>(text: u8[:], all_namespaces: bool) -> bool {
    return wiki_snapshot_pages_ids(text, all_namespaces) { title, ns, pageid, latest, revision, model, content =>
        F(title, ns, revision, model, content);
    };
}

// Existing draft comparison sees only main-namespace content (including
// missing articles). Keep that callback and its behavior unchanged.
fn wiki_snapshot<F>(text: u8[:]) -> bool {
    return wiki_snapshot_pages(text, false) { title, ns, revision, model, content => F(title, revision, content); };
}
