namespace profiling;
import std;
import dictionary;

// Only recognize claims whose units, subject and endpoints are explicit.
// A crossbow percentage has no level in the notes; show a sample, not a verdict.
enum ClaimKind { Damage, Penalty, Multiplier, Mana }
struct NoteCheck {
    line:  const u8[:], title: const u8[:], effect: const u8[:], kind: ClaimKind,
    level: i64, previous: i64, current: i64,
}
fn note_number(text: u8[:]) -> i64 {
    let value, ok = parse_int(text);
    return if ok && value >= 0 && value <= 1000000 { value } else { -1 };
}
fn note_range(text: u8[:], percent: bool) -> i64, i64 {
    let a, b, pair = split_once(text, '-');
    if !pair { return -1, -1; }
    let first = if percent && ends_with(a, "%") { a[..a.len - 1] } else { a };
    return note_number(first), note_number(b);
}
fn parse_notes(notes: u8[:], checks: NoteCheck[>..]&) {
    var costs = false;
    for row in split(notes, '\n') {
        let child = starts_with(row, "* ");
        if !child { costs = row == "The mana costs of various [[Crossbow]] skills have been reduced:"; }
        let line = if child { row[2..] } else { row };
        if !starts_with(line, "{{il|") { continue; }
        let title, rest, closed = split_once(line[5..], "}}");
        if !closed || title.len == 0 || contains(title, '|') || contains(line, '\t') || contains(line, '\r') { continue; }
        let reduction = " reduced by approximately ";
        if child && costs && starts_with(rest, reduction) && ends_with(rest, "%.") {
            let amount = note_number(rest[reduction.len..rest.len - 2]);
            if amount >= 0 && amount <= 100 { checks.push(NoteCheck { line, title, title, ClaimKind.Mana, 20, 0, amount }); }
            continue;
        }
        if child || !ends_with(rest, "%).") { continue; }
        let body = rest[..rest.len - 3];
        let neutral = " Support no longer has a Mana Cost Multiplier (previously ";
        if starts_with(body, neutral) {
            let before = note_number(body[neutral.len..]);
            if before >= 0 { checks.push(NoteCheck { line, title, title, ClaimKind.Multiplier, 1, before, 100 }); }
            continue;
        }
        let possessive = if starts_with(body, "’s ") { "’s ".len } else if starts_with(body, "'s ") { 3 } else { 0 };
        let penalty = "Movement Speed Penalty while channeling is now ";
        if possessive > 0 && starts_with(body[possessive..], penalty) {
            let now, old, found = split_once(body[possessive + penalty.len..], "% (from ");
            let before = note_number(old); let after = note_number(now);
            if found && before >= 0 && after >= 0 { checks.push(NoteCheck { line, title, title, ClaimKind.Penalty, 0, before, after }); }
            continue;
        }
        let prefix, damage, a = split_once(body, " now deals ");
        if !a || (prefix.len > 0 && (possessive == 0 || prefix.len <= possessive)) { continue; }
        let effect = if prefix.len > 0 { prefix[possessive..] } else { title };
        let now, tail, b = split_once(damage, "% of attack damage at gem levels ");
        let levels, old, c = split_once(tail, " (previously ");
        if !b || !c { continue; }
        let first, last = note_range(levels, false); let x, y = note_range(old, true); let u, v = note_range(now, true);
        if first < 1 || last <= first || min(min(x, y), min(u, v)) < 0 { continue; }
        checks.push(NoteCheck { line, title, effect, ClaimKind.Damage, first, x, u });
        checks.push(NoteCheck { line, title, effect, ClaimKind.Damage, last, y, v });
    }
}

