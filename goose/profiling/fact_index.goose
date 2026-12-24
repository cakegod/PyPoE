namespace fact_index;
import std;

// Keep each borrowed key once, in encounter order. The probe table holds
// only its 32-bit dense ID and a hash tag; equality always checks the bytes.
struct TextSlot { id: i32, tag: u32 }
struct TextIndex {
    keys:  const (const u8[:])[:] = default<const (const u8[:])[:]>(),
    slots: TextSlot[>..<]         = [],
}
fn text_tag(text: u8[:]) -> u32 { (hash(text) as! u32) | 2147483648 }
fn locate(index: TextIndex&, key: u8[:], tag: u32) -> i64 {
    let mask = index.slots.len - 1;
    var at = tag & mask;
    loop {
        let slot = index.slots[at];
        if slot.tag == 0 || (slot.tag == tag && index.keys[slot.id] == key) { return at; }
        at = (at + 1) & mask;
    }
}
fn grow(index: TextIndex&) {
    let old = index.slots.len;
    if old >= 2147483648 { abort("fact index limit"); }
    let size = max(8, old * 2); let mask = size - 1;
    index.slots.resize(size, TextSlot { 0, 0 });
    if old == 0 { return; }
    // Same cyclic relocation principle as the standard dictionary: start
    // just after an empty slot so that an unmoved probe run stays intact.
    var start = 0;
    while index.slots[start].tag != 0 { start++; }
    for i in 1..old {
        let pos = (start + i) & (old - 1); let entry = index.slots[pos];
        if entry.tag == 0 { continue; }
        index.slots[pos].tag = 0;
        var at = entry.tag & mask;
        while index.slots[at].tag != 0 { at = (at + 1) & mask; }
        index.slots[at] = entry;
    }
}
fn get(index: TextIndex&, key: u8[:]) -> i32? {
    if index.slots.len == 0 { return null; }
    let at = index.locate(key, text_tag(key));
    if index.slots[at].tag == 0 { return null; }
    return index.slots[at].id;
}
fn contains(index: TextIndex&, key: u8[:]) -> bool { index.get(key) != null }
fn intern(index: TextIndex&, keys: const u8[:][>..]&, key: u8[:]) -> i32, bool {
    if index.slots.len == 0 || (index.keys.len + 1) * 3 > index.slots.len * 2 { index.grow(); }
    let tag = text_tag(key); let at = index.locate(key, tag);
    if index.slots[at].tag != 0 { return index.slots[at].id, false; }
    if index.keys.len >= 2147483647 { abort("fact index limit"); }
    let id = index.keys.len as i32;
    keys.push(key); index.keys = keys[..]; index.slots[at] = TextSlot { id, tag };
    return id, true;
}
struct FactIndex { occurrences: const i64[:] = default<const i64[:]>(), rows: TextIndex = TextIndex {} }
fn get(index: FactIndex&, row: u8[:]) -> const i64? {
    let id = index.rows.get(row); guard id else { return null; }
    return index.occurrences[id];
}
fn contains(index: FactIndex&, row: u8[:]) -> bool { index.rows.contains(row) }
fn record(index: FactIndex&, keys: const u8[:][>..]&, occurrences: i64[>..]&, row: u8[:]) -> bool {
    let id, fresh = index.rows.intern(keys, row);
    if fresh { occurrences.push(1); index.occurrences = occurrences[..]; } else { occurrences[id]++; }
    return fresh;
}
