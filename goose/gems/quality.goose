import std;
import game from "../game";

struct SkillLines { rows: u8[][>..] = [] }

fn unique_line(lines: SkillLines&, text: u8[:]) {
    if text.len > 0 && !(any(lines.rows) { it == text }) { lines.rows.push(str(text)); }
}

fn joined(lines: SkillLines&) -> u8[>..] {
    var out: u8[>..] = [];
    for text in lines.rows { gem_line(out, text); }
    return out;
}

// Validate the complete DAT vector before filtering zeroes or writing slots.
fn quality_pairs(ids: game::Cells, values: game::Cells, names: const u8[:][:], out: game::Stat[>..]&) -> u8[>..] {
    if ids.count != values.count { return str("IDs and values have different lengths: ", ids.count, ", ", values.count); }
    for i in ids.count {
        let n = ids.integer(i);
        if ids.missing(i) || n < 0 || n >= names.len { return str("missing or duplicate stat ID at slot ", i, ": None"); }
        let id = names[n];
        var duplicate = false;
        for j in i { if names[ids.integer(j)] == id { duplicate = true; break; } }
        if id.len == 0 || duplicate {
            return str("missing or duplicate stat ID at slot ", i, ": ", gem_repr(id));
        }
        if values.missing(i) || (values.kind != game::Kind.Signed && values.kind != game::Kind.Unsigned) {
            return str("expected integer amount for ", id, " at slot ", i);
        }
        if values.integer(i) != 0 && (any(out) { it.id == id }) { return str("ambiguous quality stat ", gem_repr(id)); }
    }
    for i in ids.count {
        let v = values.integer(i);
        if v != 0 { out.push(game::Stat { names[ids.integer(i)], 0, v }); }
    }
    return [];
}

fn append_quality(page: SkillPage&, values: game::Stat[:]) {
    var breaks: f64[>..] = [];
    for stat, i in values {
        let amount = abs(stat.high);
        if amount > 0 && amount < 1000 {
            let at = 1000.0 / amount;
            if !contains(breaks, at) { breaks.push(at); }
        }
        page.progression.rows.push(GemRow { "gem_quality_stats", 1, i + 1, gem_keep(page.bytes, stat.id), gem_keep(page.bytes, str(stat.high)) });
    }
    if breaks.len > 0 {
        sort(breaks) { a, b => a < b };
        var text: u8[>..] = [];
        for point, i in breaks { if i > 0 { text.push(','); } format(text, point); }
        page.field("quality_type1_breakpoints", text);
    }
}

fn quality_fallback(effect: u8[:], values: game::Stat[:], language: u8[:]) -> u8[>..] {
    if language != "English" || values.len != 1 || values[0].high <= 0 { return str(""); }
    let id = values[0].id;
    let amount = values[0].high;
    if effect == "RaiseHuskPlayer" && id == "base_number_of_husks_allowed" {
        return str("+(", scaled_gem_number(amount, 1000), "-", scaled_gem_number(amount, 50), ") to maximum number of Husks");
    }
    if effect == "ChayulaCloneBodySwapPlayer" && id == "active_skill_base_area_of_effect_radius" {
        return str("+(", scaled_gem_number(amount, 10000), "-", scaled_gem_number(amount, 500), ") metres to Explosion radius");
    }
    if effect == "TriggeredSandDiskBloodGroundPlayer" && id == "base_skill_effect_duration" {
        return str("+(", scaled_gem_number(amount, 1000000), "-", scaled_gem_number(amount, 50000), ") seconds to Blood Ground duration");
    }
    return str("");
}

fn partial_inputs(page: SkillPage&, ids: const u8[:][:], values: game::Stat[:]) {
    for id in ids {
        if !(any(values) { game::stat_alias(it.id) == id }) { page.note_stat(page.partial, id); }
    }
}

fn quality_lines(page: SkillPage&, book: game::Descriptions&, file: i64, bonus: game::Stat[:], companions: game::Stat[:], lines: SkillLines&, standard: bool = true) {
    if file < 0 || bonus.len == 0 { return; }
    var inputs: game::Stat[>..] = [];
    inputs.append(companions);
    inputs.append(bonus);
    var covered: const u8[:][>..] = [];
    var hits:    i64[>..]         = [];
    var used:    i64[>..]         = [];
    for restricted in [true, false] {
        used.clear();
        for stat in bonus {
            let id = game::stat_alias(stat.id);
            if !restricted && contains(covered, id) { continue; }
            hits.clear();
            book.lookup_groups(file, id, restricted, hits);
            for hit in hits {
                if contains(used, hit) { continue; }
                used.push(hit);
                let ids = book.groups[hit].ids;
                partial_inputs(page, ids, inputs);
                var mask: u64 = 0;
                for name, i in ids {
                    if (any(bonus) { game::stat_alias(it.id) == name }) { mask |= (1 as u64) << i; }
                }
                let text = gem_stat_line(book, hit, inputs, page.error, restricted, true, mask, standard);
                if text.len > 0 {
                    lines.unique_line(text);
                    if restricted { covered.append(ids); }
                }
            }
        }
    }
}

