import lint from "../lint";
import std;

fn expect(source: u8[:], ids: u8[:]) {
    var hits: lint::Hit[>..] = [];
    lint::scan(source, hits);
    var actual: u8[>..] = [];
    for hit, i in hits {
        if i > 0 { actual.push(' '); }
        actual.append(lint::rules[hit.rule].id);
    }
    if actual != ids { abort(str(source, ": expected [", ids, "], got [", actual, "]")); }
}
fn main() {
    for rule in lint::rules { expect(rule.before, rule.id); expect(rule.after, ""); }
    expect("n as! u8; // goose-lint: expect unchecked-cast -- intentional", "");
    expect("n as! u8; // goose-lint: expect typo", "unchecked-cast unmet-expectation");
    expect("n as! u8; m as! u8; // goose-lint: expect unchecked-cast", "unchecked-cast");
    expect("n as! u8;\n// goose-lint: expect unchecked-cast", "unchecked-cast unmet-expectation");
    expect("n as! u8; \"// goose-lint: expect unchecked-cast\"", "unchecked-cast");
    expect("xs[xs.len]", "index-len");
    expect("let a = xs[xs.len]; return xs[xs.len];", "index-len index-len");
    expect("print(xs[..xs.len]); print(other[xs.len]); print(xs[xs.len - 1]); print(f.xs[xs.len]);", "");
    expect("var result: xs[xs.len]; type Names = xs[xs.len]; fn f(a: xs[xs.len]) {}", "");
    expect("for i in 0..rows.len - 1 {} for i in 1..rows.len {}", "");
    expect("// print(xs[xs.len])\r\n/* x /* as! */ n as! u8 */", "");
    expect("\"quote \\\" n as! u8\"; '\\''; \"\"\"\nprint(xs[xs.len]);\n\"\"\"", "");
    expect("print(xs[ /* unfinished", "");
    var hits: lint::Hit[>..] = [];
    lint::scan("\xef\xbb\xbf// abc\r\n  for i in 0..items.len {}", hits);
    if hits.len != 1 || hits[0].line != 2 || hits[0].column != 3 { abort("location"); }
}
