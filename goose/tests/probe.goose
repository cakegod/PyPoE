// Exercise library functions with inputs supplied by pytest. Only explicit
// application rejections can satisfy a negative test. An unhandled operation,
// malformed response, runtime error, or nonzero exit always fails the test.
import std;
import os;
import json;
import wire from "../wire";
import game from "../game";
import driver from "./driver";

fn main() {
    let argv = args();
    if argv.len == 1 { return; }
    var raw: u8[>..] = [];
    if argv.len == 3 && argv[2] == "--stream" {
        if !read_line(raw) { abort("missing request"); }
    } else {
        read_stdin(raw);
    }
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(raw, doc, decoded);
    guard root else { abort(err); }
    let w = wire::Writer {};
    exercise(argv[1], root, w);
    if w.out.len == 0 { abort(str("missing response for ", argv[1])); }
    write_stdout("ok\t"); write_stdout(w.out); write_stdout("\n");
}
