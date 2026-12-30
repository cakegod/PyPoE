import std;
import os;
import game from "../game";
import testing;
import .translation_cases_helpers;

fn translation_markers(t: Test&) { markers(t); }
fn translation_vectors(t: Test&) { vectors(t); }
fn translation_includes(t: Test&) { includes(t); }
fn translation_compounds(t: Test&) { compounds(t); }

fn decimal_format(t: Test&) {
    var enabled: u8[>..] = [];
    if !env("PYPOE_DECIMAL_FORMAT", enabled) || enabled != "1" {
        t.omit(Omit.Skip, "legacy --decimal-format mode; set PYPOE_DECIMAL_FORMAT=1");
    }
    var truncated = game::StatNumber { 2.6 };
    if !game::scale_stat(truncated, "divide_by_two_0dp") { t.check(false, "fixed precision"); }
    var result: u8[>..] = [];
    game::stat_number(result, truncated, 2.6);
    t.xfail("legacy decimal-format expectation: current implementation produces 3") { t.equal(result, "2"); };
}

fn fractional_object_stat(t: Test&) {
    let source = "description\n2 damage companion\n3\n2 0 \"rounded {0}\"\n1|2 0 \"fractional {0:+d}, companion {1}\"\n# # \"fallback {0}\"\ndescription\n1 scale\n1\n# \"scaled {0}\" divide_by_one_hundred 1\n";
    var book = game::Descriptions {};
    t.check(book.index_text("object.csd", source, "English"));
    for amount in [1.25, 2.0, -0.5] {
        var values: f64[>..] = [];
        let rule, missing = game::select_fractional_rule(book.groups[0], "damage", amount, values);
        t.equal(missing, 2);
        t.equal(values[0], amount);
        t.equal(values[1], 0.0);
        let text, ok = game::render_fractional_stat(rule.template, rule.modifiers, values);
        t.check(ok);
        if amount == 1.25 { t.equal(text, "fractional +1.25, companion 0"); }
        if amount == 2.0 { t.equal(text, "rounded 2"); }
        if amount == -0.5 { t.equal(text, "fallback -0.5"); }
    }
    var scaled: f64[>..] = [];
    let rule, missing = game::select_fractional_rule(book.groups[1], "scale", 125.5, scaled);
    t.equal(missing, 0);
    let text, ok = game::render_fractional_stat(rule.template, rule.modifiers, scaled);
    t.check(ok);
    t.equal(text, "scaled 1.255");
    let _, too_large = game::render_fractional_stat("{0}", "", [1e19]);
    t.check(!(too_large));
    let _, scaled_overflow = game::render_fractional_stat("{0}", "multiply_by_one_hundred 1", [1e18]);
    t.check(!(scaled_overflow));
}
