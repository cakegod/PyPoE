namespace profiling;
import std;
import dictionary;

fn single_edge(s: Snapshot&, id: i32, key: u8[:]) -> i32 {
    if id < 0 { return -1; }
    var result: i32 = -1; var n = 0;
    s.graph.each(id, false) { e => if s.edge_field(e) == key { result = e.dst; n++; } };
    return if n == 1 { result } else { -1 };
}
// Do not infer roman numerals, follow approximate name matches, or let a
// renamed support select a different effect in the previous snapshot.
root struct EditorIndex {
    supports: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    names:    dictionary<i32, const u8[:]> = dictionary<i32, const u8[:]> {},
    series:   dictionary<i32, const u8[:]> = dictionary<i32, const u8[:]> {},
}
fn index_editor(index: EditorIndex&, s: Snapshot&) {
    for row in s.records {
        let gem = starts_with(row, "Gem:"); let skill = starts_with(row, "Skill:");
        if !gem && !skill && !starts_with(row, "StatSet:") { continue; }
        let source, property, valid = split_once(row, '\t');
        if (gem || skill) && starts_with(property, "name\t=") {
            let v = property["name\t=".len..]; let id = s.node_id(source);
            index.names.insert(id, if index.names.contains(id) { "" } else { v });
            if !gem { continue; }
            let primary = s.single_edge(id, "primary"); if primary < 0 || !s.flag(primary, "IsSupport") { continue; }
            let prev = index.supports.get(v);
            if !prev || prev == primary { index.supports.insert(v, primary); } else { index.supports.insert(v, -1); }
        } else if !gem {
            let key = if skill { "Cooldown\t=" } else { "BaseMultiplier\t=" };
            if !starts_with(property, key) { continue; }
            let id = s.node_id(source); let count = s.counts.get(row);
            if count { index.series.insert(id, if count != 1 || index.series.contains(id) { "" } else { property[key.len..] }); }
        }
    }
}
fn skill_role(key: u8[:]) -> bool { return key == "primary" || key == "additional effect" || key == "minion command"; }
fn check_actors(s: Snapshot&, c: SupportContexts&, gem: i32, sup: i32, evidence: u8[>..]&) -> u8 {
    if gem < 0 || sup < 0 { return '?'; }
    let column = c.support_column(sup); if column < 0 { return '?'; }
    var passes = false; var unknown = false; var seen = false;
    s.graph.each(gem, false) { e =>
        let role = s.edge_field(e);
        if skill_role(role) && starts_with(s.names[e.dst], "Skill:") && !s.flag(e.dst, "IsSupport") {
            for minion in [false, true] {
                let actor = c.actor_row(e.dst, minion);
                if actor < 0 { if !minion { unknown = true; } continue; }
                let code = c.code_at(actor, column);
                if seen { evidence.append("; "); }
                format(evidence, role, " ", s.names[e.dst], if minion { " minion=" } else { "=" }); evidence.push(code);
                if code == 'X' && c.gates[column].exclude.n == 1 {
                    let token = c.gates[column].exclude.tokens[0];
                    if token > 0 { format(evidence, " [", s.names[token - 1], "]"); }
                }
                if code == 'P' { passes = true; } if contains("WQM?", code) { unknown = true; } seen = true;
            }
        }
    };
    return if passes { 'P' } else if unknown || !seen { '?' } else { 'N' };
}
fn numeric_reading(index: EditorIndex&, id: i32, level: i64) -> i64 {
    let raw = index.series.get(id); guard raw else { return -1; }
    var runs: SpanValue[>..] = []; if !read_runs(raw, runs) { return -1; }
    for run in runs {
        if run.value < -10000 || run.value > 100000000 { return -1; }
        if level == 0 && runs.len == 1 && run.first == 1 { return run.value; }
        if level > 0 && run.first <= level && level <= run.last { return 10000 + run.value; }
    }
    return -1;
}
fn editor_checks(old: Snapshot&, before: SupportContexts&, now: Snapshot&, current: SupportContexts&, articles: u8[:], prose: u8[:], out: u8[>..]&) -> bool {
    out.append("article\trevision\tdraft\thold\tline\tkind\tvalue\tdetail\tresult\tentity\tprevious\tcurrent\tquote\n");
    if prose.len == 0 { return true; }
    if !starts_with(prose, evidence_header()) { return false; }
    var revisions = 0; var linked = dictionary<const u8[:], bool> {};
    for row, i in split(articles, '\n') { if i > 0 && row.len > 0 { linked.insert(row, false); } }
    var index = EditorIndex {}; index.index_editor(now);
    for line, i in split(prose, '\n') {
        if i == 0 || line.len == 0 { continue; }
        let f = split(line, '\t'); if f.len != 9 { return false; }
        let key = line[..f[0].len + f[1].len + f[2].len + f[3].len + 3];
        let marker = linked.get(key); guard marker else { return false; } if marker != false { return false; }
        let title = f[0]; let kind = f[5]; let text = f[6]; let detail = f[7];
        if kind == "Revision" { marker = true; revisions++; continue; }
        let gem_name = str("Gem:", f[2]); let gem = now.node_id(gem_name); let skill = now.single_edge(gem, "primary");
        var entity = gem; var result: const u8[:] = "Unresolved"; var prior = str(""); var reason = str("");
        fn compare_claim(same: bool) { result = if same { "Consistent" } else { "Review" }; }
        if kind == "Lead" {
            let client = index.names.get(gem);
            if client && client.len > 0 {
                reason.append(client);
                if client == detail { compare_claim(text == client); }
            }
        } else if kind == "Behaviour" && text == "Hit" {
            entity = skill;
            if skill >= 0 && now.has_type(now.names[skill], "ActiveSkillTypes", "Mechanic:Hit") {
                result = "Context"; reason.append("Hit is a support type, not proof of an in-game hit");
            }
        } else if kind == "Weapon" {
            entity = skill;
            if skill >= 0 {
                var matched = false; var n = 0;
                now.graph.each(skill, false) { e =>
                    if now.edge_field(e) == "WieldableClasses" {
                        if n > 0 { reason.append(", "); } reason.append(now.names[e.dst]); n++;
                        if now.names[e.dst] == str("WeaponClass:", text) { matched = true; }
                    }
                };
                if n > 0 { compare_claim(matched && n == 1); }
            }
        } else if kind == "Command" {
            entity = now.single_edge(gem, "minion command");
            let label = index.names.get(entity);
            if label && label.len > 0 { reason.append(label); compare_claim(label == text); }
        } else if kind == "Damage" || kind == "Cooldown" {
            let damage = kind == "Damage"; let level = if damage { note_number(detail) } else { 0 };
            if damage && level < 1 { return false; }
            entity = if damage { now.claim_target(NoteCheck { line, title, title, ClaimKind.Damage, level, 0, 0 }) } else { skill };
            if !damage && detail.len > 0 {
                entity = now.single_edge(gem, detail);
                if detail == "additional effect" && entity >= 0 && (!now.has_type(now.names[entity], "ActiveSkillTypes", "Mechanic:Triggered") || !now.counts.contains(str(now.names[entity], "\tname\t=", title))) { entity = -1; }
            }
            let value = index.numeric_reading(entity, level);
            if value >= 0 {
                if damage { decimal(reason, value, 100, 2, false); reason.push('%'); }
                else { format(reason, value, " ms"); }
                compare_claim(value == note_number(text) * (if damage { 100 } else { 1 }));
            }
        } else if kind == "Recommended" || kind == "Can support" || kind == "Cannot support" {
            let support = index.supports.get(text); entity = -1;
            if support && support >= 0 {
                entity = support;
                let code = now.check_actors(current, gem, entity, reason);
                let prev = old.check_actors(before, old.node_id(gem_name), old.node_id(now.names[entity]), prior);
                if code != '?' {
                    compare_claim((code == 'P') == (kind != "Cannot support"));
                    if result == "Review" && prev != '?' && prev != code { result = "New conflict"; }
                }
            }
        } else { return false; }
        if f[3].len > 0 { result = "Held"; }
        format(out, line[..line.len - f[8].len], result, "\t"); if entity >= 0 { out.append(now.names[entity]); }
        format(out, "\t", prior, "\t", reason, "\t", f[8], "\n");
    }
    return linked.count > 0 && revisions == linked.count;
}

