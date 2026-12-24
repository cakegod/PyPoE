namespace profiling;
import std;

// Evaluate separate actors. A union of two effects' types can satisfy an AND
// that neither effect satisfies. Reuse a dense membership bitset per build.
struct Actor { skill: i32, minion: bool }
root struct SupportContexts {
    support:      i32[>..]   = [], gates: SupportGate[>..] = [], storage: i32[>..] = [], domain: dictionary<i32, i32> = dictionary<i32, i32> {}, column: dictionary<i32, i32> = dictionary<i32, i32> {},
    restrictions: i32[>..]   = [], restriction_start: i32[>..] = [], summons: i32 = -1, creates: i32 = -1, creates_slot: i32 = -1,
    actors:       Actor[>..] = [], row: dictionary<i32, i32> = dictionary<i32, i32> {}, codes: u8[>..] = [], offsets: i64[>..] = [],
    present:      u64[>..]   = [], weapons: i32[>..] = [],
}
fn prepare(c: SupportContexts&, s: Snapshot&, a: Actor, quality: u8[:], linked: i32 = -1, legacy: bool = false) -> BaseTypes {
    for i in c.present.len { c.present[i] = 0; }
    c.weapons.clear();
    var base = BaseTypes { blocked: s.flag(a.skill, "CannotBeSupported") };
    var summons = false; var creates = false;
    fn add(t: i32) { let slot = lookup_index(c.domain, t); if slot >= 0 { set_type(c.present, slot, true); } }
    s.graph.each(a.skill, false) { e =>
        let role, pos, ok = split_once(s.edge_field(e), ' ');
        if role == "primary" && s.counts.contains(str(s.names[e.dst], "\tImplicitStats\tStat:display_no_sockets")) { base.socketless = true; }
        if !legacy && role == "WieldableClasses" { c.weapons.push(e.dst); }
        if legacy && role == "MinionActiveSkillTypes" { base.minion = true; }
        if role == (if a.minion { "MinionActiveSkillTypes" } else { "ActiveSkillTypes" }) {
            add(e.dst); base.count++;
            if e.dst == c.summons { summons = true; }
            if e.dst == c.creates { creates = true; }
        }
        if role == (if a.minion { "AddMinionTypes" } else { "AddTypes" }) || (legacy && role == "AddMinionTypes") {
            if quality == "on" { add(e.dst); }
            else if quality != "off" { base.conditional = true; }
        }
    };
    if linked >= 0 {
        s.graph.each(linked, false) { e =>
            let role, pos, ok = split_once(s.edge_field(e), ' ');
            if role == (if a.minion { "AddedMinionActiveSkillTypes" } else { "AddedActiveSkillTypes" }) { add(e.dst); }
        };
    }
    // A binding skill may produce a different gem. Its own type list does
    // not describe the captured monster's attacks.
    if !legacy { base.minion = !a.minion && summons && !creates && c.actor_row(a.skill, true) < 0; }
    return base;
}
fn context_code(c: SupportContexts&, base: BaseTypes, minion: bool, j: i64, origin: u8[:], weapon: i32) -> u8 {
    let rule = &c.gates[j];
    if minion && rule.ignores_minions { return 'I'; }
    if weapon >= 0 && c.weapons.len > 0 && !contains(c.weapons, weapon) { return 'D'; }
    var local = base; local.minion = false;
    let result = support_code(rule, local, c.present);
    if result == 'N' && !rule.ignores_minions {
        if base.minion { return 'M'; }
        // A conjunction may need both the summoner's CreatesMinion and the
        // minion's own type. Flag the ambiguity rather than invent a pass.
        if minion && rule.allow.n > 1 {
            let creates = c.creates_slot;
            if creates >= 0 && !type_present(c.present, creates) && contains(rule.allow.tokens, c.creates + 1) {
                set_type(c.present, creates, true); let mixed = rule.allow.accepts(c.present); set_type(c.present, creates, false);
                if mixed { return 'M'; }
            }
        }
    }
    if result != 'W' && result != 'P' { return result; }
    if rule.gems_only && origin != "gem" { return if origin == "" { '?' } else { 'G' }; }
    if result != 'W' { return result; }
    if weapon < 0 && c.weapons.len == 0 { return 'W'; }
    var overlap = 0;
    for w in c.restrictions[c.restriction_start[j]..c.restriction_start[j + 1]] {
        if (weapon >= 0 && weapon == w) || (weapon < 0 && contains(c.weapons, w)) { overlap++; }
    }
    if overlap == 0 { return 'D'; }
    return if weapon >= 0 || overlap == c.weapons.len { 'P' } else { 'W' };
}
fn index_contexts(c: SupportContexts&, s: Snapshot&) {
    c.index_roster(s); c.context_codes(s);
}
// Gem-primary rows retain their own source order even when a grant or an
// additional effect introduced a contextual actor earlier.
fn index_roster(c: SupportContexts&, s: Snapshot&, primary: SupportMatrix? = null, contexts: bool = true) {
    var seen = dictionary<i32, bool> {};
    c.summons = s.node_id("Mechanic:Minion"); c.creates = s.node_id("Mechanic:CreatesMinion");
    c.restriction_start.push(0);
    for e in s.graph.edges {
        if !starts_with(s.names[e.dst], "Skill:") { continue; }
        let role = s.edge_field(e);
        if (!contexts && role != "primary") || (role != "grants" && !(starts_with(s.names[e.src], "Gem:") && (role == "primary" || role == "additional effect" || role == "minion command"))) { continue; }
        if s.flag(e.dst, "IsSupport") {
            if role == "primary" && !c.column.contains(e.dst) {
                c.column.insert(e.dst, c.support.len as i32); c.support.push(e.dst); c.gates.push(s.gate(e.dst, c.storage, c.domain, c.restrictions));
                c.restriction_start.push(c.restrictions.len as i32);
            }
        } else {
            if primary && role == "primary" && seen.insert(e.dst, true) { primary.active.push(e.dst); }
            if !contexts || c.row.contains(e.dst) { continue; }
            c.row.insert(e.dst, c.actors.len as i32); c.actors.push(Actor { e.dst, false });
            var minion = false;
            s.graph.each(e.dst, false) { t => if starts_with(s.edge_field(t), "MinionActiveSkillTypes ") { minion = true; } };
            if minion { c.actors.push(Actor { e.dst, true }); }
        }
    }
    c.creates_slot = lookup_index(c.domain, c.creates);
    c.present.resize(max(2, (c.domain.count + 63) / 64), 0);
    if primary { primary.supports.append(c.support); }
}
fn context_codes(c: SupportContexts&, s: Snapshot&) {
    var rows = Rows {};
    for actor in c.actors {
        let base = c.prepare(s, actor, "");
        sort(c.weapons);
        let previous = rows.profile(c.codes.len, base, actor.minion, c.present, c.weapons);
        c.offsets.push(if previous >= 0 { previous } else { c.codes.len });
        if previous < 0 {
            for j in c.support.len { c.codes.push(c.context_code(base, actor.minion, j, "", -1)); }
        }
    }
}
fn support_column(c: SupportContexts&, id: i32) -> i32 { return lookup_index(c.column, id); }
fn code_at(c: SupportContexts&, row: i64, column: i64) -> u8 { return c.codes[c.offsets[row] + column]; }
fn actor_row(c: SupportContexts&, id: i32, minion: bool) -> i64 {
    let r = lookup_index(c.row, id) as i64;
    if !minion { return r; }
    if r < 0 || r + 1 >= c.actors.len || c.actors[r + 1].skill != id { return -1; }
    return r + 1;
}
fn predict(c: SupportContexts&, s: Snapshot&, id: i32, support: i32, minion: bool, origin: u8[:], weapon: u8[:], quality: u8[:], linked: i32) -> u8 {
    if id < 0 || support < 0 || support == linked || c.actor_row(id, minion) < 0 { return '?'; }
    let column = c.support_column(support); if column < 0 { return '?'; }
    var weapon_id: i32 = -1;
    if weapon.len > 0 { let w = s.nodes.get(str("WeaponClass:", weapon)); guard w else { return '?'; } weapon_id = w; }
    if linked >= 0 {
        let linked_column = c.support_column(linked); if linked_column < 0 { return '?'; }
        // A linked support cannot bootstrap itself. Minion type additions
        // come from the summoner; active additions stay on the tested actor.
        let plain = c.prepare(s, Actor { id, false }, quality);
        if c.context_code(plain, false, linked_column, origin, weapon_id) != 'P' { return '?'; }
    }
    let base = c.prepare(s, Actor { id, minion }, quality, linked);
    return c.context_code(base, minion, column, origin, weapon_id);
}
fn context_matrix(c: SupportContexts&, s: Snapshot&, out: u8[>..]&) {
    out.append("effect\tactor"); for id in c.support { format(out, "\t", s.names[id]); } out.push('\n');
    for a, i in c.actors {
        format(out, s.names[a.skill], if a.minion { "\tminion" } else { "\teffect" });
        for code in code_row(c.codes, c.offsets, i, c.support.len) { out.push('\t'); out.push(code); } out.push('\n');
    }
}

