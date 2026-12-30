import std;
import os;
import testing;
import process;
import client_test from "./client_test";

fn reject(t, command: u8[:], hint: u8[:], secret: bool = false) {
    let out, err = capture(t, command, 2);
    t.equal(out.len, 0); t.check(find(err, hint) >= 0);
    if secret { t.check(find(err, "private") < 0); }
}
