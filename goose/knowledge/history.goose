namespace knowledge;
import profiling from "../profiling";
import game from "../game";
import source from "../source";
import os;
import std;
import dictionary;

fn generations(root: u8[:]) {
    var names = str(""); if !list_dir(root, names) { abort("cannot open knowledge store"); }
    let active = current(root, ""); var count = 0;
    for id in split(names, '\n') {
        if !source::valid_sha256(id) { continue; }
        var prefix = str("");
        if read_file(str(root, "/", id), 0, 19, prefix) != 19 || prefix[..] != "pypoe-knowledge-v1\t" { continue; }
        var manifest = str(""); if !read_object(root, id, manifest) { abort("invalid archived manifest"); }
        let line, rest, ok = split_once(manifest, '\n'); let f = split(line, '\t');
        if !ok || f.len != 6 || (f[1] != "1" && f[1] != "2") || !source::valid_patch(f[2]) || !source::valid_sha256(f[3]) { abort("invalid manifest header"); }
        print("generation\t1\t", id, "\t", f[1], "\t", f[2], "\t", f[3], "\t", if id == active { "current" } else { "stored" }); count++;
    }
    print("end\t", count);
}
fn later(a: i64, old: u8[:], b: i64, next: u8[:]) -> bool {
    return a == b && game::at_least(next, old) && !game::at_least(old, next);
}
fn intervals(root: u8[:], token: u8[:], versions: u8[:][:]) {
    let kind, key, ok = split_once(token, ':');
    if !ok || key.len == 0 || key[0] == '#' { abort("history requires a stable Id"); }
    var observations = profiling::Timeline {}; var game_id = 0; var patch = str("");
    for id, i in versions {
        if !source::valid_sha256(id) { abort("expected explicit generation IDs"); }
        with_generation(root, id, true) { v, h =>
            if i > 0 && !later(game_id, patch, h.game_id, h.patch) { abort("expected one game and increasing patches"); }
            game_id = h.game_id; patch.clear(); patch.append(h.patch); observations.build = i;
            print("observation\t", i, "\t", id, "\t", game_id, "\t", h.patch, "\t", h.schema);
            let node = v.entity(token, true);
            if node >= 0 {
                print("entity\t", v.label(node), "\t", v.inputs[v.g.owner(node)].object);
                v.observe_entity(node, observations);
            }
        };
    }
    for run in observations.runs { print("interval\t", run.start, "\t", run.stop, "\t", run.fact); }
    print("end\t", versions.len, "\t", observations.runs.len);
}
fn difference(v: View&, h: Header, base: u8[:]) {
    if !source::valid_sha256(base) { abort("invalid baseline"); }
    with_generation(v.root, base, false) { prior, old =>
        if old.game_id != h.game_id { abort("cannot diff different games"); }
        print("baseline\t", base, "\t", old.patch, "\t", old.schema);
        var previous = dictionary<const u8[:], i64> {}; var paired: bool[>..] = [];
        paired.resize(prior.specs.len, false);
        for spec, i in prior.specs { previous.insert(spec.name, i); }
        for spec, i in v.specs {
            let before = previous.get(spec.name);
            if !before { print("catalog_added\t", spec.name, "\t", v.inputs[i].status); continue; }
            paired[before] = true;
            let a = prior.inputs[before]; let b = v.inputs[i];
            schema_changes(prior.specs[before], spec);
            if a.object != b.object || a.path != b.path {
                print("table_change\t", spec.name, "\t", a.status, "\t", a.rows, "\t", a.object, "\t", b.status, "\t", b.rows, "\t", b.object);
            }
        }
        for found, i in paired { if !found { print("catalog_removed\t", prior.specs[i].name); } }
        for path, i in rule_paths() { if prior.rules[i] != v.rules[i] { print("rules_change\t", path, "\t", prior.rules[i], "\t", v.rules[i]); } }
    };
}

// Rank counterexamples before merely unfamiliar fields. Values outside the
// most common bucket are a review workload, not a confidence estimate.
struct Finding { kind: const u8[:], column: const u8[:], name: const u8[:], encoding: const u8[:], reason: const u8[:], invalid: i64, minority: i64, values: i64 }
fn triage(coverage: u8[:]) -> Finding[>..] {
    var findings: Finding[>..] = [];
    for line in split(coverage, '\n') {
        if line.len == 0 { continue; }
        let f = split(line, '\t'); if f.len != 17 || f[0] != "coverage" { abort("invalid knowledge coverage"); }
        let values, a = parse_int(f[6]); let invalid, b = parse_int(f[9]); let peak, c = parse_int(f[16]);
        if !a || !b || !c || values < 0 || peak < 0 || invalid < 0 { abort("invalid coverage count"); }
        let reason = if invalid > 0 { "unmatched" } else if f[4] == "unbound" || f[4] == "unavailable" { f[4] } else if starts_with(f[3], "Unknown") { "unknown_name" } else { "" };
        if reason.len > 0 { findings.push(Finding { f[1], f[2], f[3], f[14], reason, invalid, max(0, values - peak), values }); }
    }
    sort(findings[..]) { a, b =>
        if a.invalid != b.invalid { a.invalid > b.invalid }
        else if a.minority != b.minority { a.minority > b.minority }
        else if a.values != b.values { a.values > b.values }
        else if a.kind != b.kind { compare(a.kind, b.kind) < 0 } else { compare(a.column, b.column) < 0 }
    };
    return findings;
}
