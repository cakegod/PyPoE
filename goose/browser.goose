import json;
import std;
import os;

extern fn browser_desktop() -> i32;
extern fn browser_serve(page: const u8[:], launch: i32) -> i32;

// JSON quoting alone doesn't stop the HTML parser ending a script element.
fn browser_string(out: u8[>..]&, value: u8[:]) {
    var encoded: u8[>..] = [];
    json::format_string(encoded, value);
    format_replaced(out, encoded, "<", "\\u003c");
}

fn browser_page() -> u8[>..] {
    let template = embed_file("browser.html");
    let marker = "<!--catalog-->";
    let at = find(template, marker);
    var out: u8[>..] = [];
    out.append(template[..at]);
    with_uniques("embedded uniques", false) { root, records, choices, lookup =>
        out.append("{\"date\":");
        browser_string(out, field(root, "fetched_at"));
        out.append(",\"items\":[");
        for row, i in records {
            if i > 0 { out.push(','); }
            out.push('{');
            for key in ["name", "class_id", "base_item", "review_note"] {
                format(out, "\"", key, "\":");
                browser_string(out, field(row, key));
                out.push(',');
            }
            out.append("\"draft\":");
            browser_string(out, str(render(row, false), "\n"));
            out.push('}');
        }
        out.append("],\"aliases\":[");
        for choice, i in choices[records.len..] {
            if i > 0 { out.push(','); }
            out.push('[');
            browser_string(out, choice.name);
            format(out, ",", choice.target, "]");
        }
        out.append("]}");
    };
    out.append(template[at + marker.len..]);
    return out;
}

fn browser_command(options: u8[:][:]) {
    let mode = if options.len == 0 { "" } else { options[0] };
    if options.len > 1 || (options.len == 1 && mode != "--html" && mode != "--no-open") {
        write_stdout("Usage: pypoe web [--no-open | --html]\n");
        if options.len != 1 || (mode != "--help" && mode != "-h") { exit(2); }
        return;
    }
    let page = browser_page();
    if mode == "--html" { write_stdout(page); return; }
    if browser_serve(page, if mode == "--no-open" { 0 } else { 1 }) != 0 { fail("Cannot start the local browser. Try: pypoe web --html > items.html"); }
}
