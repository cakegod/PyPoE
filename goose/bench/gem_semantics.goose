import .skill_facts;
// Audit actual numbered drafts, not the renderer’s intermediate representation.
import patch_report from "../patch_report";
import gems from "../gems";
import game from "../game";
import profiling from "../profiling";
import storage from "../storage";
import source from "../source";
import std;
import os;

root struct Checks {
    levels:        i64         = 0, primary: i64 = 0, secondary: i64 = 0, quality: i64 = 0, independent: i64 = 0,
    missing:       i64         = 0, alternate: i64 = 0, skipped: i64 = 0, drafts: i64 = 0,
    gate:          const u8[:] = "AscendancyMercenary3Notable4",
    record_groups: bool        = false,
    groups:        u8[>..]     = [],
    edges:         u8[>..]     = [],
}

fn audit_gem(c: Checks&, s: SkillData&, pick: GemChoice, book: game::Descriptions&, links: game::Links&, id: u8[:], fields: profiling::DraftFields&) {
    var err: u8[>..] = []; var levels = GemLevels {};
    if !levels.join(s, pick, err) || levels.visible == 0 { abort(id); }
    let body = fields.values.get("stat_text"); let bonus = fields.values.get("quality_type1_stat_text");
    let summary = if body { body[..] } else { "" };
    let quality = if bonus { bonus[..] } else { "" };
    let alt = fields.values.get("advanced_thaumaturgy_stat_text");
    var standard: u8[][>..] = []; var alternate: u8[][>..] = [];
    var quality_hits = 0;
    fn lines(file: i64, ranges: game::Stat[:], local: i64, effect: i64, owner: i64, kind: u8[:], ordinal: i64 = 0, group_id: i64 = -1) {
        if file < 0 { c.skipped++; return; }
        let q = kind == "quality" || kind == "alternate";
        var seen: i64[>..] = [];
        for stat in ranges[..local] {
            var hits: i64[>..] = [];
            if ordinal > 0 { hits.push(group_id); } else { book.lookup_groups(file, game::stat_alias(stat.id), q, hits); }
            for hit in hits {
                if contains(seen, hit) { continue; }
                seen.push(hit);
                let group = book.groups[hit];
                var low: i64[>..] = []; var high: i64[>..] = [];
                let mask = if q { 0xffffffffffffffff as u64 } else { 0 as u64 };
                let rule, missing = game::select_rule(group, ranges, q, low, high, mask);
                if rule.bounds.len == 0 || rule.template.len == 0 || (missing != 0 && kind != "alternate") { c.skipped++; continue; }
                var expected: u8[>..] = [];
                let independent = if low.len == 1 { profiling::oracle(expected, rule.template, rule.modifiers, low[0], high[0], q, kind == "quality") }
                    else { !q && rule.modifiers.len == 0 && profiling::damage_range(expected, rule.template, low, high) };
                if !independent {
                    let rendered, ok = game::render_stat(rule.template, rule.modifiers, low, high, false, 0, true, [], mask, kind == "quality");
                    if !ok || rendered.len == 0 { c.skipped++; continue; }
                    expected.append(rendered);
                }
                let prefix = "[DNT-UNUSED] ";
                let strip = starts_with(expected, prefix) && gem_text(s.effects, effect, "Id") == "SupportManaFlareTwoPlayer";
                if ordinal > 0 {
                    let line = links.keywords(expected, false, true);
                    var visible: u8[>..] = []; format_replaced(visible, line, "\n", "<br>");
                    let actual = fields.values.get(str("level", ordinal, "_stat_text"));
                    c.levels++; if independent { c.independent++; }
                    if actual && profiling::has_description_line(actual, visible) { continue; }
                    c.missing++;
                    print("gem_line_gap\t", id, "\tlevel", ordinal, "\t", effect, "\t", owner, "\t", group.ids[0], "\t", if independent { "integer" } else { "shared" }, "\t", visible);
                    continue;
                }
                let line = links.keywords(expected[if strip { prefix.len } else { 0 }..], false);
                if !q && c.record_groups {
                    let rendered = profiling::visible_quality(line);
                    for part in split(rendered, "<br>") {
                        let text = trim(part);
                        if text.len == 0 || find(text, "\n") >= 0 || find(text, "\t") >= 0 { continue; }
                        format(c.groups, id, "\t", text, "\t", effect, "/", owner, ":");
                        for name in group.ids { format(c.groups, " ", name); }
                        c.groups.push('\n');
                    }
                }
                if q {
                    quality_hits++;
                    var duplicate = false;
                    if kind == "alternate" {
                        for other in alternate { if other == line { duplicate = true; break; } }
                        if duplicate { continue; }
                        alternate.push(str(line)); c.quality++;
                        if independent { c.independent++; }
                        if !alt || !profiling::has_description_line(alt, line) {
                            c.missing++;
                            print("gem_line_gap\t", id, "\tadvanced_thaumaturgy_stat_text\t", effect, "\t", owner, "\t", stat.id, "\t", if independent { "integer" } else { "shared" }, "\t", line);
                        }
                        continue;
                    }
                    for other in standard { if other == line { duplicate = true; break; } }
                    if duplicate { continue; }
                }
                if independent { c.independent++; }
                if q { standard.push(str(line)); c.quality++; }
                else if kind == "primary" { c.primary++; } else { c.secondary++; }
                if profiling::has_description_line(if q { quality } else { summary }, line) { continue; }
                c.missing++;
                print("gem_line_gap\t", id, "\t", kind, "\t", effect, "\t", owner, "\t", stat.id, "\t", if independent { "integer" } else { "shared" }, "\t", line);
            }
        }
    }
    {
        var all_levels = SkillSamples {}; var evidence = StatEvidence {};
        if !sample_stats(s, levels, all_levels, evidence, err) { abort(err); }
        var groups = SkillGroups {};
        let file = skill_file(s, pick.effect, book);
        skill_groups(book, file, all_levels.rows, groups);
        for group in groups.items {
            if group.entry < 0 || !group.changing { continue; }
            for i in levels.visible {
                let row = all_levels.rows[i];
                if !(any(group.ids) { skill_value(row, it) != 0 }) { continue; }
                lines(file, row, 1, pick.effect, levels.stat_set, "level", i + 1, group.entry);
            }
        }
    }
    var keys: i64[>..] = [];
    for i in 0..levels.visible {
        keys.push(gem_int(s.rows, levels.primary.get(levels.gem_level(i)), "GemLevel"));
    }
    var visited: i64[>..] = [];
    fn trace(effect: i64, kind: u8[:]) {
        if effect < 0 || contains(visited, effect) { return; }
        visited.push(effect);
        let owner = gem_ref(s.effects, effect, "StatSet"); if owner < 0 { return; }
        let active = gem_ref(s.effects, effect, "ActiveSkill") >= 0;
        let meta = book.source("Data/StatDescriptions/meta_gem_stat_descriptions.csd");
        var file = skill_file(s, effect, book);
        if kind == "granted" {
            if !active { file = skill_file(s, pick.effect, book); }
            if gem_int(s.effects, effect, "IsSupport") != 0 && gem_int(s.skills, pick.gem, "GemType") == 2 { file = meta; }
        }
        let sets, valid = gem_list(s.effects, effect, "AdditionalStatSets"); if !valid { abort(id); }
        var parent = GemAxis {}; var evidence = StatEvidence {};
        if !parent.collect(s.index.levels, s.rows, owner, "GemLevel", err) { abort(err); }
        var selected: i64[>..] = [];
        if levels.support && gem_int(s.effects, effect, "IsSupport") == 0 && gem_ref(s.effects, effect, "ActiveSkill") >= 0 {
            for i in min(20, parent.consecutive()) { selected.push(i + 1); }
        }
        if selected.len <= 1 { selected.clear(); selected.append(keys); }
        for i in sets.count + 1 {
            if i > 0 && sets.missing(i - 1) { continue; }
            let set = if i == 0 { owner } else { sets.integer(i - 1) };
            if i > 0 && hidden_set(s, set) { continue; }
            var axis = GemAxis {};
            if !axis.collect(s.index.levels, s.rows, set, "GemLevel", err) { abort(err); }
            var rows: i64[>..] = []; var parents: i64[>..] = [];
            if kind == "command" {
                let start = if axis.get(keys[0]) >= 0 { keys[0] } else { 1 };
                for n in start..21 {
                    if axis.get(n) < 0 { continue; }
                    rows.push(axis.get(n)); parents.push(parent.get(n));
                }
            } else {
                for n in selected { rows.push(axis.get(n)); parents.push(parent.get(n)); }
            }
            if rows.len == 0 || hidden_set(s, set) { continue; }
            var samples = SkillSamples {}; var inherited = SkillSamples {};
            if !sample_rows(s, set, rows, samples, err, evidence, rows.len) { abort(err); }
            if i > 0 && !sample_rows(s, owner, parents, inherited, err, evidence, rows.len) { abort(err); }
            var ranges: game::Stat[>..] = [];
            let local = section_ranges(samples.rows, inherited.rows, samples.ignored, ranges);
            let local_file = if i == 0 || !active { file } else { skill_file(s, effect, book, i) };
            lines(local_file, ranges, local, effect, set, if i == 0 { kind } else { "child" });
        }
        s.index.qualities.rows(effect) { row =>
            for key, i in ["Stats", "AltStats"] {
                let ids, ok = gem_list(s.quality, row, key);
                let values, valid = gem_list(s.quality, row, if i == 0 { "StatsValuesPermille" } else { "AltStatValuesPermille" });
                var stats: game::Stat[>..] = [];
                if !ok || !valid || quality_pairs(ids, values, s.index.stats, stats).len != 0 { abort(id); }
                if stats.len == 0 { continue; }
                if i == 1 {
                    let targets, good = gem_list(s.quality, row, "AltApplyToStatSets");
                    if !good { abort(id); }
                    var extra: i64[>..] = [];
                    for j in sets.count { extra.push(if sets.missing(j) { -1 } else { sets.integer(j) }); }
                    for j in max(1, targets.count) {
                        var set = -1;
                        if targets.count > 0 {
                            set = profiling::quality_target(targets.integer(j), owner, extra);
                            if targets.missing(j) || set < 0 || set >= s.sets.count {
                                c.missing++;
                                print("gem_line_gap\t", id, "\tAltApplyToStatSets\t", effect, "\t", set, "\t", stats[0].id, "\treference\tvalid target for slot ", j);
                                continue;
                            }
                        }
                        for stat in stats {
                            format(c.edges, c.gate, "\t", profiling::THAUMATURGY_STAT, "\t", id, "\t", effect, "\t", row, "\t", set, "\t", stat.id, "\t", stat.high, "\n");
                        }
                    }
                }
                let qfile = if !active && kind != "primary" { meta } else { skill_file(s, effect, book) };
                let label = if i == 0 { "quality" } else { "alternate" };
                let before = quality_hits;
                lines(qfile, stats, stats.len, effect, owner, label);
                if active {
                    for j in sets.count {
                        if sets.missing(j) || hidden_set(s, sets.integer(j)) { continue; }
                        let local = skill_file(s, effect, book, j + 1);
                        if local != qfile { lines(local, stats, stats.len, effect, sets.integer(j), label); }
                    }
                    if quality_hits == before {
                        lines(book.source("Data/StatDescriptions/gem_stat_descriptions.csd"), stats, stats.len, effect, owner, label);
                    }
                }
            }
        };
    }
    trace(pick.effect, "primary"); trace(command_target(s, pick.effect), "command");
    let extra, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects"); if !ok { abort(id); }
    for i in extra.count {
        if extra.missing(i) { continue; }
        let effect = extra.integer(i); trace(effect, "granted"); trace(command_target(s, effect), "command");
    }
    if gem_text(s.effects, pick.effect, "Id") == "SummonSkeletalClericsPlayer" {
        for effect in s.index.cleric { trace(effect, "command"); }
    }
    var reported = false;
    for line in alternate {
        if !profiling::has_description_line(quality, line) { continue; }
        var shared = false;
        for other in standard { if other == line { shared = true; break; } }
        if !shared {
            if !reported { c.alternate++; reported = true; }
            print("gem_alt_line\t", id, "\t", line);
        }
    }
}

