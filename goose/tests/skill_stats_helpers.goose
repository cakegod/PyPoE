import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing;

fn check_stat<T>(t: T&, stat: game::Stat, id: u8[:], low: i64, high: i64, file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(stat.id, id, "", Site { file, line });
    t.equal(stat.low, low, "", Site { file, line });
    t.equal(stat.high, high, "", Site { file, line });
}
