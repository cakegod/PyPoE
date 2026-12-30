import game from "../game";
import binary;
import std;
import testing;

fn assert_ordered<T>(t: T&, left: i64, right: i64) {
    t.check(left < right);
    t.check(left <= right);
    t.check(left != right);
    t.check(!(left > right));
    t.check(!(left >= right));
    t.check(!(left == right));
}
