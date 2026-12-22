import std;
import os;
import json;
import lint from "./lint";

fn level_name(level: lint::Level) -> const u8[:] {
    if level == lint::Level.Allow { return "allow"; }
    if level == lint::Level.Warn { return "warn"; }
    return "deny";
}
fn diagnostic(path: u8[:], source: u8[:], hit: lint::Hit, level: lint::Level, output: u8[:]) {
    let rule = lint::rules[hit.rule];
    let severity = if level == lint::Level.Warn { "warning" } else { "error" };
    var out: u8[>..] = [];
    if output == "json-lines" {
        out.append("{\"path\":"); json::format_string(out, path);
        format(out, ",\"line\":", hit.line, ",\"column\":", hit.column, ",\"length\":", hit.width);
        out.append(",\"rule\":"); json::format_string(out, rule.id);
        out.append(",\"group\":"); json::format_string(out, rule.group);
        out.append(",\"severity\":"); json::format_string(out, severity);
        out.append(",\"message\":"); json::format_string(out, rule.message);
        out.append(",\"help\":"); json::format_string(out, rule.help);
        out.append("}\n");
        write_stdout(out);
        return;
    }
    format(out, path, ":", hit.line, ":", hit.column, ": ", severity, "[", rule.id, "]: ", rule.message, "\n");
    if output == "text" {
        let start = hit.offset + 1 - hit.column;
        var end = hit.offset;
        while end < source.len && source[end] != '\n' && source[end] != '\r' { end++; }
        format(out, "  | ", source[start..end], "\n  | ");
        for c in source[start..hit.offset] {
            if c == '\t' { out.push(c); }
            else if (c & 0xc0) != 0x80 { out.push(' '); }
        }
        out.push_n('^', hit.width);
        format(out, "\n  = help: ", rule.help, "\n");
    }
    write_stderr(out);
}
