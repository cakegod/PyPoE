import knowledge from "../knowledge";
import profiling from "../profiling";
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import fixtures_dat from "./fixtures_dat";
import testing;
import std;

fn fake_int_list(f: Fake&, i: i64, pos: i64, items: i64[:], refs: bool) {
    f.fake_ref(i, pos, items.len); f.fake_ref(i, pos + 8, f.payload.len);
    for value in items {
        // DAT external keys have an 8-byte key and a reserved 8-byte value.
        put(f.payload, value); if refs { for j in 12 { f.payload.push(0); } }
    }
}
