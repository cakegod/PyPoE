namespace profiling;
import std;

// Expressions are numbered postfix tokens. Unjoined top-level alternatives
// are ORed. A malformed, sparse or oversized expression is unknown, not true.
struct TypeRule { tokens: i32[32] = [0; 32], n: i64 = 0, invalid: bool = false }
fn set_token(r: TypeRule&, index: u8[:], node: i32, name: u8[:]) {
    let pos, ok = parse_int(index);
    if !starts_with(name, "Mechanic:") { r.invalid = true; return; }
    if !ok || pos < 1 || pos > r.tokens.len || r.tokens[pos-1] != 0 { r.invalid = true; return; }
    r.n = max(r.n, pos);
    r.tokens[pos-1] = if name == "Mechanic:AND" { -1 } else if name == "Mechanic:OR" { -2 } else if name == "Mechanic:NOT" { -3 } else { node+1 };
}
fn accepts(r: TypeRule&, types: bool[:]) -> bool, bool {
    if r.invalid { return false, false; }
    var stack: bool[32] = [false; 32]; var n = 0;
    for token in r.tokens[..r.n] {
        if token > 0 { stack[n] = types[token-1]; n++; }
        else if token == -3 && n > 0 { stack[n-1] = !stack[n-1]; }
        else if token < 0 && token != -3 && n > 1 {
            n--; stack[n-1] = if token == -1 { stack[n-1] && stack[n] } else { stack[n-1] || stack[n] };
        } else { return false, false; }
    }
    for i in n { if stack[i] { return true, true; } }
    return false, true;
}
struct SupportGate {
    allow: TypeRule = TypeRule {}, exclude: TypeRule = TypeRule {},
    weapon: bool = false, gems_only: bool = false, ignores_minions: bool = false,
}
fn flag(s: Snapshot&, id: i32, key: u8[:]) -> bool {
    return s.counts.contains(str(s.names[id], "\t", key, "\t=true"));
}
fn gate(s: Snapshot&, id: i32) -> SupportGate {
    var r = SupportGate { gems_only: s.flag(id, "SupportsGemsOnly"), ignores_minions: s.flag(id, "IgnoreMinionTypes") };
    s.graph.each(id, false) { e =>
        let key, pos, numbered = split_once(s.edge_field(e), ' ');
        if key == "SupportWeaponRestrictions" { r.weapon = true; }
        if key == "AllowedActiveSkillTypes" { r.allow.set_token(pos, e.dst, s.names[e.dst]); }
        if key == "ExcludedActiveSkillTypes" { r.exclude.set_token(pos, e.dst, s.names[e.dst]); }
    };
    return r;
}
// Primary gem effects, evaluated in isolation. P only means the type rules
// pass. No character, level, secondary effect or other support assumed.
struct BaseTypes { blocked: bool = false, socketless: bool = false, conditional: bool = false, minion: bool = false, count: i64 = 0 }
fn support_code(r: SupportGate&, base: BaseTypes, types: bool[:]) -> u8 {
    if base.blocked { return 'B'; }
    if base.socketless { return 'S'; }
    if base.count == 0 { return '?'; }
    if base.conditional { return 'Q'; }
    if base.minion && !r.ignores_minions { return 'M'; }
    let blocked, ok = r.exclude.accepts(types); if !ok { return '?'; }
    if blocked { return 'X'; }
    let allowed, valid = r.allow.accepts(types);
    if !valid || r.allow.n == 0 { return '?'; }
    if !allowed { return 'N'; }
    return if r.weapon { 'W' } else { 'P' };
}
root struct SupportMatrix { active: i32[>..] = [], supports: i32[>..] = [], cells: u8[>..] = [] }
fn build_matrix(m: SupportMatrix&, s: Snapshot&) {
    var seen: bool[>..] = []; seen.resize(s.names.len, false);
    var gates: SupportGate[>..] = [];
    for e in s.graph.edges {
        if seen[e.dst] || !starts_with(s.names[e.src], "Gem:") || !starts_with(s.names[e.dst], "Skill:") || s.edge_field(e) != "primary" { continue; }
        seen[e.dst] = true;
        if s.flag(e.dst, "IsSupport") { m.supports.push(e.dst); gates.push(s.gate(e.dst)); }
        else { m.active.push(e.dst); }
    }
    var types: bool[>..] = []; types.resize(s.names.len, false);
    for id in m.active {
        var base = BaseTypes { blocked: s.flag(id, "CannotBeSupported") };
        s.graph.each(id, false) { e =>
            let key, pos, numbered = split_once(s.edge_field(e), ' ');
            if key == "primary" && s.counts.contains(str(s.names[e.dst], "\tImplicitStats\tStat:display_no_sockets")) { base.socketless = true; }
            if key == "ActiveSkillTypes" { types[e.dst] = true; base.count++; }
            if key == "MinionActiveSkillTypes" { base.minion = true; }
            if key == "AddTypes" || key == "AddMinionTypes" { base.conditional = true; }
        };
        for j in gates.len { m.cells.push(support_code(gates[j], base, types)); }
        s.graph.each(id, false) { e => types[e.dst] = false; };
    }
}
fn matrix_tsv(m: SupportMatrix&, s: Snapshot&, out: u8[>..]&) {
    out.append("active"); for id in m.supports { format(out, "\t", s.names[id]); } out.push('\n');
    for id, i in m.active {
        out.append(s.names[id]);
        for j in m.supports.len { out.push('\t'); out.push(m.cells[i*m.supports.len+j]); }
        out.push('\n');
    }
}
// A missing primary effect isn't a failed rule. Report passing pairs unique
// to one roster separately, never as a change between two comparable checks.
fn support_changes(old: Snapshot&, a: SupportMatrix&, now: Snapshot&, b: SupportMatrix&, out: u8[>..]&, roster: u8[>..]&) {
    out.append("active\tsupport\tprevious\tcurrent\n");
    roster.append("side\tactive\tsupport\n");
    fn side(source: Snapshot&, m: SupportMatrix&, other: Snapshot&, comparison: SupportMatrix&, added: bool) {
        var rows: i32[>..] = []; rows.resize(source.names.len, -1);
        var columns: i32[>..] = []; columns.resize(source.names.len, -1);
        for id, i in comparison.active { let key = source.nodes.get(other.names[id]); if key { rows[key] = i as i32; } }
        for id, i in comparison.supports { let key = source.nodes.get(other.names[id]); if key { columns[key] = i as i32; } }
        for id, i in m.active {
            for support, j in m.supports {
                let code = m.cells[i*m.supports.len + j];
                if rows[id] < 0 || columns[support] < 0 {
                    if code == 'P' { format(roster, if added { "added" } else { "removed" }, "\t", source.names[id], "\t", source.names[support], "\n"); }
                } else if added {
                    let before = comparison.cells[rows[id]*comparison.supports.len + columns[support]];
                    if before != code {
                        format(out, source.names[id], "\t", source.names[support], "\t"); out.push(before); out.push('\t'); out.push(code); out.push('\n');
                    }
                }
            }
        }
    }
    side(now, b, old, a, true);
    side(old, a, now, b, false);
}
