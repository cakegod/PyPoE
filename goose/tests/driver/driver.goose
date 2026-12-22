import .dat;
import std;
import os;
import json;
import wire from "../../wire";

fn arg(n: json::Node?, key) -> json::Node? { wire::at(n, key) }
fn txt(n: json::Node?, key) -> const u8[:] { wire::string(arg(n, key)) }
fn num(n: json::Node?, key) -> i64 { wire::integer(arg(n, key)) }
fn flag(n: json::Node?, key) -> bool { wire::boolean(arg(n, key)) }
fn data(n: json::Node?, key) -> u8[>..] { wire::bytes(arg(n, key)) }

fn reject(message: u8[:]) {
    write_stdout(str("error\t", message, "\n"));
    exit(0);
}
fn unsupported(operation: u8[:]) {
    write_stderr(str("Unknown library operation: ", operation, "\n"));
    exit(2);
}

fn exercise(operation: u8[:], a: json::Node&, w: wire::Writer&) {
    let domain, action, split = split_once(operation, '.');
    if domain == "dat" { dat_operation(action, a, w); return; }
    unsupported(operation);
}
