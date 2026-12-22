import testing from "../testing";
fn test_range(t: Test&) {
    t.integer_property(100, 100000) { n => n < 17 };
}