// Resolve the subject before reading any numbers. Never select an effect by
// looking for the expected value, or cross an article's variant boundary.
fn claim_target(s: Snapshot&, check: NoteCheck) -> i32 {
    let article = s.nodes.get(str("Article:", check.title)); guard article else { return -1; }
    var count = 0; var target: i32 = -1;
    s.graph.each(article, false) { draft =>
        if s.edge_field(draft) == "draft" {
            s.graph.each(draft.dst, false) { link =>
                let role = s.edge_field(link); let skill = s.names[link.dst];
                if (role == "primary" || role == "additional effect") && starts_with(skill, "Skill:") {
                    if check.kind == ClaimKind.Multiplier {
                        if role == "primary" && s.flag(link.dst, "IsSupport") { target = link.dst; count++; }
                    } else if s.counts.contains(str(skill, "\tname\t=", check.effect)) {
                        fn typed(key: u8[:]) -> bool { return s.has_type(skill, "ActiveSkillTypes", key); }
                        if check.kind == ClaimKind.Mana && typed("Mechanic:CrossbowSkill") { target = link.dst; count++; }
                        if (check.kind == ClaimKind.Damage && typed("Mechanic:Attack") && typed("Mechanic:Hit")) || (check.kind == ClaimKind.Penalty && typed("Mechanic:Channel")) {
                            s.graph.each(link.dst, false) { e =>
                                if s.edge_field(e) == "primary" && starts_with(s.names[e.dst], "StatSet:") { target = e.dst; count++; }
                            };
                        }
                    }
                }
            };
        }
    };
    return if count == 1 { target } else { -1 };
}
fn check_key(k: ClaimKind) -> const u8[:] {
    return if k == ClaimKind.Damage { "BaseMultiplier" } else if k == ClaimKind.Penalty { "ConstantStatsValues movement_speed_+%_final_while_performing_action" } else if k == ClaimKind.Multiplier { "CostMultiplier" } else { "Cost Mana" };
}
// Limit the literal index to requested targets. A second value for the same
// property is ambiguous, including repeated identical records.
fn readings(s: Snapshot&, checks: NoteCheck[:], ids: i32[>..]&, values: i64[>..]&) {
    var wanted = dictionary<i32, bool> {};
    for check in checks {
        let id = s.claim_target(check); ids.push(id);
        if id >= 0 { wanted.insert(id, true); }
    }
    var literals = dictionary<const u8[:], i64> {};
    if wanted.count > 0 {
        for row, i in s.records {
            if !starts_with(row, "Skill:") && !starts_with(row, "StatSet:") { continue; }
            let id, rest, ok = split_once(row, '\t'); let node = s.nodes.get(id);
            if node && wanted.contains(node) {
                let key, v, valid = split_once(row, "\t=");
                if valid {
                    let n = s.counts.get(row); guard n else { abort(row); }
                    literals.insert(key, if n != 1 || literals.contains(key) { -1 } else { i });
                }
            }
        }
    }
    for check, i in checks {
        values.push(-1); if ids[i] < 0 { continue; }
        let index = literals.get(str(s.names[ids[i]], "\t", check_key(check.kind)));
        guard index else { continue; } if index < 0 { continue; }
        let key, v, valid = split_once(s.records[index], "\t=");
        if check.kind == ClaimKind.Penalty {
            let n, ok = parse_int(v); if ok && n <= 0 && n >= -1000000 { values[i] = -n; }
        } else {
            var runs: SpanValue[>..] = []; if !read_runs(v, runs) { continue; }
            for run in runs {
                if run.first <= check.level && check.level <= run.last && run.value >= -10000 && run.value <= 100000000 {
                    values[i] = if check.kind == ClaimKind.Damage { 10000 + run.value } else { run.value };
                }
            }
        }
    }
}
fn note_checks(old: Snapshot&, now: Snapshot&, notes: u8[:], revision: i64, out: u8[>..]&) {
    out.append("article\tnotes_revision\tproperty\tlevel\tnote_previous\tnote_current\tclient_previous\tclient_current\tresult\tentity\tbullet\n");
    var checks: NoteCheck[>..] = []; parse_notes(notes, checks);
    if checks.len == 0 { return; }
    var a: i32[>..] = []; var b: i32[>..] = []; var left: i64[>..] = []; var right: i64[>..] = [];
    old.readings(checks, a, left); now.readings(checks, b, right);
    for check, i in checks {
        let label = if check.kind == ClaimKind.Damage { "Attack damage" } else if check.kind == ClaimKind.Penalty { "Movement penalty" } else if check.kind == ClaimKind.Multiplier { "Cost multiplier" } else { "Mana cost" };
        let scale = if check.kind == ClaimKind.Damage { 100 } else { 1 };
        let mana = check.kind == ClaimKind.Mana;
        format(out, check.title, "\t", revision, "\t", label, "\t"); if check.level > 0 { format(out, check.level); }
        if mana { format(out, "\t\t~", check.current, "% less"); }
        else { format(out, "\t", check.previous, "%\t", check.current, "%"); }
        for value in [left[i], right[i]] {
            out.push('\t'); if value < 0 { continue; }
            decimal(out, value, scale, 2, false); if !mana { out.push('%'); }
        }
        out.push('\t');
        let same = a[i] >= 0 && b[i] >= 0 && old.names[a[i]] == now.names[b[i]];
        if !same || left[i] < 0 || right[i] < 0 || (mana && left[i] == 0) { out.append("Unresolved"); }
        else if mana { out.append("Sample only: "); decimal(out, (right[i] - left[i]) * 100, left[i], 2, false); out.push('%'); }
        else if check.previous * scale == left[i] && check.current * scale == right[i] { out.append("Match"); }
        else { out.append("Discrepancy"); }
        out.push('\t'); if same { out.append(now.names[b[i]]); } format(out, "\t", check.line, "\n");
    }
}
