// Independent contract for the checked-in PoE 1 ItemClasses fixture.
import os;
import json;
import std;

fn integer(node: json::Node?, expected: i64) {
    let value, ok = json::as_i64(node);
    if !ok || value != expected { abort(str("expected integer ", expected)); }
}

fn label(node: json::Node?, expected: u8[:]) {
    let value, ok = json::as_string(node);
    if !ok || value != expected { abort(str("expected string ", expected)); }
}

fn array(node: json::Node?, expected: i64) {
    guard node else { abort("missing array"); }
    match node.val {
        Arr a => { if a.count != expected { abort(str("expected array length ", expected)); } },
        _ => { abort("expected array"); },
    }
}

fn main() {
    var text: u8[>..] = [];
    read_stdin(text);
    let argv = args();
    let compact = argv.len == 2 && argv[1] == "--compact";
    if !ends_with(text, "\n") || (find(text, "\n") == text.len - 1) != compact { abort("incorrect JSON line breaks"); }
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    guard root else { abort(err); }
    array(root, 1);
    let table = root.first;
    label(json::member(table, "filename"), "ItemClasses.dat");
    integer(json::member(table, "record_length"), 153);
    let header = json::member(table, "header");
    let id = json::member(header, "Id");
    label(json::member(id, "type"), "ref|string");
    integer(json::member(id, "rowid"), 0);
    let rows = json::member(table, "data");
    guard rows else { abort("missing rows"); }
    array(rows, 105);
    var i = 0;
    json::each(rows) { row =>
        if i == 0 {
            label(json::member(row, "Id"), "LifeFlask");
            label(json::member(row, "Name"), "Life Flasks");
            array(json::member(row, "IdentifyAchievements"), 0);
            let missing = json::member(row, "PickedUpQuest");
            guard missing else { abort("omitted nullable column"); }
            match missing.val { Null => {}, _ => { abort("expected JSON null"); } }
            let flag, ok = json::as_bool(json::member(row, "CanBeCorrupted"));
            if !ok || !flag { abort("expected true boolean"); }
        }
        if i == 25 {
            let ids = json::member(row, "IdentifyAchievements");
            guard ids else { abort("missing list"); }
            array(ids, 1);
            integer(ids.first, 9539);
        }
        if i == 104 {
            label(json::member(row, "Id"), "VisualBowArrow");
            label(json::member(row, "Name"), "");
        }
        i++;
    };
    print("Validated exported ItemClasses metadata and JSON values");
}
