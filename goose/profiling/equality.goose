namespace profiling;
import std;

// A bounded ground e-graph over exact rational expressions. Only merge
// proven equalities; failure to merge is not a proof of inequality.
struct Expression { token: const u8[:], left: i32 = -1, right: i32 = -1, parent: i32 = -1 }
struct Equations { nodes: Expression[>..] = [] }
fn class_of(e: Equations&, id: i32) -> i32 {
    var at = id;
    while at >= 0 && e.nodes[at].parent != at { at = e.nodes[at].parent; }
    return at;
}
fn equate(e: Equations&, a: i32, b: i32) -> bool {
    let x = e.class_of(a); let y = e.class_of(b); if x == y { return false; }
    e.nodes[max(x, y)].parent = min(x, y); return true;
}
fn expression(e: Equations&, token: u8[:], left: i32 = -1, right: i32 = -1) -> i32 {
    let id = e.nodes.len as i32; e.nodes.push(Expression { token, left, right, id }); return id;
}
fn parse_exact(e: Equations&, text: u8[:]) -> i32 {
    if text.len > 4096 { return -1; }
    var stack: i32[>..] = [];
    for token in words(text) {
        if e.nodes.len > 254 { return -1; }
        if token == "neg" || token == "ms_to_s" {
            if stack.len == 0 { return -1; }
            let x = stack.pop();
            if token == "neg" { stack.push(e.expression(token, x)); }
            else { let scale = e.expression("1000"); stack.push(e.expression("/", x, scale)); }
        } else if contains(["+", "*", "/", "min", "max"], token) {
            if stack.len < 2 { return -1; }
            let y = stack.pop(); let x = stack.pop();
            if token == "/" {
                let divisor, ok = parse_int(e.nodes[y].token);
                if !ok || divisor <= 0 || e.nodes[y].left >= 0 { return -1; }
            }
            stack.push(e.expression(token, x, y));
        } else { stack.push(e.expression(token)); }
    }
    return if stack.len == 1 { stack[0] } else { -1 };
}
fn equivalent(left: u8[:], right: u8[:]) -> i64 {
    var e = Equations {}; let zero = e.expression("0"); let one = e.expression("1");
    let a = e.parse_exact(left); let b = e.parse_exact(right); if a < 0 || b < 0 { return -1; }
    loop {
        var changed = false;
        for n, i in e.nodes {
            let id = i as i32; let x = e.class_of(n.left); let y = e.class_of(n.right);
            let z = e.class_of(zero); let unit = e.class_of(one);
            if n.token == "+" && (x == z || y == z) { changed = e.equate(id, if x == z { y } else { x }) || changed; }
            if n.token == "*" && (x == z || y == z) { changed = e.equate(id, z) || changed; }
            if n.token == "*" && x == unit { changed = e.equate(id, y) || changed; }
            if (n.token == "*" || n.token == "/") && y == unit { changed = e.equate(id, x) || changed; }
            if (n.token == "min" || n.token == "max") && x == y { changed = e.equate(id, x) || changed; }
            for m, j in e.nodes[..i] {
                if n.token != m.token { continue; }
                let u = e.class_of(m.left); let v = e.class_of(m.right);
                if n.token == "neg" && e.class_of(j as i32) == x { changed = e.equate(id, u) || changed; }
                if (x == u && y == v) || (y >= 0 && n.token != "/" && x == v && y == u) { changed = e.equate(id, j as i32) || changed; }
            }
        }
        if e.class_of(a) == e.class_of(b) { return 1; }
        if !changed { return 0; }
    }
}
