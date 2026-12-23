// Regression suite: module basename matches the imported package name.
import collision from "./collision";
import testing from "../testing";
import std;

fn test_wrapped_relative_imports_and_embeds(t: Test&) {
    t.equal(value(), "wrapped fixture");
    t.equal(trim(embed_file("collision/fixture.txt")), "wrapped fixture");
}