// Keep compact text indexes after releasing large DATs; references use
// dense client row IDs, never a repeated decoded-name scan.
fn entity_labels(table: game::Table&, field: u8[:], labels: const u8[:][>..]&, store: u8[>..]&) {
    let col = table.column(field);
    for row in table.count {
        let value, ok = table.text(row, col);
        let at = store.len;
        if ok { store.append(value); }
        labels.push(store[at..]);
    }
}
fn entity_integer(table: game::Table&, row: i64, column: game::Column) -> i64 {
    let cell = table.cells(row, column);
    return if cell.count == 0 || cell.missing(0) { 0 } else { cell.integer(0) };
}

// A monster using a skill is not evidence that a player can acquire it.
// Keep monster links separate from the acquisition route classifier.
fn entity_sources(facts: profiling::Facts&, root_path: u8[:], patch: u8[:], prefix: u8[:], index: storage::Index&, effects: game::Table&, base: game::Table&, sources: u8[>..]&) {
    fn load(name: u8[:]) -> u8[>..] {
        var data = str("");
        if !storage::load(root_path, str("Data/Balance/", name, ".datc64"), index, data) { abort(name); }
        return data;
    }
    var effect_names: const u8[:][>..] = []; var effect_store = str("");
    entity_labels(effects, "Id", effect_names, effect_store);
    let cast_column = effects.column("CastTime");
    for skill, row in effect_names {
        if skill.len > 0 { facts.note("Skill", skill, "cast_ms", str(entity_integer(effects, row, cast_column))); }
    }
    var modifier_names: const u8[:][>..] = []; var modifier_store = str("");
    {
        let mods_raw = load("Mods"); let mods_schema = game::schema(2, patch, "Mods");
        let mods = game::open_dat(mods_raw, mods_schema, 8);
        if mods.width == 0 { abort("Mods"); }
        entity_labels(mods, "Id", modifier_names, modifier_store);
    }
    let raw = load("MonsterVarieties"); let cols = game::schema(2, patch, "MonsterVarieties");
    let monsters = game::open_dat(raw, cols, 8);
    if monsters.width == 0 { abort("MonsterVarieties"); }
    var encounters = profiling::MonsterAreas {};
    encounters.start(monsters.count);
    var monster_ids: const u8[:][>..] = []; var monster_names: const u8[:][>..] = []; var monster_store = str("");
    entity_labels(monsters, "Id", monster_ids, monster_store);
    entity_labels(monsters, "Name", monster_names, monster_store);
    let granted = monsters.column("GrantedEffects");
    let mod_fields = ["Mods", "Mods2", "Special_Mods", "Part1_Mods", "Part2_Mods", "Endgame_Mods"];
    let scalar_fields = ["LifeMultiplier", "DamageMultiplier", "AttackSpeed", "MovementSpeed"];
    var mod_columns: game::Column[>..] = []; var scalar_columns: game::Column[>..] = [];
    for field in mod_fields { mod_columns.push(monsters.column(field)); }
    for field in scalar_fields { scalar_columns.push(monsters.column(field)); }
    var edges = str("skill\tmonster_id\tname\n");
    {
        var relevant = dictionary<const u8[:], bool> {};
        for line in split(sources, '\n') {
            let skill, rest, found = split_once(line, '\t');
            if found && skill.len > 0 { relevant.insert(skill, true); }
        }
        for row in monsters.count {
            let ids, ok = monsters.list(row, granted); if !ok { abort("MonsterVarieties.GrantedEffects"); }
            let id = monster_ids[row]; let name = monster_names[row];
            facts.note("Monster", id, "name", name);
            for field, i in scalar_fields { facts.note("Monster", id, field, str(entity_integer(monsters, row, scalar_columns[i]))); }
            for field, j in mod_fields {
                let refs, valid = monsters.list(row, mod_columns[j]); if !valid { abort(field); }
                for i in refs.count {
                    if refs.missing(i) { continue; }
                    let m = refs.integer(i); if m < 0 || m >= modifier_names.len { abort(field); }
                    facts.fact_link("Monster", id, field, "Modifier", modifier_names[m]);
                }
            }
            for i in ids.count {
                if ids.missing(i) { continue; }
                let target = ids.integer(i); if target < 0 || target >= effects.count { abort(id); }
                let skill = effect_names[target];
                facts.fact_link("Monster", id, "uses", "Skill", skill);
                if relevant.contains(skill) { format(sources, skill, "\tmonster use\t", id, "\t", name, "\n"); }
                format(edges, skill, "\t", id, "\t", name, "\n");
            }
        }
    }
    var locations = str("monster_id\trelation\ttarget_id\tsource\n");
    fn link(row: i64, kind: u8[:], target: u8[:], source: u8[:]) {
        if row < 0 || row >= monsters.count || !profiling::monster_link(locations, monster_ids[row], kind, target, source) { abort(source); }
    }
    let areas_raw = load("WorldAreas"); let areas_schema = game::schema(2, patch, "WorldAreas");
    let areas = game::open_dat(areas_raw, areas_schema, 8);
    if areas.width == 0 { abort("WorldAreas"); }
    var area_ids: const u8[:][>..] = []; var area_names: const u8[:][>..] = []; var area_store = str("");
    entity_labels(areas, "Id", area_ids, area_store);
    entity_labels(areas, "Name", area_names, area_store);
    fn encounter(monster: i64, kind: u8[:], area: i64, via: u8[:]) {
        let id = area_ids[area];
        link(monster, kind, id, via);
        if id != "NULL" {
            encounters.record(monster, area, kind);
            facts.fact_link("Area", id, kind, "Monster", monster_ids[monster]);
        }
    }
    for row in areas.count { facts.note("Area", area_ids[row], "name", area_names[row]); }
    for key in ["Bosses_MonsterVarietiesKeys", "Monsters_MonsterVarietiesKeys"] {
        let col = areas.column(key);
        for row in areas.count {
            let refs, ok = areas.list(row, col); if !ok { abort(key); }
            if refs.count == 0 { continue; }
            for i in refs.count {
                if !refs.missing(i) { encounter(refs.integer(i), if starts_with(key, "Bosses") { "boss" } else { "monster" }, row, key); }
            }
        }
    }
    // WorldAreas2 references tags, not areas. Only expand explicit area IDs.
    {
        let packs_raw = load("MonsterPacks"); let packs_schema = game::schema(2, patch, "MonsterPacks");
        let packs = game::open_dat(packs_raw, packs_schema, 8);
        let entries_raw = load("MonsterPackEntries"); let entries_schema = game::schema(2, patch, "MonsterPackEntries");
        let entries = game::open_dat(entries_raw, entries_schema, 8);
        if packs.width == 0 || entries.width == 0 { abort("MonsterPackEntries"); }
        let pack_areas = packs.column("WorldAreas");
        fn pack_link(pack: i64, monster: i64, kind: u8[:]) {
            if pack < 0 || pack >= packs.count { abort("MonsterPackEntries.MonsterPacksKey"); }
            let refs, ok = packs.list(pack, pack_areas); if !ok { abort("MonsterPacks.WorldAreas"); }
            if refs.count == 0 { return; }
            let id = gem_text(packs, pack, "Id");
            for i in refs.count {
                if refs.missing(i) { continue; }
                let row = refs.integer(i); if row < 0 || row >= areas.count { abort(id); }
                encounter(monster, kind, row, id);
            }
        }
        for row in entries.count {
            let monster = gem_ref(entries, row, "MonsterVarietiesKey"); let pack = gem_ref(entries, row, "MonsterPacksKey");
            if monster >= 0 && pack >= 0 && gem_int(entries, row, "Weight") > 0 { pack_link(pack, monster, "weighted pack"); }
        }
        for key in ["BossMonsters", "AdditionalMonsters"] {
            let col = packs.column(key);
            for pack in packs.count {
                let refs, ok = packs.list(pack, col); if !ok { abort(key); }
                for i in refs.count { if !refs.missing(i) { pack_link(pack, refs.integer(i), key); } }
            }
        }
    }
    {
        let overrides_raw = load("SpectreOverrides"); let overrides_schema = game::schema(2, patch, "SpectreOverrides");
        let overrides = game::open_dat(overrides_raw, overrides_schema, 8);
        if overrides.width == 0 { abort("SpectreOverrides"); }
        var pairs = str("encountered\tspectre\tarea_refs\tencountered_skills_ms\tspectre_skills_ms\tskill_comparison\tchanged_columns\n");
        fn refs(row: i64, column: u8[:]) -> u8[>..] {
            let cells, ok = gem_list(monsters, row, column); if !ok { abort(column); }
            var out = str("");
            for i in cells.count {
                if cells.missing(i) { continue; }
                let ref_id = cells.integer(i);
                if out.len > 0 { out.push(','); }
                if column == "GrantedEffects" {
                    if ref_id < 0 || ref_id >= effects.count { abort(column); }
                    format(out, effect_names[ref_id], "@", entity_integer(effects, ref_id, cast_column));
                } else { format(out, ref_id); }
            }
            return out;
        }
        var details = str("monster_id\tmonster_name\tspectre_id\tspectre_name\tarea_references\tremoved_skills_ms\tadded_skills_ms\tchanged_columns\n");
        var html = str("<!doctype html><meta charset=utf-8><title>Spectre substitutions</title><style>body{max-width:85rem;margin:2em auto;padding:0 1em;color:#18323c;font:16px/1.5 system-ui}summary{cursor:pointer;color:#064775;font-weight:bold}details{border-bottom:1px solid #ccc;padding:.6em;overflow-wrap:anywhere}code{display:block;color:#465c66;white-space:pre-wrap}b{color:#953d1f}body:has(#names:checked) details:not(.renamed),body:has(#skills:checked) details:not(.changed){display:none}label{display:block;padding:1em;background:#edf5f5}</style><h1>Spectre substitutions · ", patch, "</h1><p>Encountered monster → Spectre record. Areas include developer references, not guaranteed spawns. A substitution does not establish binding eligibility or AI behaviour. Skill IDs show raw cast time in milliseconds after @. Modifier numbers are local to this patch.</p><label><input id=skills type=checkbox checked> Only show changed skill lists (ignoring order)</label><label><input id=names type=checkbox> Only show different monster names</label>");
        fn show(label: u8[:], value: u8[:]) {
            if value.len == 0 { return; }
            format(html, "<b>", label, "</b><code>"); patch_report::escape(html, value); html.append("</code>");
        }
        var last_report: i64[>..] = []; last_report.resize(areas.count, -1);
        for row in overrides.count {
            let source = gem_ref(overrides, row, "Monster"); let target = gem_ref(overrides, row, "Spectre");
            if source < 0 || target < 0 { continue; }
            if target >= monsters.count { abort("SpectreOverrides.Spectre"); }
            link(source, "spectre override", monster_ids[target], "SpectreOverrides");
            let a = monster_ids[source]; let b = monster_ids[target];
            facts.fact_link("Monster", a, "spectre", "Monster", b);
            let before = refs(source, "GrantedEffects"); let after = refs(target, "GrantedEffects");
            var changes = str("");
            let comparison = profiling::spectre_skills(before, after);
            if comparison == "Changed" { changes.append("GrantedEffects; "); }
            for field, i in scalar_fields {
                profiling::spectre_diff(changes, field, str(entity_integer(monsters, source, scalar_columns[i])), str(entity_integer(monsters, target, scalar_columns[i])));
            }
            for field in ["Mods", "Mods2", "Special_Mods", "Part1_Mods", "Part2_Mods", "Endgame_Mods"] {
                profiling::spectre_diff(changes, field, refs(source, field), refs(target, field));
            }
            format(pairs, a, "\t", b, "\t");
            var names = str("");
            encounters.each_area(source, row, last_report) { area, kind, first =>
                let id = area_ids[area];
                format(pairs, id, " (", kind, "); ");
                if first { format(names, area_names[area], " [", id, "]; "); }
            };
            let left = monster_names[source]; let right = monster_names[target];
            var removed = str(""); var added = str("");
            if comparison == "Changed" {
                profiling::extra_skills(removed, before, after); profiling::extra_skills(added, after, before);
            }
            for value in [left[..], right[..], names[..]] { if contains(value, '\t') || contains(value, '\n') || contains(value, '\r') { abort(a); } }
            format(details, a, "\t", left, "\t", b, "\t", right, "\t", names, "\t", removed, "\t", added, "\t", changes, "\n");
            format(html, "<details class='", if comparison == "Changed" { "changed" } else { "" }, if left != right { " renamed" } else { "" }, "'>");
            html.append("<summary>"); patch_report::escape(html, left); html.append(" → "); patch_report::escape(html, right);
            format(html, " · ", comparison, "</summary>");
            show("Encountered", a); show("Spectre", b); show("Area references", names);
            show("Only on encountered record", removed); show("Only on Spectre record", added);
            show("Encountered skills", before); show("Spectre skills", after); show("Raw differences", changes);
            html.append("</details>\n");
            format(pairs, "\t", before, "\t", after, "\t", comparison, "\t", changes, "\n");
        }
        if !write_file(str(prefix, ".spectres.html"), html) || !write_file(str(prefix, ".spectre-changes.tsv"), details) { abort(prefix); }
        if !write_file(str(prefix, ".spectres.tsv"), pairs) { abort(prefix); }
        if !write_file(str(prefix, ".locations.tsv"), locations) { abort(prefix); }
    }
    let w = load("Words"); let wc = game::schema(2, patch, "Words"); let words = game::open_dat(w, wc, 8);
    let u = load("UniqueStashLayout"); let uc = game::schema(2, patch, "UniqueStashLayout"); let layout = game::open_dat(u, uc, 8);
    if words.width == 0 || layout.width == 0 { abort("UniqueStashLayout.WordsKey"); }
    // Named client examples can establish a base type, not explicit unique modifiers.
    let popup_raw = load("KeywordPopupItemReference"); let popup_schema = game::schema(2, patch, "KeywordPopupItemReference");
    let popups = game::open_dat(popup_raw, popup_schema, 8);
    if popups.width == 0 { abort("KeywordPopupItemReference"); }
    var refs = str("unique_name\tbase_id\tpopup_id\n");
    for row in popups.count {
        let word = gem_ref(popups, row, "UniqueName"); let item = gem_ref(popups, row, "BaseItemType");
        if word < 0 || item < 0 { continue; }
        if word >= words.count || item >= base.count { abort("KeywordPopupItemReference"); }
        format(refs, gem_text(words, word, "Text"), "\t", gem_text(base, item, "Id"), "\t", gem_text(popups, row, "Id"), "\n");
    }
    if !write_file(str(prefix, ".named.tsv"), refs) { abort(prefix); }
    var names = str("");
    for row in layout.count {
        let ref = gem_ref(layout, row, "WordsKey"); if ref < 0 { continue; }
        if ref >= words.count { abort("UniqueStashLayout.WordsKey"); }
        let name = gem_text(words, ref, "Text"); if name.len > 0 { format(names, name, "\n"); }
    }
    if !write_file(str(prefix, ".monsters.tsv"), edges) || !write_file(str(prefix, ".uniques.txt"), names) { abort(prefix); }
}

