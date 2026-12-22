import std;
import game from "../game";
import storage from "../storage";

// Return -1 only for a missing optional file or with a diagnostic.
recursive fn read_stat_file(book: game::Descriptions&, root: u8[:], path: u8[:], lang: u8[:], idx: storage::Index&, err: u8[>..]&, optional: bool = false, depth: i64 = 0) -> i64 {
    let existing = book.source(path);
    if existing >= 0 {
        if book.files[existing].loading { format(err, "Cyclic translation include: ", path); return -1; }
        return existing;
    }
    if depth > 64 || !storage::safe(path) || !ends_with(path, ".csd") { format(err, "Invalid stat description path: ", path); return -1; }
    let file = book.files.len;
    {
        var raw: u8[>..] = [];
        var present = false;
        if !storage::load_checked(root, path, idx, raw, present) {
            if !present && optional { return -1; }
            if present || depth == 0 || !storage::extract(root, path, raw) { format(err, "Cannot read ", path); return -1; }
        }
        let text, ok = game::stat_text(raw, true);
        if !ok || !book.index_text(path, text, lang) {
            format(err, path, ": invalid UTF-16 stat description", if book.error.len > 0 { " near " } else { "" }, book.error);
            return -1;
        }
    }
    book.files[file].loading = true;
    for parent in book.files[file].includes {
        if read_stat_file(book, root, parent, lang, idx, err, false, depth + 1) < 0 { return -1; }
    }
    book.files[file].loading = false;
    return file;
}

fn skill_path(s: SkillData&, effect: i64) -> u8[>..] {
    let active = gem_ref(s.effects, effect, "ActiveSkill");
    if active < 0 { return str("Data/StatDescriptions/gem_stat_descriptions.csd"); }
    let path = gem_text(s.active, active, "StatDescription");
    var full: u8[>..] = [];
    if !contains(path, '/') { full.append("Data/StatDescriptions/"); }
    full.append(path);
    return full;
}

fn skill_file(s: SkillData&, effect: i64, book: game::Descriptions&, number: i64 = 0) -> i64 {
    let path = skill_path(s, effect);
    if number > 0 && ends_with(path, "/statset_0.csd") {
        let local = book.source(str(path[..path.len - 5], number, ".csd"));
        if local >= 0 { return local; }
    }
    return book.source(path);
}

fn prepare_skill_files(plan: GemTablePlan&, s: SkillData&, choices: GemChoice[:], files: storage::Index&, book: game::Descriptions&, links: game::Links&, err: u8[>..]&) -> bool {
    let d .= s.client;
    links.init_links(false);
    {
        // Link targets are English in all locales. Only the resolved terms
        // need to survive after this table is released.
        var english = GemData { d.root, d.build, "English" };
        if !plan.load_tables(english, GemUse.Keywords, err) { return false; }
        let terms = gem_table(english, "KeywordPopups");
        links.keyword_terms(terms);
    }
    let base = gem_table(d, "BaseItemTypes");
    var paths:        u8[][>..]        = [];
    var descriptions: const u8[:][>..] = [];
    var numbered:     const u8[:][>..] = [];
    var used = dictionary<const u8[:], bool> {};
    fn need(path: u8[:], optional: bool) {
        if used.contains(path) { return; }
        let saved = paths.push(str(path))[..];
        used.insert(saved, true);
        if optional { numbered.push(saved); } else { descriptions.push(saved); }
    }
    var cleric = false;
    var commands: i64[>..] = [];
    fn skill(effect: i64) {
        if is_command(s, effect) && !contains(commands, effect) { commands.push(effect); }
        let path = skill_path(s, effect);
        need(path, false);
        if ends_with(path, "/statset_0.csd") {
            let extra, ok = gem_list(s.effects, effect, "AdditionalStatSets");
            for i in extra.count { need(str(path[..path.len - 5], i + 1, ".csd"), true); }
        }
    }
    for pick in choices {
        gem_paths(paths, base, pick.base);
        if pick.effect < 0 { continue; }
        if gem_text(s.effects, pick.effect, "Id") == "SummonSkeletalClericsPlayer" { cleric = true; }
        skill(pick.effect);
        let more, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects");
        for j in more.count { if !more.missing(j) { skill(more.integer(j)); } }
    }
    if !plan.resolve_commands(s, commands[..], cleric, err) { return false; }
    for action in s.index.cleric { skill(action); }
    for effect in commands {
        let target = command_target(s, effect);
        if target >= 0 { skill(target); }
    }
    gem_parents(paths);
    need("Data/StatDescriptions/gem_stat_descriptions.csd", true);
    need("Data/StatDescriptions/meta_gem_stat_descriptions.csd", true);
    for name in ["stat", "skill_stat", "active_skill_gem_stat"] { paths.push(str("Data/StatDescriptions/", name, "_descriptions.csd")); }
    if !storage::index_data(d.root, paths[..], files) { err.append("Cannot read gem index."); return false; }
    for path in descriptions { if read_stat_file(book, d.root, path, d.lang, files, err) < 0 { return false; } }
    for path in numbered {
        if read_stat_file(book, d.root, path, d.lang, files, err, true) < 0 && err.len > 0 { return false; }
    }
    return true;
}
