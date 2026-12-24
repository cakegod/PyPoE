// Cross-check the graph against full PoE 2 draft exports, not a filtered sample.
import game from "../game";
import profiling from "../profiling";
import std;
import dictionary;
import json;
import os;

fn quoted(text: u8[:]) -> u8[>..] {
    var result: u8[>..] = [];
    json::format_string(result, text);
    return result;
}

struct Context { row: const u8[:], source: const u8[:], id: const u8[:] }
struct Fact { table: const u8[:], column: const u8[:], before: const u8[:], after: const u8[:], key: const u8[:], left: const u8[:], right: const u8[:] }

fn primary(topic: u8[:]) -> const u8[:] {
    if topic == "mod" { return "Mods.dat"; }
    if topic == "passive" { return "PassiveSkills.dat"; }
    if topic == "gem" { return "GemEffects.dat"; }
    return "BaseItemTypes.dat";
}

fn gem_key(page: u8[:], field: u8[:]) -> u8[>..] {
    let prefix, rest, found = split_once(page, str("\n|", field, " "));
    if !found { return []; }
    let value, tail, ok = split_once(trim_start(rest), '\n');
    if !starts_with(value, "=") { return []; }
    return quoted(trim(value[1..]));
}

fn field_diff(topic: u8[:], key: u8[:], old: u8[:], now: u8[:], facts: Fact[:], context: Context[:], row: const u8[:]?, skills: dictionary<const u8[:], const u8[:]>&) {
    var a = profiling::DraftFields {}; var b = profiling::DraftFields {};
    if !a.parse_fields(old) || !b.parse_fields(now) { abort("invalid draft fields"); }
    let effect = gem_key(now, "gem_effect_id"); let skill = gem_key(now, "skill_id");
    let owner = skills.get(skill);
    fn evidence(field: u8[:], source: u8[:], f: Fact) {
        print("field_input\t", key, "\t", field, "\t", source, "\t", f.table, "\t", f.column,
              "\t", f.before, "\t", f.after, "\t", f.left, "\t", f.right);
    }
    for names, pass in [a.names[..], b.names[..]] {
        for name in names {
            let x = a.values.get(name); let y = b.values.get(name);
            if (pass == 1 && x) || (x && y && x == y) { continue; }
            let left = if x { quoted(x) } else { str("null") };
            let right = if y { quoted(y) } else { str("null") };
            let column = profiling::source_column(topic, name);
            var traced = false;
            if topic == "gem" && owner && (name == "gem_quality_stats" || starts_with(name, "quality_type1_stat")) {
                for f in facts {
                    if f.table == "GrantedEffectQualityStats.dat" && f.key == owner && (f.column == "Stats" || f.column == "StatsValuesPermille") {
                        evidence(name, "skill_id", f);
                    }
                }
            }
            if column.len > 0 {
                for f in facts {
                    if f.column != column[..] || f.table == "GrantedEffectQualityStats.dat" { continue; }
                    if topic == "gem" {
                        if f.key != (if f.table == "GemEffects.dat" { effect[..] } else { skill[..] }) { continue; }
                    } else if f.table == primary(topic) {
                        if f.key != key { continue; }
                    } else if !row || row != f.key { continue; }
                    print("field\t", key, "\t", name, "\t", left, "\t", right, "\t", f.table, "\t", f.column,
                        "\t", f.before, "\t", f.after, "\t", f.left, "\t", f.right);
                    if (topic == "mod" || topic == "passive") && profiling::stat_text_input(a, b, name) {
                        evidence("stat_text", name, f);
                    }
                    traced = true; break;
                }
            }
            if row && (name == "stat_text" || profiling::tree_field(name)) {
                for c in context {
                    if c.row == row && (c.source == "PSG") == profiling::tree_field(name) {
                        print("field_context\t", key, "\t", name, "\t", c.source, "\t", c.id);
                    }
                }
            }
            if !traced { print("field\t", key, "\t", name, "\t", left, "\t", right, "\tunresolved"); }
        }
    }
}