fn main() {
    let a = args(); if (a.len < 4 || a.len > 8 || (a.len == 8 && a[4] != "--sources" && a[4] != "--entities")) || !source::valid_patch(a[1]) { abort("expected PATCH ROOT NUMBERED_GEMS [RAW_WIKI OUTPUT_PREFIX] [NUMBERED_PASSIVES] or (--sources|--entities) PASSIVES MODS ITEMS"); }
    let build = source::client_build(a[2], a[1]); if build.failed { abort(build.text); }
    var text: u8[>..] = []; var drafts = profiling::ItemDrafts {};
    if !read_file(a[3], text) || !drafts.index_items(text, "gem") { abort(a[3]); }
    var tables = storage::Index {}; var plan = GemTablePlan { tables };
    var d = GemData { a[2], a[1], "English" }; var err: u8[>..] = [];
    var choices: GemChoice[>..] = []; var skipped = 0;
    if !plan.gem_catalogue(d, err) || !select_gems(d, "", "", choices, skipped, err) { abort(err); }
    var index = SkillIndex {}; var cache = storage::BlockCache { root: d.root };
    var files = storage::Index { cache: cache }; var book = game::Descriptions {}; var links = game::Links {};
    let resources = GemResources { index, files, book, links };
    if !plan.prepare_gems(d, choices, resources, err) { abort(err); }
    let s = skill_data(d, index); let base = gem_table(d, "BaseItemTypes"); var c = Checks {};
    let verified = a.len == 5 || a.len >= 7;
    let expand = a.len == 8;
    let entities = expand && a[4] == "--entities"; var facts = profiling::Facts {};
    c.record_groups = expand;
    var rewards = dictionary<const u8[:], bool> {};
    var graph = profiling::SkillSources {}; var mod = str(""); var item = str("");
    if expand {
        if !read_file(a[6], mod) || !read_file(a[7], item) || !graph.read_sources(mod, item) { abort("Invalid item or modifier stream"); }
        let path = "Data/Balance/Expedition2Recipes.datc64";
        var index = storage::Index {}; var raw = str("");
        if !storage::index_data(a[2], [path, "Data/Balance/Mods.datc64", "Data/Balance/MonsterVarieties.datc64", "Data/Balance/Words.datc64", "Data/Balance/UniqueStashLayout.datc64", "Data/Balance/WorldAreas.datc64", "Data/Balance/MonsterPacks.datc64", "Data/Balance/MonsterPackEntries.datc64", "Data/Balance/SpectreOverrides.datc64", "Data/Balance/KeywordPopupItemReference.datc64", "Data/Balance/SkillGemSupports.datc64"], index) || !storage::load(a[2], path, index, raw) { abort(path); }
        let cols = game::schema(2, a[1], "Expedition2Recipes");
        let recipes = game::open_dat(raw, cols, 8); if recipes.width == 0 { abort(path); }
        for row in recipes.count {
            let reward = gem_ref(recipes, row, "Reward"); if reward < 0 { continue; }
            if reward >= base.count { abort(path); }
            let item_id = gem_text(base, reward, "Id");
            if !starts_with(item_id, "Metadata/Items/Gem") { continue; }
            let recipe = gem_text(recipes, row, "Id");
            let disabled = gem_ref(recipes, row, "DisabledText") >= 0;
            let offset = graph.keys.len; graph.keys.append(item_id);
            if !disabled { rewards.insert(graph.keys[offset..], true); }
            format(graph.edges, "\t", if disabled { "recipe with disabled text" } else { "recipe" }, "\t", recipe, "\t", item_id, "\n");
        }
        for pick in choices {
            if pick.gem < 0 { continue; }
            let id = str(gem_text(base, pick.base, "Id"), "#", gem_text(s.variants, pick.variant, "Id"));
            if !drafts.pages.contains(id) { continue; }
            fn link(effect: i64, kind: u8[:]) {
                if effect < 0 || effect == pick.effect { return; }
                let target = gem_text(s.effects, effect, "Id");
                if a[4] == "--entities" && kind == "minion command" {
                    graph.related_skill(id, target, kind, gem_int(s.effects, pick.effect, "CastTime"), gem_int(s.effects, effect, "CastTime"));
                } else { graph.related_skill(id, target, kind); }
            }
            link(command_target(s, pick.effect), "minion command");
            let extra, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects"); if !ok { abort(id); }
            for i in extra.count {
                if extra.missing(i) { continue; }
                let effect = extra.integer(i); link(effect, "additional effect"); link(command_target(s, effect), "minion command");
            }
            if gem_text(s.effects, pick.effect, "Id") == "SummonSkeletalClericsPlayer" {
                for effect in s.index.cleric { link(effect, "minion command"); }
            }
        }
        if entities {
            skill_facts(facts, s);
            var data = str(""); if !storage::load(a[2], "Data/Balance/SkillGemSupports.datc64", index, data) { abort("SkillGemSupports"); }
            let layout = game::schema(2, a[1], "SkillGemSupports"); let table = game::open_dat(data, layout, 8);
            client_supports(s.skills, base, table, a[1], a[3]);
        }
        if a[4] == "--entities" { entity_sources(facts, a[2], a[1], a[3], index, s.effects, base, graph.edges); }
        else if file_exists(str(a[3], ".uniques.txt")) && !write_file(str(a[3], ".uniques.txt"), "") { abort(a[3]); }
        if !write_file(str(a[3], ".sources.tsv"), graph.edges) || !write_file(str(a[3], ".items.wiki"), graph.table) { abort(a[3]); }
    }
    var passive = str(""); var evidence = profiling::PassiveEvidence {};
    var routes = str("name\tgem\tskill\troute\ttier\tcrafting_types\treason\tthaumaturgy\n");
    if verified {
        let path = a[if expand { 5 } else { a.len - 1 }];
        if !read_file(path, passive) || !evidence.collect_passives(passive) { abort("Invalid passive export or absent/ambiguous Advanced Thaumaturgy gate"); }
        c.gate = evidence.gate[..];
    }
    var rows: profiling::QualityRow[>..] = [];
    if entities {
        for kind, i in ["Modifier", "Passive"] {
            let valid = profiling::each_record(if i == 0 { mod[..] } else { passive[..] }, if i == 0 { "mod" } else { "passive" }) { key, record, values =>
                facts.attributes(kind, key, values); true
            };
            if !valid { abort(kind); }
        }
        for line in split(graph.edges, '\n') {
            let parts = split(line, '\t'); if parts.len != 4 { continue; }
            if parts[1] == "item" { facts.fact_link("Item", parts[2], "implicit", "Modifier", parts[3]); }
            if parts[1] == "recipe" { facts.fact_link("Recipe", parts[2], "reward", "Item", parts[3]); }
            if parts[1] == "additional effect" || parts[1] == "minion command" { facts.fact_link("Gem", parts[2], parts[1], "Skill", parts[0]); }
        }
    }
    c.edges.append("passive_id\tgate_stat\tgem\teffect_row\tquality_row\tstat_set_row\tstat_id\tpermille\n");
    print("semantic_build\t", a[1]);
    for pick in choices {
        if pick.gem < 0 { continue; }
        let id = str(gem_text(base, pick.base, "Id"), "#", gem_text(s.variants, pick.variant, "Id"));
        let page = drafts.pages.get(id); guard page else { continue; }
        var f = profiling::DraftFields {}; if !f.parse_fields(page) || !f.values.contains("level1") { abort(id); }
        c.drafts++; c.audit_gem(s, pick, book, links, id, f);
        if verified {
            let skill = gem_text(s.effects, pick.effect, "Id");
            let active = gem_ref(s.effects, pick.effect, "ActiveSkill");
            let description = if active >= 0 { gem_text(s.active, active, "Description") } else { gem_text(s.variants, pick.variant, "SupportText") };
            let tier = gem_int(s.skills, pick.gem, "CraftingLevel");
            let types, valid = gem_list(s.skills, pick.gem, "CraftingTypes"); if !valid { abort(id); }
            let reason = internal_gem(skill, description);
            let direct = profiling::availability(reason.len > 0, tier, types.count, evidence.grants.contains(skill));
            let route = if direct != "unresolved" { direct } else if rewards.contains(gem_text(base, pick.base, "Id")) { "expedition recipe" } else { graph.source_kind(skill) };
            let name = f.values.get("name"); guard name else { abort(id); }
            if entities {
                facts.note("Gem", id, "name", name); facts.fact_link("Gem", id, "primary", "Skill", skill);
                let tags = gem_table(s.client, "GemTags"); let keys = refs_at(s.variants, pick.variant, "GemTags");
                for i in keys.count {
                    if !keys.missing(i) { facts.fact_link("Gem", id, "tag", "GemTag", gem_text(tags, keys.integer(i), "Id")); }
                }
                facts.fact_link("Item", gem_text(base, pick.base, "Id"), "variant", "Gem", id);
                if f.values.contains("advanced_thaumaturgy_stat_text") { facts.fact_link("Gem", id, "quality passive", "Passive", c.gate); }
                for key in ["stat_text", "quality_type1_stat_text", "advanced_thaumaturgy_stat_text"] {
                    let text = f.values.get(key); if text { facts.note("Gem", id, key, text); }
                }
            }
            format(routes, name[..], "\t", id, "\t", skill, "\t", route, "\t", tier, "\t", types.count, "\t", reason, "\t", f.values.contains("advanced_thaumaturgy_stat_text"), "\n");
        }
        if a.len >= 6 && !expand {
            let bonus = f.values.get("advanced_thaumaturgy_stat_text");
            let name = f.values.get("name");
            let skill = f.values.get("skill_id");
            if bonus && name { rows.push(profiling::QualityRow { name[..], bonus[..], if skill { skill[..] } else { "" } }); }
        }
    }
    if c.drafts == 0 { abort("no skill drafts"); }
    if entities {
        for row in split(c.groups, '\n') {
            let fields = split(row, '\t'); if fields.len != 3 { continue; }
            let ref_id, ids, ok = split_once(fields[2], ':'); if !ok { abort(row); }
            for stat in words(ids) { facts.fact_link("Gem", fields[0], "description", "Stat", stat); }
        }
        if !write_file(str(a[3], ".facts.tsv"), facts.rows) { abort(a[3]); }
    }
    if expand && !write_file(str(a[3], ".groups.tsv"), c.groups) { abort(a[3]); }
    if verified {
        let prefix = if a.len == 7 { a[5] } else { a[3] };
        if !write_file(str(prefix, ".routes.tsv"), routes) || !write_file(str(prefix, ".grants.wiki"), evidence.table) { abort(prefix); }
    }
    if a.len >= 6 && !expand {
        var wiki = str(""); var table = str(""); var diff = str("");
        if !read_file(a[4], wiki) || !profiling::quality_table(rows, wiki, table, diff) { abort("Invalid effects table or conflicting gem names"); }
        if !write_file(str(a[5], ".edges.tsv"), c.edges) || !write_file(str(a[5], ".review.tsv"), diff) || !write_file(str(a[5], ".wiki"), table) { abort(a[5]); }
    }
    print("semantic_summary\tdrafts\t", c.drafts, "\tprimary\t", c.primary, "\tsecondary\t", c.secondary, "\tquality\t", c.quality, "\tinteger\t", c.independent, "\tmissing\t", c.missing, "\talt_drafts\t", c.alternate, "\tskipped\t", c.skipped, "\tlevels\t", c.levels);
}
