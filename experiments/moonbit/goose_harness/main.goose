import std;
import os;
import binary;
import json;
import math;
import game from "./game";
import storage from "./storage";
import .tables.tables;
import .tables.table_json;

extern fn now_ns() -> i64;
extern fn note_ms(ms: i64);

fn folded(s: u8[:], mode: i32 = 0) -> u8[>..] {
    var out: u8[>..] = [];
    out.append(s);
    return out;
}

fn read_int(s: u8[:]) -> i64 {
    var value = 0;
    for c in s { value = value * 10 + (c - '0'); }
    return value;
}

fn fail(message: u8[:]) {
    write_stderr(str("Error: ", message, "\n"));
    exit(1);
}

fn quit(message: u8[:]) -> bool {
    write_stderr(str(message, "\n"));
    exit(1);
    return false;
}

fn main() {
    let argv = args();
    if argv.len < 6 { quit("usage: goose_bench write <dat> <header> <virtual> <variant> <name>"); }
    var data: u8[>..] = [];
    if !read_file(argv[1], data) { quit("cannot read dat"); }
    var header: u8[>..] = [];
    if !read_file(argv[2], header) { quit("cannot read header"); }
    var virtual_header: u8[>..] = [];
    if !read_file(argv[3], virtual_header) { quit("cannot read virtual header"); }
    let variant = read_int(argv[4]);
    let columns = game::layout("Id:int Name:ref|string Weight:double Flag:bool Tags:ref|list|ref|string Big:uint", 8);
    let table = game::open_dat(data, columns, 8);
    if table.width == 0 { quit("cannot open dat"); }
    let opts = TableOptions {
        1, variant < 4, variant % 4 >= 2, variant % 2 == 1, true, true, false,
    };
    let start = now_ns();
    write_json_table(table, argv[5], header, virtual_header, 42, opts, true);
    output(if opts.compact { "]" } else { "\n]" });
    let elapsed = (now_ns() - start) / 1000000;
    note_ms(elapsed);
}