fn observation_header() -> const u8[:] {
    return "patch\teffect\tsupport\tactor\tsource\tweapon\tquality_types\tlinked_support\tobserved\tevidence\n";
}
fn playtest_plan(patch: u8[:], changes: u8[:], plan: u8[>..]&) {
    plan.append(observation_header());
    for line, i in split(changes, '\n') {
        if i == 0 || line.len == 0 { continue; }
        let fields = split(line, '\t'); format(plan, patch, "\t", fields[0], "\t", fields[1], "\t", if fields.len > 4 { fields[4] } else { "effect" }, "\t\t\t\t\t\t\n");
    }
}
fn node_id(s: Snapshot&, name: u8[:]) -> i32 {
    let id = s.nodes.get(name); if id { return id; } return -1;
}
fn observations(c: SupportContexts&, s: Snapshot&, patch: u8[:], text: u8[:], out: u8[>..]&) -> bool {
    let header = observation_header(); format(out, header[..header.len - 1], "\twithout_link\tpredicted\tresult\n");
    if text.len == 0 { return true; }
    if !starts_with(text, header) { return false; }
    for row in split(text[header.len..], '\n') {
        if row.len == 0 { continue; }
        let f = split(row, '\t');
        if f.len != 10 || f[0] != patch || (f[3] != "effect" && f[3] != "minion") || contains(row, '\r') { return false; }
        if f[8].len == 0 && f[9].len == 0 { continue; }
        if (f[8] != "pass" && f[8] != "fail") || trim(f[9]).len == 0 { return false; }
        if f[4] != "gem" && f[4] != "item" && f[4] != "passive" { return false; }
        if f[6] != "" && f[6] != "off" && f[6] != "on" { return false; }
        let id = s.node_id(f[1]); let sup = s.node_id(f[2]); let linked = s.node_id(f[7]);
        if id < 0 || sup < 0 || c.actor_row(id, f[3] == "minion") < 0 || c.support_column(sup) < 0 { return false; }
        if f[7].len > 0 && (linked < 0 || c.support_column(linked) < 0 || linked == sup) { return false; }
        let without = c.predict(s, id, sup, f[3] == "minion", f[4], f[5], f[6], -1);
        let code = if linked < 0 { without } else { c.predict(s, id, sup, f[3] == "minion", f[4], f[5], f[6], linked) };
        let result = if contains("?WQM", code) { "Unresolved" } else if (code == 'P') == (f[8] == "pass") { "Consistent" } else { "Review" };
        format(out, row, "\t"); out.push(without); out.push('\t'); out.push(code); format(out, "\t", result, "\n");
    }
    return true;
}

