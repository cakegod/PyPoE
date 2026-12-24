namespace profiling;
import std;

// Expressions are numbered postfix tokens. Unjoined top-level alternatives
// are ORed. A malformed, sparse or oversized expression is unknown, not true.
struct RuleBuffer { tokens: i32[32] = [0; 32], n: i32 = 0, invalid: bool = false }
fn set_token(r: RuleBuffer&, index: u8[:], node: i32, name: u8[:]) {
    let pos, ok = parse_int(index);
    if !starts_with(name, "Mechanic:") { r.invalid = true; return; }
    if !ok || pos < 1 || pos > r.tokens.len || r.tokens[pos-1] != 0 { r.invalid = true; return; }
    r.n = max(r.n, pos as i32);
    r.tokens[pos-1] = if name == "Mechanic:AND" { -1 } else if name == "Mechanic:OR" { -2 } else if name == "Mechanic:NOT" { -3 } else { node+1 };
}
// The expression shape is fixed for the whole support column. Validate it once,
// then evaluate common lists of alternatives without building a postfix stack.
enum RuleForm { Any, All, Postfix }
struct TypeRule { tokens: const i32[:], compiled: const i32[:], n: i32, invalid: bool, form: RuleForm = RuleForm.Postfix, malformed: bool = false, mask: u64[2] = [0; 2] }
fn finish(r: RuleBuffer&, storage: i32[>..]&, domain: dictionary<i32, i32>&) -> TypeRule {
    let at = storage.len; storage.append(r.tokens[..r.n]);
    let raw = storage[at..]; let compiled = storage.len;
    for t in raw {
        if t > 0 {
            let slot: i32& = domain.get_or_insert(t-1, -1);
            if slot < 0 { slot = (domain.count-1) as i32; }
            storage.push(slot+1);
        } else { storage.push(t); }
    }
    var rule = TypeRule { tokens: raw, compiled: storage[compiled..], n: r.n, invalid: r.invalid };
    if rule.invalid { rule.malformed = true; return rule; }
    var depth = 0; var any = true; var all = true;
    for t in rule.compiled {
        if t > 0 {
            depth++;
            // Rules reaching outside the two-word fast path still use the
            // complete dense postfix stream, never truncate membership.
            if t > 128 { any = false; all = false; }
            else { rule.mask[(t-1)/64] |= (1 as u64) << ((t-1)%64); }
            continue;
        }
        any = any && t == -2; all = all && t == -1;
        if t == -3 && depth > 0 { continue; }
        if (t == -1 || t == -2) && depth >= 2 { depth--; continue; }
        rule.malformed = true; return rule;
    }
    if any { rule.form = RuleForm.Any; }
    else if all && depth == 1 { rule.form = RuleForm.All; }
    return rule;
}
fn type_present(types: u64[:], slot: i32) -> bool { return (types[slot/64] & ((1 as u64) << (slot%64))) != 0; }
fn set_type(types: u64[:], slot: i32, enabled: bool) {
    let mask = (1 as u64) << (slot%64);
    if enabled { types[slot/64] |= mask; } else { types[slot/64] &= ~mask; }
}
fn accepts(r: TypeRule&, types: u64[:]) -> bool {
    if r.form == RuleForm.Any { return ((types[0] & r.mask[0]) | (types[1] & r.mask[1])) != 0; }
    if r.form == RuleForm.All { return (types[0] & r.mask[0]) == r.mask[0] && (types[1] & r.mask[1]) == r.mask[1]; }
    var stack: u32 = 0;
    for t in r.compiled {
        if t > 0 { stack = (stack << 1) | (if type_present(types, t-1) { 1 } else { 0 }); }
        else if t == -3 { stack ^= 1; }
        else {
            let top = stack & 1; stack >>= 1;
            if t == -2 { stack |= top; }
            else if top == 0 { stack &= ~(1 as u32); }
        }
    }
    return stack != 0;
}
struct SupportGate {
    allow: TypeRule, exclude: TypeRule,
    weapon: bool = false, gems_only: bool = false, ignores_minions: bool = false,
}
fn flag(s: Snapshot&, id: i32, key: u8[:]) -> bool {
    return s.counts.contains(str(s.names[id], "\t", key, "\t=true"));
}
fn gate(s: Snapshot&, id: i32, storage: i32[>..]&, domain: dictionary<i32, i32>&, restrictions: i32[>..]? = null) -> SupportGate {
    var allow = RuleBuffer {}; var exclude = RuleBuffer {}; var weapon = false;
    s.graph.each(id, false) { e =>
        let field = s.edge_field(e); let key, pos, numbered = split_once(field, ' ');
        if key == "SupportWeaponRestrictions" {
            weapon = true;
            if restrictions && field == key { restrictions.push(e.dst); }
        }
        if key == "AllowedActiveSkillTypes" { allow.set_token(pos, e.dst, s.names[e.dst]); }
        if key == "ExcludedActiveSkillTypes" { exclude.set_token(pos, e.dst, s.names[e.dst]); }
    };
    return SupportGate { allow: allow.finish(storage, domain), exclude: exclude.finish(storage, domain), weapon: weapon, gems_only: s.flag(id, "SupportsGemsOnly"), ignores_minions: s.flag(id, "IgnoreMinionTypes") };
}
// Primary gem effects, evaluated in isolation. P only means the type rules
// pass. No character, level, secondary effect or other support assumed.
struct BaseTypes { blocked: bool = false, socketless: bool = false, conditional: bool = false, minion: bool = false, count: i64 = 0 }
fn support_code(r: SupportGate&, base: BaseTypes, types: u64[:]) -> u8 {
    if base.blocked { return 'B'; }
    if base.socketless { return 'S'; }
    if base.count == 0 { return '?'; }
    if base.conditional { return 'Q'; }
    if base.minion && !r.ignores_minions { return 'M'; }
    if r.exclude.malformed { return '?'; }
    if r.exclude.n > 0 && r.exclude.accepts(types) { return 'X'; }
    if r.allow.malformed || r.allow.n == 0 { return '?'; }
    if !r.allow.accepts(types) { return 'N'; }
    return if r.weapon { 'W' } else { 'P' };
}
// Evaluate each distinct actor profile once. The dense membership bitset,
// sorted weapon multiset and flags form a lossless, collision-checked key.
root struct Rows {
    keys: u8[>..] = [], index: dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    scratch: u8[>..] = [],
}
fn profile(r: Rows&, offset: i64, base: BaseTypes, minion: bool, types: u64[:], weapons: i32[:] = [0; 0]) -> i64 {
    r.scratch.clear();
    var flags = if base.blocked { 1 } else { 0 };
    if base.socketless { flags |= 2; }
    if base.conditional { flags |= 4; }
    if base.minion { flags |= 8; }
    if base.count == 0 { flags |= 16; }
    if minion { flags |= 32; }
    r.scratch.push(flags as u8);
    if !base.blocked && !base.socketless && !base.conditional && base.count != 0 {
        r.scratch.append(bytes_of(types));
        r.scratch.append(bytes_of(weapons));
    }
    return r.remember(offset, r.scratch);
}
fn remember(r: Rows&, offset: i64, key: u8[:]) -> i64 {
    let previous = r.index.get(key);
    if previous { return previous; }
    let from = r.keys.len; r.keys.append(key);
    r.index.insert(r.keys[from..], offset);
    return -1;
}
// Keep logical row identity separate from physical storage. Reports still
// iterate every actor, in source order, while identical profiles share bytes.
fn code_row(codes: u8[:], offsets: i64[:], row: i64, width: i64) -> const u8[:] {
    let at = offsets[row]; return codes[at..at+width];
}
fn lookup_index(index: dictionary<i32, i32>&, id: i32) -> i32 {
    let value = index.get(id); return if value { value } else { -1 };
}
root struct SupportMatrix { active: i32[>..] = [], supports: i32[>..] = [], cells: u8[>..] = [], offsets: i64[>..] = [] }
fn build_matrix(m: SupportMatrix&, s: Snapshot&) {
    var seen = dictionary<i32, bool> {};
    var storage: i32[>..] = []; var domain = dictionary<i32, i32> {}; var gates: SupportGate[>..] = [];
    for e in s.graph.edges {
        if !starts_with(s.names[e.src], "Gem:") || !starts_with(s.names[e.dst], "Skill:") || seen.contains(e.dst) || s.edge_field(e) != "primary" { continue; }
        seen.insert(e.dst, true);
        if s.flag(e.dst, "IsSupport") { m.supports.push(e.dst); gates.push(s.gate(e.dst, storage, domain)); }
        else { m.active.push(e.dst); }
    }
    var types: u64[>..] = []; types.resize(max(2, (domain.count+63)/64), 0);
    var rows = Rows {};
    for id in m.active {
        var base = BaseTypes { blocked: s.flag(id, "CannotBeSupported") };
        s.graph.each(id, false) { e =>
            let key, pos, numbered = split_once(s.edge_field(e), ' ');
            if key == "primary" && s.counts.contains(str(s.names[e.dst], "\tImplicitStats\tStat:display_no_sockets")) { base.socketless = true; }
            if key == "ActiveSkillTypes" {
                let slot = lookup_index(domain, e.dst);
                if slot >= 0 { set_type(types, slot, true); }
                base.count++;
            }
            if key == "MinionActiveSkillTypes" { base.minion = true; }
            if key == "AddTypes" || key == "AddMinionTypes" { base.conditional = true; }
        };
        let previous = rows.profile(m.cells.len, base, false, types);
        m.offsets.push(if previous >= 0 { previous } else { m.cells.len });
        if previous < 0 {
            for j in gates.len { m.cells.push(support_code(gates[j], base, types)); }
        }
        for i in types.len { types[i] = 0; }
    }
}
fn matrix_tsv(m: SupportMatrix&, s: Snapshot&, out: u8[>..]&) {
    out.append("active"); for id in m.supports { format(out, "\t", s.names[id]); } out.push('\n');
    for id, i in m.active {
        out.append(s.names[id]);
        for code in code_row(m.cells, m.offsets, i, m.supports.len) { out.push('\t'); out.push(code); }
        out.push('\n');
    }
}
// A missing primary effect isn't a failed rule. Report passing pairs unique
// to one roster separately, never as a change between two comparable checks.
fn support_changes(old: Snapshot&, a: SupportMatrix&, now: Snapshot&, b: SupportMatrix&, out: u8[>..]&, roster: u8[>..]&) {
    out.append("active\tsupport\tprevious\tcurrent\n");
    roster.append("side\tactive\tsupport\n");
    fn side(source: Snapshot&, m: SupportMatrix&, other: Snapshot&, comparison: SupportMatrix&, added: bool) {
        var rows = dictionary<i32, i32> {};
        var columns = dictionary<i32, i32> {};
        for id, i in comparison.active { let key = source.nodes.get(other.names[id]); if key { rows.insert(key, i as i32); } }
        for id, i in comparison.supports { let key = source.nodes.get(other.names[id]); if key { columns.insert(key, i as i32); } }
        var matched: i32[>..] = [];
        for support in m.supports { matched.push(lookup_index(columns, support)); }
        for id, i in m.active {
            let row = lookup_index(rows, id);
            let codes = code_row(m.cells, m.offsets, i, m.supports.len);
            let prior = if row >= 0 { code_row(comparison.cells, comparison.offsets, row, comparison.supports.len) } else { comparison.cells[..0] };
            for support, j in m.supports {
                let code = codes[j];
                let column = matched[j];
                if row < 0 || column < 0 {
                    if code == 'P' { format(roster, if added { "added" } else { "removed" }, "\t", source.names[id], "\t", source.names[support], "\n"); }
                } else if added {
                    let before = prior[column];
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
