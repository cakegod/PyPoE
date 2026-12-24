import std;
import game from "./game";

// Stat order is determined by the CSD rule, not by a dict or DAT field
// order. A fixed companion can occur in a varying phrase. As in the original
// rendering it still has only one numbered id/value in the article.
fn skill1_stat_fields<Put>(c: Skill1Context&, samples: SkillSamples&, groups: SkillGroups&, fixed: const u8[:][:], changing: const u8[:][:], file: i64, cap: i64, step: i64, err: u8[>..]&) {
    let ix = max(0, step - 1); let row = samples.rows[ix]; let last = samples.rows[cap - 1];
    var text = str(""); var values: game::Stat[>..] = [];
    var inputs: game::Stat[>..] = [];
    for g in groups.items {
        if step != 0 {
            if !g.changing || !(any(g.ids) { skill_value(row, it) != 0 }) { continue; }
            gem_line(text, gem_stat_line(c.book, g.entry, row, err));
        } else if g.changing {
            inputs.clear(); var present = false;
            for id in g.ids { let a = skill_value(row, id); let b = skill_value(last, id); inputs.push(game::Stat { id, a, b }); if a != 0 || b != 0 { present = true; } }
            if present { gem_line(text, gem_stat_line(c.book, g.entry, inputs, err, false, true)); }
            continue;
        } else if !(any(g.ids) { contains(changing, it) }) { gem_line(text, gem_stat_line(c.book, g.entry, row, err)); }
        for id in g.ids {
            let val = skill_value(row, id);
            if val != 0 && !(step > 0 && contains(fixed, id)) && !(any(values) { it.id == id }) { values.push(game::Stat { id, val, val }); }
        }
    }
    let prefix = if step == 0 { str("static_") } else { str("level", step, "_") };
    if step > 0 && text.len > 0 { Put(str(prefix, "stat_text"), c.links.keywords(text, true, true)); }
    for v, j in values { Put(str(prefix, "stat", j + 1, "_id"), v.id); Put(str(prefix, "stat", j + 1, "_value"), str(v.low)); }
    if step == 0 { Put("stat_text", c.links.keywords(text, true)); }
}
