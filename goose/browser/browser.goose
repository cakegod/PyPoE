import knowledge from "../knowledge";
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

fn browser_row(out: u8[>..]&, name: u8[:], kind: u8[:], detail: u8[:], note: u8[:], body: u8[:], file: u8[:] = "") {
    if out.len > 0 && out[out.len - 1] == '}' { out.push(','); }
    out.append("{\"name\":"); browser_string(out, name);
    out.append(",\"class_id\":"); browser_string(out, kind);
    out.append(",\"base_item\":"); browser_string(out, detail);
    out.append(",\"review_note\":"); browser_string(out, note);
    out.append(",\"draft\":"); browser_string(out, str(body, "\n"));
    if file.len > 0 { out.append(",\"file\":"); browser_string(out, file); }
    out.push('}');
}

fn browser_local(out: u8[>..]&, folder: u8[:], patch: u8[:], language: u8[:]) {
    let root = local_path(folder);
    var digest: u8[>..] = [];
    let build = pinned_build(root, patch, digest);
    let client = GemBuild { root, build, language_name(language), digest };
    write_stderr(str("Preparing base items and gems for PoE 2 ", build, "…\n"));
    out.append(",\"build\":"); browser_string(out, build);
    out.append(",\"language\":"); browser_string(out, client.lang);
    out.append(",\"bases\":[");
    let none: const u8[:][>..] = [];
    let req = WikiRequest { "item", 2, none[..], none[..], none[..], none[..], "", true };
    var art = Drafts { [], [] };
    var maps: MapItem[>..] = [];
    let any_item = item_filter("", "");
    equipment_rows(root, build, client.lang, req, false, maps[..], false, art, any_item, any_item) { name, kind, id, body, hold, mapping =>
        browser_row(out, name, kind, id, hold, body);
    };
    out.append("],\"gems\":[");
    var batch = GemBatch {};
    batch.project_catalogue(client, true, false);
    var jobs: GemFile[>..] = [];
    let held = gem_jobs(batch, jobs);
    if held > 0 { write_stderr(str(count_text(held), " gem drafts need review.\n")); }
    if batch.total("error") > 0 || jobs.len == 0 { fail("Incomplete gem data. Run gem check for details."); }
    for job in jobs {
        let row .= batch.records[job.row];
        browser_row(out, row.name, row.kind, str(row.variant, " / ", row.metadata), row.reasons, row.body, gem_filename(row.name, job.ordinal, row.status == "review"));
    }
    out.push(']');
}

fn browser_page(folder: u8[:] = "", patch: u8[:] = "", language: u8[:] = "", live: bool = false) -> u8[>..] {
    let template = embed_file("browser.html");
    let marker = "<!--catalog-->";
    let at = find(template, marker);
    var out: u8[>..] = [];
    out.append(template[..at]);
    with_uniques("embedded uniques", false) { root, records, choices, lookup =>
        out.append("{\"date\":");
        browser_string(out, field(root, "fetched_at"));
        out.append(",\"items\":[");
        for row in records {
            browser_row(out, field(row, "name"), field(row, "class_id"), field(row, "base_item"), field(row, "review_note"), render(row, false));
        }
        out.append("],\"aliases\":[");
        for choice, i in choices[records.len..] {
            if i > 0 { out.push(','); }
            out.push('[');
            browser_string(out, choice.name);
            format(out, ",", choice.target, "]");
        }
        out.push(']');
    };
    if live { out.append(",\"workspace\":true"); }
    if folder.len > 0 { browser_local(out, folder, patch, language); }
    out.push('}');
    out.append(template[at + marker.len..]);
    return out;
}

fn browser_command(options: u8[:][:]) {
    let help = "Usage: pypoe web [--data-dir DIR [--patch BUILD] [--language NAME]] [--no-open | --html]\n       pypoe web --knowledge STORE ENTITY [--no-open | --html]\n";
    if options.len >= 1 && options[0] == "--knowledge" {
        if options.len < 3 || options.len > 4 || (options.len == 4 && !contains(["--no-open", "--html"], options[3])) { write_stderr(help); exit(2); }
        let page = knowledge::inspect_page(options[1], "", options[2], 0, true);
        if options.len == 4 && options[3] == "--html" { write_stdout(page); return; }
        if browser_serve(page, if options.len == 4 { 0 } else { 1 }) != 0 { fail("Cannot start the local browser."); }
        return;
    }
    var mode:     u8[>..] = [];
    var folder:   u8[>..] = [];
    var patch:    u8[>..] = [];
    var language: u8[>..] = [];
    var i = 0;
    while i < options.len {
        let arg = options[i];
        i++;
        if arg == "--help" || arg == "-h" { write_stdout(help); return; }
        if mode.len == 0 && (arg == "--html" || arg == "--no-open") { mode.append(arg); continue; }
        if i >= options.len || options[i].len == 0 || starts_with(options[i], "-") { write_stderr(help); exit(2); }
        if arg == "--data-dir" && folder.len == 0 { folder.append(options[i]); }
        else if arg == "--patch" && patch.len == 0 { patch.append(options[i]); }
        else if arg == "--language" && language.len == 0 { language.append(options[i]); }
        else { write_stderr(help); exit(2); }
        i++;
    }
    if patch.len + language.len > 0 && folder.len == 0 { write_stderr(help); exit(2); }
    let page = browser_page(folder, patch, language, mode != "--html");
    if mode == "--html" { write_stdout(page); return; }
    if browser_serve(page, if mode == "--no-open" { 0 } else { 1 }) != 0 { fail("Cannot start the local browser. Try: pypoe web --html > items.html"); }
}
