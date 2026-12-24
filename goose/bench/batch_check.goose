import std;
import os;
import json;
import binary;
import batchcheck from "../batchcheck";
extern fn quit(status: i32) = "exit";
fn main() {
    let a = args();
    let help = "Usage: batch-check check DIR | hash [BATCH OPTIONS] | bench [--runs N] [--max-cpu SECONDS] [BATCH OPTIONS]\n       [--expect-sha256 HASH] [--page-list FILE (hash/check)]\n";
    if a.len == 2 && a[1] == "--help" { write_stdout(help); return; }
    if a.len < 2 { write_stderr(help); quit(2); return; }
    var opts = batchcheck::Options { mode: a[1] };
    var words: (const u8[:])[>..] = []; for word in a[2..] { words.push(word); }
    if !batchcheck::parse(words, opts) { write_stderr(help); quit(2); return; }
    quit(opts.run());
}
