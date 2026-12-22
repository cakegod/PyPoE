import game from "../game";
import std;
import testing from "../../tools/vendor/goose-test/testing";
fn test_descriptions(t: Test&) {
    let rows = split(embed_file("fixtures/descriptions.tsv"), '\n');
    t.equal(rows.len, 23);
    t.cases(rows.len - 1) { index =>
        let line = rows[index];
        let row = split(line, '\t');
        var nodes: game::Tag[>..] = [];
        let message = game::description(row[0], nodes);
        if row[2].len > 0 {
            t.equal(message, str(row[2], " in description text: '", row[0], "'"));
        } else {
            t.equal(message, "");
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
            t.equal(rendered, row[1]);
        }
    };
}
