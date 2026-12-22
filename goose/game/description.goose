namespace game;
import std;

// A flat tree of borrowed spans, with sibling indices so nested parameters
// and mixed literal/tag bodies preserve source order without copying text.
struct Tag {
    parent: i64,
    id:     const u8[:] = "", parameter: const u8[:] = "", text: const u8[:] = "",
    first:  i64         = -1, next: i64 = -1,
}
enum TagMode { Body, Name, Parameter }
struct TagFrame { index: i64, mode: TagMode, last: i64 = -1, pending: bool = false, depth: i64 = 0 }

fn description(text: u8[:], nodes: Tag[>..]&) -> u8[>..] {
    nodes.clear();
    nodes.push(Tag { parent: -1 });
    var frames: TagFrame[>..<] = [];
    frames.push(TagFrame { 0, TagMode.Body });
    fn error(message: u8[:]) -> u8[>..] { return str(message, " in description text: '", text, "'"); }
    fn add(t: i64, part: u8[:]) {
        let f = frames[t];
        if f.last < 0 { nodes[f.index].first = nodes.len; }
        else { nodes[f.last].next = nodes.len; }
        frames[t].last = nodes.len;
        nodes.push(Tag { parent: f.index, text: part });
    }
    var at = 0;
    var start = 0;
    while at < text.len {
        let t = frames.len - 1;
        let frame = frames[t];
        let i = frame.index;
        let c = text[at];
        if frame.pending { frames[t].pending = false; }
        if starts_with(text[at..], "<<") {
            at += 2;
            while at < text.len && text[at] != '>' && text[at] != '<' { at++; }
            if !starts_with(text[at..], ">>") { return error("Unclosed literal double-angle tag"); }
            at += 2;
            continue;
        }
        if starts_with(text[at..], ">>") { return error("Unmatched closing double angle"); }
        if c == '<' {
            if frame.mode == TagMode.Name { return error("Unexpected nested opening tag"); }
            if frame.mode == TagMode.Parameter { if at > start { nodes[i].parameter = text[start..at]; } }
            else if at > start { add(t, text[start..at]); }
            add(t, "");
            frames.push(TagFrame { nodes.len - 1, TagMode.Name });
        } else if frame.mode != TagMode.Body {
            if c == '{' { return error("Unexpected opening brace in description tag"); }
            if c == '}' { return error("Unexpected closing brace in description tag"); }
            if c != ':' && c != '>' { at++; continue; }
            if frame.mode == TagMode.Name {
                if start == at { return error(if c == ':' { "Description tag is missing a name" } else { "Empty description tag" }); }
                nodes[i].id = text[start..at];
            } else if at > start { nodes[i].parameter = text[start..at]; }
            frames[t].mode = if c == ':' { TagMode.Parameter } else { TagMode.Body };
            frames[t].pending = c == '>';
        } else if c == '{' && frame.pending {
            // Consume only the first opening brace after the header.
        } else if c == '}' && t > 0 && frame.depth == 0 {
            if at > start { add(t, text[start..at]); }
            frames.pop();
        } else {
            if t > 0 && c == '{' { frames[t].depth++; }
            if t > 0 && c == '}' { frames[t].depth--; }
            at++; continue;
        }
        at++; start = at;
    }
    for frame in frames { if frame.mode != TagMode.Body { return error("Unclosed description tag"); } }
    for frame in frames { if frame.depth != 0 { return error("Unbalanced opening brace"); } }
    if start < at { add(frames.len - 1, text[start..at]); }
    return str("");
}
