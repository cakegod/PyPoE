import profiling from "..";
import game from "../../game";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_exact_rewrites(t: Test&) {
    t.equal(profiling::equivalent("A 0 + B * neg neg", "B A *"), 1);
    t.equal(profiling::equivalent("A B + A B + min", "B A +"), 1);
    t.equal(profiling::equivalent("A ms_to_s", "A 1000 /"), 1);
    t.equal(profiling::equivalent("A B + 0 *", "0"), 1);
    t.equal(profiling::equivalent("A B +", "A B *"), 0);
    t.equal(profiling::equivalent("A 0 /", "0"), -1);
    t.equal(profiling::equivalent("A B /", "1"), -1);
    t.equal(profiling::equivalent("A +", "A"), -1);
}