fn main() {
    let a = args();
    if a.len != 4 && a.len != 5 { abort("expected DIFF_TSV OLD_EXPORT NEW_EXPORT [item|gem|mod|passive]"); }
    let topic = if a.len == 5 { a[4] } else { "item" };
    if topic != "item" && topic != "mod" && topic != "passive" && topic != "gem" { abort("unknown topic"); }
    var report: u8[>..] = []; var left: u8[>..] = []; var right: u8[>..] = [];
    if !read_file(a[1], report) || !read_file(a[2], left) || !read_file(a[3], right) { abort("cannot read item comparison inputs"); }
    var old = profiling::ItemDrafts {}; var now = profiling::ItemDrafts {};
    if !old.index_items(left, topic) || !now.index_items(right, topic) { abort("invalid or duplicate PoE 2 drafts"); }
    // The profiler writes canonical JSON strings. Compare in that encoding.
    var candidates = dictionary<const u8[:], const u8[:]> {};
    var skills = dictionary<const u8[:], const u8[:]> {};
    var bases = dictionary<const u8[:], bool> {};
    var context: Context[>..] = [];
    var facts:   Fact[>..]    = [];
    var complete = false;
    for line in split(report, '\n') {
        if starts_with(line, "diff_summary\t") { complete = true; }
        if starts_with(line, "review_item\t") || starts_with(line, "review_source\t") {
            let f = split(line, '\t');
            if f.len != 5 { abort("invalid review row"); }
            if f[0] == "review_item" {
                if topic == "item" && !candidates.insert(f[3], f[2]) { abort("duplicate item"); }
                if topic == "gem" { bases.insert(f[3], true); }
            } else if f[1] == primary(topic) {
                if !candidates.insert(f[4], f[3]) { abort("duplicate source"); }
            } else if topic == "gem" && f[1] == "GrantedEffects.dat" { skills.insert(f[4], f[3]); }
        } else if topic == "passive" && starts_with(line, "tree_source\t") {
            let f = split(line, '\t');
            if f.len != 3 { abort("invalid tree source"); }
            context.push(Context { f[1], "PSG", f[2] });
        } else if (topic == "mod" || topic == "passive") && starts_with(line, "rule_input\t") {
            let f = split(line, '\t');
            if f.len != 5 { abort("invalid rule input"); }
            if f[3] == primary(topic) { context.push(Context { f[4], f[1], f[2] }); }
        } else if topic == "gem" && starts_with(line, "quality_change\t") {
            let f = split(line, '\t');
            if f.len != 7 { abort("invalid quality change"); }
            facts.push(Fact { "GrantedEffectQualityStats.dat", f[4], f[2], f[3], f[1], f[5], f[6] });
        } else if starts_with(line, "change\t") {
            let f = split(line, '\t');
            if f.len != 9 { abort("invalid change"); }
            if f[1] == primary(topic) || (topic == "gem" && f[1] == "GrantedEffects.dat") {
                facts.push(Fact { f[1], f[2], f[3], f[4], f[6], f[7], f[8] });
            }
        } else if topic == "item" && starts_with(line, "component_change\t") {
            let f = split(line, '\t');
            if f.len != 8 { abort("invalid component change"); }
            facts.push(Fact { f[1], f[2], f[3], f[4], f[5], f[6], f[7] });
        }
    }
    if !complete { abort("missing diff summary"); }
    var added = 0; var edited = 0; var removed = 0; var missed = 0; var unchanged = 0;
    for id in now.ids {
        let current = now.pages.get(id);
        guard current else { abort("missing current draft"); }
        let previous = old.pages.get(id);
        let key = quoted(id);
        let predicted = if topic == "gem" {
            candidates.contains(gem_key(current, "gem_effect_id")) || skills.contains(gem_key(current, "skill_id")) || bases.contains(gem_key(current, "metadata_id"))
        } else { candidates.contains(key) };
        if previous && previous == current {
            if predicted {
                unchanged++;
                if a.len == 5 { print("unchanged\t", key); }
            }
            continue;
        }
        if !predicted { missed++; }
        if previous {
            edited++;
            if a.len == 5 { field_diff(topic, key, previous, current, facts, context, candidates.get(key), skills); }
        } else { added++; }
        print("draft\t", if previous { "edited" } else { "added" }, "\t", if predicted { "predicted" } else { "missed" },
              "\t", key, "\t", if previous { quoted(previous) } else { str("null") }, "\t", quoted(current));
    }
    for id in old.ids {
        if now.pages.contains(id) { continue; }
        let previous = old.pages.get(id);
        guard previous else { abort("missing historical draft"); }
        removed++;
        print("draft\tremoved\t-\t", quoted(id), "\t", quoted(previous), "\tnull");
    }
    print("render_summary\told\t", old.ids.len, "\tnew\t", now.ids.len, "\tadded\t", added, "\tedited\t", edited,
          "\tremoved\t", removed, "\tmissed\t", missed, "\tpredicted_unchanged\t", unchanged,
          "\tnot_rendered\t", if topic == "gem" { -1 } else { candidates.count - unchanged - added - edited + missed });
}
