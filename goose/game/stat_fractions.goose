namespace game;
import std;

// Object-template statistics may be fractional, unlike DAT modifier rolls.
// Select a non-quality rule using the exact scalar and zero-valued companions.
fn select_fractional_rule(group: StatGroup, id: u8[:], value: f64, values: f64[>..]&) -> StatRule, u64 {
    var missing: u64 = 0;
    for name, i in group.ids {
        if stat_alias(id) == name { values.push(value); }
        else { missing |= (1 as u64) << i; values.push(0.0); }
    }
    var selected = default<StatRule>();
    var best = 0;
    for rule in group.rules {
        if rule.quality { continue; }
        var score = 0;
        for bound, i in rule.bounds {
            let rating = bound.rating(values[i]);
            if rating <= 0 { score = -1; break; }
            score += rating;
        }
        if score == group.ids.len * 3 { return rule, missing; }
        if score > best { best = score; selected = rule; }
    }
    return selected, missing;
}

fn finite_stat_amount(value: f64) -> bool {
    return value - value == 0.0 && value >= -9e18 && value <= 9e18;
}

fn render_fractional_stat(template: u8[:], modifiers: u8[:], values: f64[:]) -> u8[>..], bool {
    // Reject nonfinite or unrepresentable source amounts before numeric formatting.
    for value in values {
        if !finite_stat_amount(value) { return str(""), false; }
    }
    return render_numeric_stat(template, modifiers, values, [], false, 0, false, [], 0, false, true);
}
