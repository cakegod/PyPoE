import game from "../../game";
import wire from "../../wire";
import std;
import json;

fn dat_operation(op: u8[:], a: json::Node&, w: wire::Writer&) {
    unsupported(op);
}
