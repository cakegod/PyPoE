import std;
import game from "./game";
import skill1_mechanics;

// PoE 1 effects and stat sets have independent, sparse level axes. At the
// union of their level numbers, use the most recent row of each table. Unlike
// PoE 2, the displayed gem cap is not the last stored level.
struct Skill1Point { number: i64, row: i64 }
struct Skill1Level { number: i64, effect: i64, stats: i64 }
root struct Skill1Axes { effect: game::RowLinks = game::RowLinks {}, stats: game::RowLinks = game::RowLinks {} }

fn skill1_join(e: Skill1Point[:], s: Skill1Point[:], out: Skill1Level[>..]&) -> bool {
    if e.len == 0 || s.len == 0 { return false; }
    fn ordered(values: Skill1Point[:]) -> bool {
        sort(values) { a, b => a.number < b.number };
        for v, i in values { if i > 0 && values[i - 1].number == v.number { return false; } }
        return true;
    }
    if !ordered(e) || !ordered(s) || e[0].number != s[0].number { return false; }
    var a = 0; var b = 0; var left = -1; var right = -1;
    while a < e.len || b < s.len {
        let n = if b == s.len || (a < e.len && e[a].number < s[b].number) { e[a].number } else { s[b].number };
        if a < e.len && e[a].number == n { left = e[a].row; a++; }
        if b < s.len && s[b].number == n { right = s[b].row; b++; }
        out.push(Skill1Level { n, left, right });
    }
    return true;
}

fn init_skill1_axes(idx: Skill1Axes&, effects: game::Table&, sets: game::Table&, levels: game::Table&, stats: game::Table&) {
    idx.effect.build(effects.count, levels, "GrantedEffect");
    idx.stats.build(sets.count, stats, "StatSet");
}

fn skill1_levels(idx: Skill1Axes&, effect: i64, set: i64, levels: game::Table&, stats: game::Table&, out: Skill1Level[>..]&) -> bool {
    fn collect(links: game::RowLinks&, owner: i64, t: game::Table&, col: u8[:], axis: Skill1Point[>..]&) -> bool {
        let k = t.column(col); var good = true;
        links.rows(owner) { i =>
            let n = t.cells(i, k);
            if n.count != 1 || n.missing(0) { good = false; }
            else { axis.push(Skill1Point { n.integer(0), i }); }
        };
        return good;
    }
    var a: Skill1Point[>..] = []; var b: Skill1Point[>..] = [];
    return collect(idx.effect, effect, levels, "Level", a) && collect(idx.stats, set, stats, "GemLevel", b) && skill1_join(a[..], b[..], out);
}
