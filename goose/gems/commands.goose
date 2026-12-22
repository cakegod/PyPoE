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
fn resolve_commands(s: SkillData&, commands: i64[:], err: u8[>..]&) -> bool {
    if commands.len == 0 { return true; }
    var data = GemData { s.client.root, s.client.build, s.client.lang };
    if !gem_load_tables(data, ["MinionType", "MonsterVarieties"], 0, err) { return false; }
    let types = gem_table(data, "MinionType");
    let monsters = gem_table(data, "MonsterVarieties");
    var index = game::RowIndex {};
    if monsters.count > 0 && !index.build(monsters, monsters.column("Id")) { err.append("Invalid monster identifiers."); return false; }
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
