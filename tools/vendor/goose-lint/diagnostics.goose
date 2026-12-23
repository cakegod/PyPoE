import std;
import os;
import json;
import lint from "./lint";

// Reporting only: turn an already constructed Diagnostic into the stable
// text, short or JSON Lines wire format.
fn report(diag: lint::Diagnostic, source: u8[:], output: u8[:]) {
    var out: u8[>..] = [];
    if output == "json-lines" {
        out.append("{\"path\":"); json::format_string(out, diag.path);
        format(out, ",\"line\":", diag.line, ",\"column\":", diag.column, ",\"length\":", diag.length);
        out.append(",\"rule\":"); json::format_string(out, diag.rule);
        out.append(",\"group\":"); json::format_string(out, diag.group);
        out.append(",\"severity\":"); json::format_string(out, diag.severity);
        out.append(",\"message\":"); json::format_string(out, diag.message);
        out.append(",\"help\":"); json::format_string(out, diag.help);
        out.append("}\n");
        write_stdout(out);
        return;
    }
    format(out, diag.path, ":", diag.line, ":", diag.column, ": ", diag.severity, "[", diag.rule, "]: ", diag.message, "\n");
    if output == "text" {
        let start = diag.offset + 1 - diag.column;
        var end = diag.offset;
        while end < source.len && source[end] != '\n' && source[end] != '\r' { end++; }
        format(out, "  | ", source[start..end], "\n  | ");
        for c in source[start..diag.offset] {
            if c == '\t' { out.push(c); }
            else if (c & 0xc0) != 0x80 { out.push(' '); }
        }
        out.push_n('^', diag.length);
        format(out, "\n  = help: ", diag.help, "\n");
    }
    write_stderr(out);
}
