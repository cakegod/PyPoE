namespace lint;
import std;
import .rules;

// Diagnostic construction is separate from matching and from rendering. The
// reporter receives only this data and the source text needed for excerpts.
struct Diagnostic {
    path:     const u8[:],
    rule:     const u8[:],
    group:    const u8[:],
    severity: const u8[:],
    line:     i64,
    column:   i64,
    length:   i64,
    offset:   i64,
    message:  const u8[:],
    help:     const u8[:],
}

fn make_diagnostic(path: u8[:], hit: Hit, level: Level) -> Diagnostic {
    let meta = rules[hit.rule];
    return Diagnostic {
        path:     path, rule: meta.id, group: meta.group,
        severity: if level == Level.Warn { "warning" } else { "error" },
        line:     hit.line, column: hit.column, length: hit.width,
        offset:   hit.offset, message: meta.message, help: meta.help,
    };
}
