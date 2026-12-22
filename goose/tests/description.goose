import game from "../game";
import std;
import os;
fn main() {
    var count = 0;
    for line in split(embed_file("../../.cache/goose/descriptions.tsv"), '\n') {
        if line.len == 0 { continue; }
        let row = split(line, '\t');
        var nodes: game::Tag[>..] = [];
        let message = game::description(row[0], nodes);
        if row[2].len > 0 {
            if message != str(row[2], " in description text: '", row[0], "'") { abort(line); }
        } else {
            if message.len != 0 { abort(message); }
            var rendered: u8[>..] = [];
            recursive fn render(i: i64) {
                let node = nodes[i];
                if node.id.len > 0 {
                    format(rendered, "<", node.id);
                    if node.parameter.len > 0 { format(rendered, " attr=\"", node.parameter, "\""); }
                    rendered.push('>');
                }
                rendered.append(node.text);
                var child = node.first;
                while child >= 0 {
                    if nodes[child].parent != i { abort(line); }
                    render(child);
                    child = nodes[child].next;
                }
                if node.id.len > 0 { format(rendered, "</", node.id, ">"); }
            }
            render(0);
            if rendered != row[1] { abort(str(line, " saw ", rendered)); }
        }
        count++;
    }
    if count < 22 { abort("missing tag cases"); }
}
