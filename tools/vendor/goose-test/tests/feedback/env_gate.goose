import testing from "../../testing";
// M17: one variable per game layout, newline-separated roots and skip reasons
// naming the prerequisite.
fn test_poe2_roots(t: Test&) {
    let roots = t.env_lines("PYPOE_TEST_POE2_CLIENT", "PoE 2 external root checks");
    var count = 0;
    for root in split(roots, 0) { if root.len > 0 { count++; } }
    t.equal(count, 2);
}
