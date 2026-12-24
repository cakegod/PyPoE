namespace maintainer;
import .wikitext;
import std;

// The supplied title is already normalized by wiki_title. Validate it against
// this wiki's observed namespace number, rather than assuming a prefix.
fn wiki_api_title_chars(title: u8[:]) -> bool {
    if title.len == 0 || title.len > 512 { return false; }
    for ch in title { if ch < 0x20 || ch == 0x7f || contains("#<>[]|{}", ch) { return false; } }
    return true;
}
fn wiki_api_title(ns: i64, title: u8[:]) -> bool {
    if !wiki_api_title_chars(title) { return false; }
    let prefix, rest, named = split_once(title, ':');
    if !named { return ns == 0; }
    // English MediaWiki titles and PoE2Wiki's repository-configured data
    // namespaces (pypoe/support/sites.py). Unknown namespace numbers require
    // site-specific metadata rather than guessing from a prefix.
    let standard = ["", "Talk", "User", "User talk", "Path of Exile 2 Wiki", "Path of Exile 2 Wiki talk",
                    "File", "File talk", "MediaWiki", "MediaWiki talk", "Template", "Template talk",
                    "Help", "Help talk", "Category", "Category talk"];
    for name, id in standard {
        if name.len > 0 && prefix == name { return ns == id && rest.len > 0; }
    }
    let custom = ["Buff", "Passive Skill", "Modifier", "Monster", "Stat", "Skill", "Area", "Guide", "Map"];
    for name, offset in custom {
        if prefix == name { return ns == 10000 + 2 * offset && rest.len > 0; }
    }
    if prefix == "Widget" { return ns == 274 && rest.len > 0; }
    if prefix == "Module" { return ns == 828 && rest.len > 0; }
    if prefix == "Module talk" { return ns == 829 && rest.len > 0; }
    return ns == 0 && wiki_namespace(prefix).len == 0;
}
