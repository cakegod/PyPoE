namespace profiling;
import std;

fn set_role(field: u8[:]) -> bool { return field == "primary" || starts_with(field, "secondary "); }
fn supplies_stat(field: u8[:]) -> bool {
    return field == "FloatStats" || field == "ConstantStats" || field == "AdditionalStats" || field == "AdditionalFlags" || field == "ImplicitStats";
}
// Quality can introduce an entirely new stat. Require a *lost* dependency
// from the same skill and keep inputs/outputs distinct from quality grants.
fn uses_stat(s: Snapshot&, skill: i32, stat: i32) -> bool {
    if skill < 0 || stat < 0 { return false; }
    var found = false;
    s.graph.each(skill, false) { e =>
        let role = s.edge_field(e);
        if e.dst == stat && (role == "Input_Stats" || role == "Output_Stats" || role == "SecondarySkillSpecificStats") { found = true; }
        if !found && set_role(role) {
            s.graph.each(e.dst, false) { t => if t.dst == stat && supplies_stat(s.edge_field(t)) { found = true; } };
        }
    };
    return found;
}
fn mechanic_checks(old: Snapshot&, now: Snapshot&, c: SupportContexts&, changes: u8[:], prose: u8[:], out: u8[>..]&) {
    out.append("rule\tentity\tdependency\tarticle\trevision\tevidence\n");
    // Restrict rules to playable-source records, not arbitrary monster skills.
    for id, j in c.support {
        let gate = &c.gates[j]; if gate.allow.n == 0 || gate.allow.invalid || gate.exclude.invalid || c.actors.len == 0 { continue; }
        var passes = false; var failed = 0; var unknown = 0;
        for i in c.actors.len {
            let code = c.code_at(i, j);
            if code == 'P' { passes = true; break; }
            if contains("NXD", code) { failed++; } else if contains("?QMW", code) { unknown++; }
        }
        if !passes && failed > 0 {
            format(out, "No passing actor\t", now.names[id], "\t\t\t\t", failed, " failed type/weapon checks; ", unknown, " unresolved; base actors only\n");
        }
    }
    var changed: bool[>..] = []; changed.resize(now.names.len, false);
    for line in split(changes, '\n') {
        if !starts_with(line, "added\t") && !starts_with(line, "removed\t") { continue; }
        let f = split(line, '\t'); if f.len != 5 { continue; } let node = now.node_id(f[2]); if node < 0 { continue; }
        if starts_with(f[2], "Skill:") || starts_with(f[2], "StatSet:") { changed[node] = true; }
        if !starts_with(f[2], "StatSet:") || !supplies_stat(f[3]) || f[0] != "added" || old.node_id(f[2]) < 0 { continue; }
        for element in ["fire", "lightning", "cold", "physical", "chaos"] {
            if f[4] != str("Stat:spell_minimum_base_", element, "_damage") { continue; }
            var mechanic = str("Mechanic:", element); mechanic[9] -= 32;
            now.graph.each(node, true) { e =>
                let skill = now.names[e.src]; let before = old.node_id(skill);
                if c.actor_row(e.src, false) >= 0 && before >= 0 && set_role(now.edge_field(e)) && !old.uses_stat(before, old.node_id(f[4])) && !now.has_type(skill, "ActiveSkillTypes", mechanic) {
                    format(out, "New damage\t", skill, "\t", f[2], "\t\t\t", f[4], " added without ", mechanic, "\n");
                }
            };
        }
    }
    for a in c.actors {
        if a.minion { continue; }
        let id = a.skill; let name = now.names[id]; let was = old.node_id(name);
        now.graph.each(id, false) { e =>
            let key = now.edge_field(e); let stat_name = now.names[e.dst];
            if (key == "Stats" || key == "AltStats") && was >= 0 && old.counts.contains(now.records[e.element]) && old.uses_stat(was, old.node_id(stat_name)) && !now.uses_stat(id, e.dst) {
                format(out, "Quality dependency\t", name, "\t", stat_name, "\t\t\tRetained ", key, " lost a previously shared stat; check replacement or quality-only grant\n");
            }
        };
    }
    for line in now.records {
        if !starts_with(line, "StatSet:") { continue; }
        let set, amount, ok = split_once(line, "\tConstantStatsValues movement_speed_+%_final_while_performing_action\t=");
        if !ok { continue; }
        let penalty, valid = parse_int(amount); if !valid || penalty >= 0 { continue; }
        now.graph.each(now.node_id(set), true) { e =>
            let name = now.names[e.src];
            if c.actor_row(e.src, false) >= 0 && set_role(now.edge_field(e)) {
                let flag = now.has_type(name, "ActiveSkillTypes", "Mechanic:UsableWhileMoving");
                let stat = now.uses_stat(e.src, now.node_id("Stat:can_perform_skill_while_moving"));
                if !flag || !stat {
                    format(out, "Movement penalty\t", name, "\t", set, "\t\t\t", penalty, "%; missing ", if !flag { "UsableWhileMoving" } else { "" }, if !flag && !stat { " and " } else { "" }, if !stat { "can_perform_skill_while_moving" } else { "" }, "\n");
                }
            }
        };
    }
    // The presence of a version row isn't evidence its text covers the change.
    // The absence of one isn't evidence the page was never edited.
    for row in split(prose, '\n') {
        if find(row, "\tRevision\t") < 0 { continue; }
        let f = split(row, '\t'); if f.len != 9 || f[5] != "Revision" || f[3].len > 0 || f[7].len > 0 { continue; }
        let gem = now.node_id(str("Gem:", f[2])); if gem < 0 { continue; }
        now.graph.each(gem, false) { e =>
            let role = now.edge_field(e);
            if skill_role(role) && c.actor_row(e.dst, false) >= 0 {
                fn signal(dependency: i32) {
                    format(out, "Secondary history\t", now.names[e.dst], "\t", now.names[dependency], "\t", f[0], "\t", f[1], "\t", if role == "primary" { "secondary stat set" } else { role }, " changed; no matching patch history row found\n");
                }
                if role != "primary" && changed[e.dst] { signal(e.dst); }
                now.graph.each(e.dst, false) { t =>
                    let field = now.edge_field(t);
                    if changed[t.dst] && set_role(field) && (role != "primary" || field != "primary") { signal(t.dst); }
                };
            }
        };
    }
}