fn context_changes(old: Snapshot&, a: SupportContexts&, now: Snapshot&, b: SupportContexts&, out: u8[>..]&) {
    out.append("active\tsupport\tprevious\tcurrent\tactor\n");
    var previous: i32[>..] = [];
    for id in b.support { let n = old.node_id(now.names[id]); previous.push(if n < 0 { -1 } else { a.support_column(n) }); }
    for actor, i in b.actors {
        let n = old.node_id(now.names[actor.skill]); if n < 0 { continue; }
        let r = a.actor_row(n, actor.minion); if r < 0 { continue; }
        let prior = code_row(a.codes, a.offsets, r, a.support.len); let current = code_row(b.codes, b.offsets, i, b.support.len);
        for p, j in previous {
            if p < 0 { continue; }
            let before = prior[p]; let after = current[j];
            if (before == 'P') == (after == 'P') || !contains("PXNDBSG", before) || !contains("PXNDBSG", after) { continue; }
            format(out, now.names[actor.skill], "\t", now.names[b.support[j]], "\t"); out.push(before); out.push('\t'); out.push(after);
            out.append(if actor.minion { "\tminion\n" } else { "\teffect\n" });
        }
    }
}

// Unit-cost greedy set cover. Marginal gains only decrease and are at most
// three, so three ordered scans suffice; no rescoring heap or quadratic sort.
fn priorities(changes: u8[:], out: u8[>..]&) {
    var skills = dictionary<const u8[:], bool> {};
    var supports = dictionary<const u8[:], bool> {};
    var transitions = dictionary<const u8[:], bool> {};
    let header, rows, ok = split_once(changes, '\n');
    format(out, "gain\t", header, "\n");
    for threshold in [3, 2, 1] {
        for row in split(rows, '\n') {
            if row.len == 0 { continue; }
            let skill, rest, found = split_once(row, '\t');
            let support, transition, valid = split_once(rest, '\t');
            if !found || !valid { abort("invalid support transition"); }
            var gain = 0;
            if !skills.contains(skill) { gain++; }
            if !supports.contains(support) { gain++; }
            if !transitions.contains(transition) { gain++; }
            if gain != threshold { continue; }
            skills.insert(skill, true); supports.insert(support, true); transitions.insert(transition, true);
            format(out, gain, "\t", row, "\n");
        }
    }
}