// Validate client suggestions independently. Membership is never an input
// to the predictor, and absence from the list does not imply exclusion.
fn client_checks(s: Snapshot&, c: SupportContexts&, patch: u8[:], source: u8[:], out: u8[>..]&) -> bool {
    out.append("patch\tbase\tsupport\tgem\teffect\tresult\tevidence\n");
    let header = "patch\tbase\tsupport\n";
    if !starts_with(source, header) { return false; }
    var evidence = str("");
    for row in split(source[header.len..], '\n') {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        if fields.len != 3 || fields[0] != patch || fields[1].len == 0 || fields[2].len == 0 { return false; }
        fn variant(key: u8[:]) -> i32 { return s.single_edge(s.node_id(str("Item:", key)), "variant"); }
        let gem = variant(fields[1]); let sup = s.single_edge(variant(fields[2]), "primary");
        evidence.clear(); let code = s.check_actors(c, gem, sup, evidence);
        let result = if code == 'P' { "Consistent" } else if code == 'N' { "Review" } else { "Unresolved" };
        format(out, row, "\t"); if gem >= 0 { out.append(s.names[gem]); } out.push('\t'); if sup >= 0 { out.append(s.names[sup]); }
        format(out, "\t", result, "\t", evidence, "\n");
    }
    return true;
}

// A missing whole list, or an unresolved entry on it, is not a removal.
root struct Suggestions {
    complete: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    listed:   dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
}
fn index_list(index: Suggestions&, report: u8[:]) {
    for row, i in split(report, '\n') {
        if i == 0 || row.len == 0 { continue; }
        let f = split(row, '\t'); let gem = f[3]; if gem.len == 0 { continue; }
        if f[4].len == 0 { index.complete.insert(gem, false); continue; }
        if !index.complete.contains(gem) { index.complete.insert(gem, true); }
        let pos = f[0].len + f[1].len + f[2].len + 3;
        index.listed.insert(row[pos..pos + gem.len + 1 + f[4].len], true);
    }
}
fn membership(index: Suggestions&, gem: u8[:], pair: u8[:]) -> const u8[:] {
    if index.listed.contains(pair) { return "Listed"; }
    let full = index.complete.get(gem); if full && full == true { return "Not listed"; }
    return "Unknown";
}
fn review_queue(editor: u8[:], previous: u8[:], current: u8[:], out: u8[>..]&) {
    var a = Suggestions {}; var b = Suggestions {}; a.index_list(previous); b.index_list(current);
    for line, i in split(editor, '\n') {
        if i == 0 { format(out, line, "\tprevious_suggestions\tcurrent_suggestions\n"); continue; }
        if line.len == 0 { continue; }
        let f = split(line, '\t'); if f[8] != "Review" && f[8] != "New conflict" { continue; }
        if f[5] == "Recommended" {
            let gem = str("Gem:", f[2]); let pair = str(gem, "\t", f[9]);
            format(out, line, "\t", a.membership(gem, pair), "\t", b.membership(gem, pair), "\n");
        } else { format(out, line, "\t\t\n"); }
    }
}
