import game from "../game";
import formats from "../formats";
import storage from "../storage";
import gems from "../gems";
// Split a read-only API snapshot into safe, revision-keyed files for gem inspect.
import profiling from "../profiling";
import std;
import os;

fn main() {
    let a = args(); if a.len != 3 { abort("wiki_snapshot API_JSON OUTPUT_DIRECTORY"); }
    var text = str(""); if !read_file(a[1], text) { abort(a[1]); }
    var manifest = str("");
    let valid = profiling::wiki_snapshot(text) { title, revision, content =>
        let metadata = profiling::wiki_metadata(content);
        if revision > 0 && !write_file(str(a[2], "/", revision, ".wiki"), content) { abort(title); }
        format(manifest, title, "\t", revision, "\t", metadata, "\n");
    };
    if !valid { abort("Invalid or truncated MediaWiki response"); }
    write_stdout(manifest);
}
