import std;
import os;
import lint from "../lint";
import support from "./support";

fn main() {
    let argv = args();
    if argv.len < 3 { abort("span_probe needs two sources"); }
    let n = support::node_span(argv[1], lint::NK_INT, 0);
    let s = support::node_span(argv[2], lint::NK_STRING, 0);
    print(n.line, " ", n.column, " ", n.end_line, " ", n.end_column);
    print(s.line, " ", s.column, " ", s.end_line, " ", s.end_column);
    if argv.len >= 5 {
        let b = support::binding_span(argv[3], argv[4], 0);
        print(b.line, " ", b.column, " ", b.end_line, " ", b.end_column);
    }
}
