import std;
import game from "../game";

fn is_command(s: SkillData&, effect: i64) -> bool {
    let owner = gem_ref(s.effects, effect, "ActiveSkill");
    if owner < 0 { return false; }
    let id = gem_text(s.active, owner, "Id");
    return id == "command_minion" || id == "command_minion_channelled";
}

fn command_target(s: SkillData&, effect: i64) -> i64 {
    let row = s.index.commands.get(effect);
    if row { return row; }
    return -1;
}

fn command_action<F>(actions: i64[:], offset: i64) -> i64 {
    if offset < 0 { return -1; }
    var n = 0;
    for id in actions {
        if id < 0 || !F(id) { continue; }
        if n == offset { return id; }
        n++;
    }
    return -1;
}

fn command_stat(s: SkillData&, effect: i64, key: u8[:], err: u8[>..]&) -> i64 {
    let set = gem_ref(s.effects, effect, "StatSet");
    if set < 0 { return 0; }
    var stats:   game::Stat[>..]  = [];
    var ignored: const u8[:][>..] = [];
    if !base_stats(s, set, stats, ignored, err) { return 0; }
    return skill_value(stats, key);
}

// Only the resolved action rows survive. Release the monster table before
// loading description files and projecting any levels.
fn resolve_commands(s: SkillData&, commands: i64[:], cleric: bool, err: u8[>..]&) -> bool {
    if commands.len == 0 && !cleric { return true; }
    var data = GemData { s.client.root, s.client.build, s.client.lang };
    if !gem_load_tables(data, ["MinionType", "MonsterVarieties"], 0, err) { return false; }
    let types = gem_table(data, "MinionType");
    let monsters = gem_table(data, "MonsterVarieties");
    var index = game::RowIndex {};
    if monsters.count > 0 && !index.build(monsters, monsters.column("Id")) { err.append("Invalid monster identifiers."); return false; }
    if cleric {
        let row = index.lookup("Metadata/Monsters/Skeletons/PlayerSummoned/SkeletonClericPlayerSummoned_");
        let actions, ok = gem_list(monsters, row, "GrantedEffects");
        for name in ["ResurrectSkeletonClericMinion", "HealSkeletonClericMinion"] {
            for j in actions.count {
                if !actions.missing(j) && gem_text(s.effects, actions.integer(j), "Id") == name {
                    s.index.cleric.push(actions.integer(j)); break;
                }
            }
        }
    }
    fn enabled(id: i64) -> bool { command_stat(s, id, "is_commandable_skill", err) != 0 }
    for command in commands {
        let offset = command_stat(s, command, "command_minion_skill_index_offset", err);
        if err.len > 0 { return false; }
        if offset < 0 { continue; }
        let kind = gem_text(types, gem_ref(s.effects, command, "MinionType"), "Id");
        if kind == "MercenaryCompanion" {
            let ids = ["LeapSlamSquire", "ShieldWallSquire", "WarcrySquire"];
            if offset >= ids.len { continue; }
            let col = s.effects.column("Id");
            for i in s.effects.count {
                let name, ok = s.effects.text(i, col);
                if ok && name == ids[offset] {
                    if enabled(i) { s.index.commands.insert(command, i); }
                    break;
                }
            }
        } else {
            let id = gem_text(s.effects, command, "Id");
            for line in split(embed_file("summons.tsv"), '\n') {
                let key, path, ok = split_once(line, '\t');
                if !ok || key != (if kind.len > 0 { kind[..] } else { id[..] }) { continue; }
                let row = index.lookup(path);
                if row < 0 { break; }
                let refs, valid = gem_list(monsters, row, "GrantedEffects");
                if !valid { format(err, "Invalid minion actions for ", id); return false; }
                var actions: i64[>..] = [];
                for j in refs.count { if !refs.missing(j) { actions.push(refs.integer(j)); } }
                let target = command_action(actions, offset) { action => enabled(action) };
                if target >= 0 { s.index.commands.insert(command, target); }
                break;
            }
        }
        if err.len > 0 { return false; }
    }
    return true;
}

fn action_levels(page: SkillPage&, owner: i64, axis: GemAxis&, first: i64) -> i64[>..] {
    var keys: i64[>..] = [];
    let start = if axis.get(first) >= 0 && first <= 20 { first } else { 1 };
    for n in start..21 { if axis.get(n) >= 0 { keys.push(n); } }
    if keys.len > 0 {
        for n in keys[0]..keys[keys.len - 1] { if axis.get(n) < 0 { page.section_gap(owner, n); } }
    }
    return keys;
}

fn action_cost(v: SkillView&, page: SkillPage&, parts: SkillSections&, sorted: i64[>..]&, effect: i64, keys: i64[:]) {
    let owner = gem_ref(v.data.effects, effect, "StatSet");
    if owner < 0 { return; }
    var axis = GemAxis {};
    if !axis.collect(v.data.index.levels, v.data.rows, owner, "GemLevel", page.error) { return; }
    let rows = section_rows(v, page, owner, axis, keys);
    var cost: u8[>..] = [];
    effect_properties(v.data, effect, rows, cost, page.error, true);
    if cost.len == 0 { return; }
    let label = set_label(v.data, owner, "");
    let text = v.links.keywords(cost, false);
    if sorted.len > 0 && label.len > 0 {
        let i = sorted[sorted.len - 1];
        if parts.items[i].name == label {
            parts.items[i].text = gem_keep(parts.bytes, str(text, "<br>", parts.items[i].text));
            parts.items[i].support = false;
            return;
        }
    }
    sorted.push(parts.items.len);
    parts.add(label, text);
}

fn action_sections(v: SkillView&, page: SkillPage&, parts: SkillSections&, sorted: i64[>..]&, effect: i64, minimum: i64, standalone: bool) {
    let s .= v.data;
    let active = gem_ref(s.effects, effect, "ActiveSkill");
    let parent = gem_ref(s.effects, effect, "StatSet");
    if active < 0 || parent < 0 { return; }
    let label = gem_text(s.active, active, "DisplayedName");
    let sets, ok = gem_list(s.effects, effect, "AdditionalStatSets");
    if !ok { page.error.append("Invalid minion stat sets."); return; }
    var base = GemAxis {};
    if !base.collect(s.index.levels, s.rows, parent, "GemLevel", page.error) { return; }
    for i in sets.count + 1 {
        if i > 0 && sets.missing(i - 1) { continue; }
        let owner = if i == 0 { parent } else { sets.integer(i - 1) };
        if hidden_set(s, owner) { continue; }
        var axis = GemAxis {};
        if i == 0 { axis = base; }
        else if !axis.collect(s.index.levels, s.rows, owner, "GemLevel", page.error) { return; }
        let keys = action_levels(page, owner, axis, minimum);
        if keys.len == 0 { continue; }
        var rows:    i64[>..] = [];
        var parents: i64[>..] = [];
        for key in keys { rows.push(axis.get(key)); parents.push(base.get(key)); }
        var samples = SkillSamples {};
        var inherited = SkillSamples {};
        if !sample_rows(s, owner, rows, samples, page.error) { return; }
        var lead: u8[>..] = [];
        if i == 0 {
            if !standalone { gem_line(lead, gem_text(s.active, active, "Description")); }
            effect_properties(s, effect, rows, lead, page.error);
        } else if !sample_rows(s, parent, parents, inherited, page.error) { return; }
        let request = SectionRequest { owner, skill_file(s, effect, v.book, i), rows, rows[..0], inherited.rows, label, lead };
        let n = parts.items.len;
        render_section(v, page, parts, request, samples);
        if parts.items.len > n { sorted.push(n); }
    }
}
