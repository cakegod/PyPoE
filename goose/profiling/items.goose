namespace profiling;
import dictionary;
import std;

// Only the native PoE 2 item export stream, not arbitrary wiki markup.
root struct ItemDrafts {
    ids: const u8[:][>..] = [],
    pages: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
}

fn index_items(d: ItemDrafts&, text: u8[:]) -> bool {
    var start = 0;
    while start < text.len {
        let tail = text[start..];
        if !starts_with(tail, "{{Item\n") { return false; }
        let next = find(tail, "\n\n{{Item\n");
        let end = if next >= 0 { next } else if ends_with(tail, "\n") { tail.len - 1 } else { tail.len };
        let page = tail[..end];
        if !ends_with(page, "\n}}") { return false; }
        let prefix, rest, present = split_once(page, "\n|metadata_id = ");
        if !present || find(rest, "\n|metadata_id = ") >= 0 { return false; }
        let id, suffix, complete = split_once(rest, '\n');
        if !complete || !starts_with(id, "Metadata/Items/") || !d.pages.insert(id, page) { return false; }
        d.ids.push(id);
        start += end + 2;
    }
    return d.ids.len > 0;
}
