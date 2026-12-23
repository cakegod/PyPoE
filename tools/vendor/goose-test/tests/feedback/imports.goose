import testing from "../../testing";
import process from "../../process";
import lib from "./lib";
// B2, B3, B4: private framework names and process option types must not
// collide with project helpers, Command or put.
fn test_names_do_not_collide(t: Test&) {
    t.truth(check_helper());
    t.equal(put(), 7);
    let command = Command { 13 };
    t.equal(command.code, 13);
    t.equal(put(), 7);
    let _, _ = t.expect(["/bin/true"], ProcessOptions {});
}