fn hidden_set(s: SkillData&, stat_set: i64) -> bool {
    let labels = gem_table(s.client, "GrantedEffectLabels");
    let row = gem_ref(s.sets, stat_set, "Label");
    return row >= 0 && gem_text(labels, row, "Id") == "Hidden";
}

fn bonus_lines(page: SkillPage&, s: SkillData&, effect: i64, file: i64, book: game::Descriptions&, bonus: game::Stat[:], companions: game::Stat[:], standard: bool, out: SkillLines&) {
    if bonus.len == 0 { return; }
    var lines = SkillLines {};
    quality_lines(page, book, file, bonus, companions, lines, standard);
    if gem_ref(s.effects, effect, "ActiveSkill") >= 0 {
        let sets, ok = gem_list(s.effects, effect, "AdditionalStatSets");
        if !ok { page.error.append("Invalid additional stat sets."); return; }
        for i in sets.count {
            if sets.missing(i) || hidden_set(s, sets.integer(i)) { continue; }
            let local = skill_file(s, effect, book, i + 1);
            if local != file { quality_lines(page, book, local, bonus, companions, lines, standard); }
        }
        if lines.rows.len == 0 {
            quality_lines(page, book, book.source("Data/StatDescriptions/gem_stat_descriptions.csd"), bonus, companions, lines, standard);
        }
    }
    if standard && lines.rows.len == 0 { out.unique_line(quality_fallback(gem_text(s.effects, effect, "Id"), bonus, s.client.lang)); }
    for text in lines.rows { out.unique_line(text); }
}

fn effect_quality(page: SkillPage&, s: SkillData&, effect: i64, book: game::Descriptions&, rows: game::Stat[:][:], primary: bool, out: SkillLines&, thaum: SkillLines&) {
    var values:     game::Stat[>..] = [];
    var companions: game::Stat[>..] = [];
    var file = -1;
    s.index.qualities.rows(effect) { row =>
        if file < 0 {
            file = skill_file(s, effect, book);
            if !primary && gem_ref(s.effects, effect, "ActiveSkill") < 0 {
                file = book.source("Data/StatDescriptions/meta_gem_stat_descriptions.csd");
            }
            let id = gem_text(s.effects, effect, "Id");
            if file < 0 { format(page.error, "Missing quality descriptions for ", id); return; }
            if rows.len > 0 && (any(["ArcticArmourPlayer", "PlagueBearerPlayer", "StoneWardPlayer", "SelfSacrificePlayer"]) { it == id }) {
                section_ranges(rows, rows[..0], [], companions);
            }
        }
        fn read_quality(standard: bool, target: game::Stat[>..]&, dest: SkillLines&) {
            let start = target.len;
            let key = if standard { "Stats" } else { "AltStats" };
            let ids, ok = gem_list(s.quality, row, key);
            let source = if standard { "StatsValuesPermille" } else { "AltStatValuesPermille" };
            let amounts, good = gem_list(s.quality, row, source);
            if !ok || !good { format(page.error, gem_text(s.effects, effect, "Id"), ": invalid quality ", key); return; }
            let problem = quality_pairs(ids, amounts, s.index.stats, target);
            if problem.len > 0 {
                format(page.error, gem_text(s.effects, effect, "Id"), ": ", key, "/", source, " ", problem); return;
            }
            bonus_lines(page, s, effect, file, book, target[start..], companions, standard, dest);
        }
        read_quality(true, values, out);
        if page.error.len > 0 { return; }
        var alternate: game::Stat[>..] = [];
        read_quality(false, alternate, thaum);
        if page.error.len > 0 { return; }
    };
    if primary { append_quality(page, values); }
}

fn skill_quality(page: SkillPage&, s: SkillData&, pick: GemChoice, book: game::Descriptions&, links: game::Links&, visible: game::Stat[:][:]) -> bool {
    var lines = SkillLines {};
    var thaum = SkillLines {};
    effect_quality(page, s, pick.effect, book, visible, true, lines, thaum);
    let additional, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects");
    if !ok { page.error.append("Invalid additional effects."); return false; }
    var actions: i64[>..] = [];
    for i in additional.count + 1 {
        if i > 0 && additional.missing(i - 1) { continue; }
        let effect = if i == 0 { pick.effect } else { additional.integer(i - 1) };
        if i > 0 { effect_quality(page, s, effect, book, [], false, lines, thaum); }
        let target = command_target(s, effect);
        if target >= 0 { actions.push(target); }
    }
    for target in actions { effect_quality(page, s, target, book, [], false, lines, thaum); }
    if page.error.len > 0 { return false; }
    fn emit(key: u8[:], source: SkillLines&) {
        if source.rows.len == 0 { return; }
        var unique = SkillLines {};
        let marked = links.keywords(source.joined(), false);
        for line in split(marked, "<br>") { unique.unique_line(line); }
        page.field(key, unique.joined());
    }
    emit("quality_type1_stat_text", lines);
    emit("advanced_thaumaturgy_stat_text", thaum);
    return true;
}
