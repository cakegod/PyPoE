import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";

fn test_decimal_oracle(t: Test&) {
    fn check(rule: u8[:], lo: i64, hi: i64, expected: u8[:], quality: bool = false) {
        var out: u8[>..] = [];
        t.truth(profiling::oracle(out, "{0}%", rule, lo, hi, quality));
        t.equal(out, expected);
    }
    check("negate 1", -10, -5, "(10-5)%");
    check("divide_by_one_hundred 1", -152, -200, "-(1.52-2)%");
    check("milliseconds_to_seconds_2dp 1", 1005, 2000, "(1.01-2.00)%");
    check("per_minute_to_per_second 1", 66, 66, "1.1%");
    check("", 0, 1500, "(0-30)%", true);
    var out: u8[>..] = [];
    t.is_false(profiling::oracle(out, "{0}", "unknown 1", 1, 2, false));
    t.is_false(profiling::oracle(out, "{1}", "", 1, 2, false));
}

fn test_damage_range(t: Test&) {
    var out: u8[>..] = [];
    t.truth(profiling::damage_range(out, "Deals {0} to {1} Fire Damage", [16,24], [266,399]));
    t.equal(out, "Deals (16-266) to (24-399) Fire Damage");
    t.is_false(profiling::damage_range(out, "{1} / {0}", [1,2], [3,4]));
}
