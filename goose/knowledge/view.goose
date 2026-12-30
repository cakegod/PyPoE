namespace knowledge;
import source from "../source";
import os;
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import profiling from "../profiling";
import std;
import json;

fn kind_of(table: u8[:]) -> const u8[:] {
    if table == "BaseItemTypes.dat" { return "Item"; }
    if table == "ItemClasses.dat" { return "ItemClass"; }
    if table == "Mods.dat" { return "Modifier"; }
    if table == "Stats.dat" { return "Stat"; }
    if table == "PassiveSkills.dat" { return "Passive"; }
    if table == "GrantedEffects.dat" { return "Skill"; }
    if table == "GrantedEffectStatSets.dat" { return "StatSet"; }
    if table == "WorldAreas.dat" { return "Area"; }
    if table == "MonsterVarieties.dat" { return "Monster"; }
    if table == "MonsterPacks.dat" { return "Pack"; }
    if table == "BuffDefinitions.dat" { return "Buff"; }
    if table == "Quest.dat" { return "Quest"; }
    if table == "Tags.dat" { return "Tag"; }
    return table;
}

fn collect_ids(ids: profiling::Identities&, t: game::Table&) {
    let c = t.column("Id");
    for row in t.count {
        if !c.many && c.kind == game::Kind.Text {
            let key, ok = t.text(row, c);
            if ok { ids.record(key); continue; }
        } else if !c.many && (c.kind == game::Kind.Unsigned || c.kind == game::Kind.Signed) {
            let x = t.cells(row, c);
            if !x.missing(0) {
                if c.kind == game::Kind.Unsigned { ids.record(str(x.integer(0) as! u64)); }
                else { ids.record(str(x.integer(0))); }
                continue;
            }
        }
        ids.record("");
    }
}

fn quoted(text: u8[:]) -> u8[>..] { var out = str(""); json::format_string(out, text); return out; }

struct View {
    g: profiling::Graph&, ids: profiling::Identities&, specs: game::TableSpec[:], inputs: Input[:], root: const u8[:], index: storage::Index&, rules: const u8[:][7] = [""; 7],
}
fn entity(v: View&, token: u8[:], observation: bool = false) -> i32 {
    let kind, key, ok = split_once(token, ':');
    if !ok || key.len == 0 { abort("expected KIND:ID or TABLE.dat:#ROW"); }
    for spec, i in v.specs {
        if kind != spec.name && kind != kind_of(spec.name) { continue; }
        let count = v.inputs[i].rows;
        if count < 0 { if observation { print("unavailable\t", spec.name, "\t", v.inputs[i].status); return -1; } abort(v.inputs[i].status); }
        if key[0] == '#' {
            let n, valid = parse_int(key[1..]);
            if !valid || n < 0 || n >= count { abort("invalid row"); }
            return v.g.bases[i] + n as i32;
        }
        let node = v.ids.resolve(v.g.bases[i], count, key);
        if observation && node < 0 { print(if node == -2 { "ambiguous" } else { "not_observed" }, "\t", quoted(token)); return -1; }
        if node == -2 { abort("ambiguous Id; select #ROW"); }
        if node < 0 { abort("Id not found; tables without Id require #ROW"); }
        return node as i32;
    }
    if observation { print("uncatalogued_kind\t", quoted(kind)); return -1; }
    abort("unknown kind or table");
}
fn label(v: View&, node: i32) -> u8[>..] {
    let i = v.g.owner(node);
    let key = v.ids.identity(node);
    return str(kind_of(v.specs[i].name), "\t", node - v.g.bases[i], "\t", quoted(key));
}
fn with_table<F>(v: View&, i: i64) {
    let input = v.inputs[i]; var data: u8[>..] = [];
    if input.rows < 0 || !read_input(v.root, input, v.index, data) { abort(v.specs[i].name); }
    let word = if ends_with(input.path, ".dat") { 4 } else { 8 };
    let fields = game::layout(v.specs[i].description, word);
    let t = game::open_dat(data, fields, word);
    if t.width == 0 || t.count != input.rows { abort(input.path); }
    F(t);
}
fn investigate_entity(v: View&, a: u8[:][:], timeline: profiling::Timeline?, first_game: bool = false) {
    let mode = a[5];
    if mode == "motifs" { v.motif_report(v.required_table(a[6]), v.required_table(a[7])); return; }
    let node = v.entity(a[6], mode == "history" || mode == "compare"); if node < 0 { return; }
    let table = v.g.owner(node);
    print("entity\t", v.label(node), "\t", v.inputs[table].path);
    if timeline { v.observe_entity(node, timeline); }
    if mode == "rank" { v.rank_related(node, v.required_table(a[7])); return; }
    if mode == "assets" { v.assets(node); return; }
    if mode == "route" || mode == "pareto" || mode == "connect" { v.passive_route(node, v.entity(a[7]), a); return; }
    if mode == "candidates" {
        let level, valid = parse_int(a[7]); if !valid { abort("invalid item level"); }
        v.candidates(node, level, first_game || a[1] == "1"); return;
    }
    if mode == "inspect" && v.specs[table].name == "Stats.dat" { v.descriptions(node); }
    if mode == "impact" {
        let hops, ok = parse_int(a[7]); if !ok || hops < 1 { abort("expected positive hop count"); }
        v.g.impact_many([node], hops) { hit, depth, via => print("impact\t", depth, "\t", v.label(hit as i32), "\t", v.label(via as i32)); };
        return;
    }
    var names: const u8[:][>..] = []; names.resize(v.g.relations.len, "");
    fn edge(e: profiling::Edge) {
        let r = v.g.relations[e.rel];
        if names[e.rel].len == 0 {
            let fields = words(v.specs[r.source].description);
            let name, encoding, ok = split_once(fields[r.column], ':'); names[e.rel] = name;
        }
        print("validated\t", v.label(e.src), "\t", v.inputs[r.source].path, "\t", r.column, "\t", names[e.rel], "\t", e.element, "\t", v.label(e.dst));
    }
    if mode == "path" {
        let goal = v.entity(a[7]); let path, found = v.g.witness(node, goal);
        print("path\t", if found { "found" } else { "not_reached" }, "\t", path.len);
        for id in path { edge(v.g.edges[id]); }
        return;
    }
    if mode == "sources" { v.g.each(node, true, edge); return; }
    if mode == "proof" {
        let target = v.required_table(a[7]);
        let withdrawn: i32 = if a.len == 9 { v.entity(a[8]) } else { -1 };
        var all: i64[>..] = []; var live: i64[>..] = [];
        all.resize(v.inputs[target].rows, 0); live.resize(all.len, 0);
        v.g.compose(node, target, withdrawn) { first, second, kept =>
            let hit = v.g.edges[second].dst - v.g.bases[target];
            all[hit]++; if kept { live[hit]++; }
            print("term\t", first, "\t", second, "\t", if kept { "present" } else { "withdrawn" });
            edge(v.g.edges[first]); edge(v.g.edges[second]);
        };
        for count, i in all {
            if count > 0 { print("support\t", v.label(v.g.bases[target] + i as i32), "\t", count, "\t", live[i]); }
        }
        return;
    }
    fn details(t: game::Table&, owner: i64, current: i32) {
        let row = current - v.g.bases[owner];
        var selected = -1;
        let label = v.label(current);
        for c, i in t.columns {
            if mode == "explain" && c.name != a[7] { continue; }
            selected = i;
            print("cell\t", label, "\t", v.inputs[owner].path, "\t", i, "\t", c.name, "\t", c.encoding, "\t", cell_json(t, row, c));
        }
        if selected < 0 { abort("unknown column"); }
        v.g.each(current, false) { e =>
            if mode != "explain" || v.g.relations[e.rel].column == selected { edge(e); }
        };
    }
    if mode == "via" {
        let owner = v.required_table(a[7]);
        var selected: bool[>..] = []; selected.resize(v.inputs[owner].rows, false);
        v.g.each(node, true) { e =>
            if v.g.relations[e.rel].source == owner { selected[e.src - v.g.bases[owner]] = true; }
        };
        v.with_table(owner) { t =>
            for hit, r in selected { if hit { details(t, owner, v.g.bases[owner] + r as i32); } }
        };
    } else { v.with_table(table) { t => details(t, table, node); }; }
}

fn descriptions(v: View&, node: i32) {
    let id = game::stat_alias(v.ids.identity(node));
    for path, ordinal in rule_paths() {
        var book = game::Descriptions {}; var raw = str("");
        let loaded = if v.rules[ordinal].len == 0 { read_rules(v.root, path, v.index, book) }
            else { v.rules[ordinal] != "-" && read_object(v.root, v.rules[ordinal], raw) && book.index_utf16(path, raw, "English") };
        if !loaded { print("unavailable\t", path); continue; }
        var link = book.head(id);
        while link >= 0 {
            let entry = book.links[link]; link = entry.next;
            if entry.group < 0 { print("suppressed\t", path, "\t", quoted(id)); continue; }
            let group = book.groups[entry.group];
            for rule, n in group.rules {
                var args = str("");
                for key, i in group.ids {
                    let b = rule.bounds[i];
                    format(args, "\t", quoted(key), "\t", b.low, "\t", b.high);
                }
                print("rule\t", path, "\t", entry.group, "\t", n, "\t", rule.quality, "\t", quoted(rule.template), "\t", quoted(rule.modifiers), args);
            }
        }
    }
}

fn required_table(v: View&, name: u8[:]) -> i64 {
    for spec, i in v.specs { if spec.name == name && v.inputs[i].rows >= 0 { return i; } }
    abort(name);
}
fn required(t: game::Table&, field: u8[:]) -> game::Column {
    let c = t.column(field); if c.size == 0 { abort(field); } return c;
}
fn scalar_at(t: game::Table&, row: i64, c: game::Column) -> i64 {
    let x = t.cells(row, c); if x.missing(0) { abort(c.name); } return x.integer(0);
}

// Evaluate base, inherited and default tags. Special crafting
// methods can change the tag set, domain, weights and available families.
fn candidates(v: View&, node: i32, level: i64, first: bool) {
    let base = v.required_table("BaseItemTypes.dat"); let mods = v.required_table("Mods.dat"); let tags = v.required_table("Tags.dat");
    if v.g.owner(node) != base || level < 1 { abort("expected Item and positive item level"); }
    let row = node - v.g.bases[base];
    var active: bool[>..] = []; active.resize(v.inputs[tags].rows, false);
    let fallback = v.ids.resolve(v.g.bases[tags], active.len, "default");
    if fallback < 0 { abort("missing or ambiguous default tag"); }
    active[fallback - v.g.bases[tags]] = true;
    var domain = -1;
    v.with_table(base) { t =>
        domain = scalar_at(t, row, required(t, "ModDomain"));
        let parent, good = t.text(row, required(t, "InheritsFrom"));
        if !good { abort("invalid item parent"); }
        var inherited = str(""); var help = str(""); var err = str("");
        if !gem_it_chain(v.root, v.index, v.ids.identity(node), inherited, help, false, err) ||
           !gem_it_chain(v.root, v.index, parent, inherited, help, true, err) { abort(err); }
        for entry in split(inherited, ',') {
            let tag = trim(entry); if tag.len == 0 { continue; }
            let hit = v.ids.resolve(v.g.bases[tags], active.len, tag);
            if hit < 0 { abort(str("unknown inherited tag: ", tag)); }
            active[hit - v.g.bases[tags]] = true;
            print("inherited\t", quoted(parent), "\t", v.label(hit as i32));
        }
        let refs, ok = t.list(row, required(t, if first { "TagsKeys" } else { "Tags" }));
        if !ok { abort("invalid item tags"); }
        for i in refs.count {
            let tag = refs.integer(i);
            if refs.missing(i) || tag < 0 || tag >= active.len { abort("invalid item tag"); }
            active[tag] = true;
        }
    };
    v.with_table(mods) { t =>
        let gen = required(t, "GenerationType"); let dom = required(t, "Domain");
        let min_level = required(t, "Level"); let max_level = required(t, "MaxLevel");
        let spawn = required(t, if first { "SpawnWeight_TagsKeys" } else { "SpawnWeight_Tags" });
        let values = t.column("SpawnWeight_Values");
        if values.size == 0 { abort("no declared SpawnWeight_Values for this build"); }
        for r in t.count {
            let code = scalar_at(t, r, gen);
            if (code != 1 && code != 2) || scalar_at(t, r, dom) != domain { continue; }
            let low = scalar_at(t, r, min_level); let high = scalar_at(t, r, max_level);
            if level < low || level > high { continue; }
            let keys, valid = t.list(r, spawn); let weights, ok = t.list(r, values);
            let slot = if valid && ok { profiling::spawn_slot(keys, weights, active) } else { -2 };
            let mod = v.g.bases[mods] + r as i32;
            if slot == -2 { print("unresolved\t", v.label(mod), "\tspawn weights"); }
            if slot < 0 || weights.integer(slot) <= 0 { continue; }
            print("candidate\t", v.label(mod), "\t", if code == 1 { "prefix" } else { "suffix" }, "\t", low, "\t", high, "\t", v.inputs[mods].path, "\t", spawn.name, "\t", slot, "\t", v.label(v.g.bases[tags] + keys.integer(slot) as i32), "\t", weights.integer(slot));
        }
    };
}

fn passive_route(v: View&, start: i32, goal: i32, args: u8[:][:]) {
    let passives = v.required_table("PassiveSkills.dat");
    if v.g.owner(start) != passives || v.g.owner(goal) != passives { abort("expected two Passive entities"); }
    let trees = v.required_table("PassiveSkillTrees.dat");
    v.with_table(passives) { skills =>
        let graph_id = required(skills, "PassiveSkillGraphId");
        var rows = game::RowIndex {};
        if !rows.build(skills, graph_id) { abort("ambiguous passive graph IDs"); }
        let a = scalar_at(skills, start - v.g.bases[passives], graph_id) as u32;
        let b = scalar_at(skills, goal - v.g.bases[passives], graph_id) as u32;
        v.with_table(trees) { definitions =>
            let col = required(definitions, "PassiveSkillGraph");
            var bytes = str(""); var paths: const u8[:][>..] = [];
            for i in definitions.count {
                let name, ok = definitions.text(i, col);
                if !ok || name.len == 0 { print("unresolved_tree\t", i); continue; }
                let at = bytes.len; format(bytes, name, ".psg"); paths.push(bytes[at..]);
            }
            var index = storage::Index {};
            if !v.index.frozen && !storage::index_data(v.root, paths, index) { abort("tree index"); }
            for path, i in paths {
                var raw = str(""); var tree = game::PassiveTree {};
                let loaded = if v.index.frozen { storage::load(v.root, path, v.index, raw) } else { storage::load(v.root, path, index, raw) };
                if !loaded || !read_tree(tree, raw) { print("unavailable\t", quoted(path)); continue; }
                let from = tree.ids.get(a); let to = tree.ids.get(b);
                if !from || !to { print("not_in_tree\t", quoted(path)); continue; }
                var graph = profiling::Graph {}; graph.topology(tree);
                if args[5] == "connect" {
                    var targets: i32[>..] = []; targets.push(from as i32); targets.push(to as i32);
                    for token in args[8..] {
                        let current = v.entity(token); if v.g.owner(current) != passives { abort("expected passive"); }
                        let key = scalar_at(skills, current - v.g.bases[passives], graph_id);
                        let next = tree.ids.get(key as u32); if next { targets.push(next as i32); }
                    }
                    if targets.len != args.len - 6 { print("not_in_tree\t", quoted(path)); continue; }
                    let links, connected = graph.connect_targets(targets);
                    if !connected { print("disconnected\t", quoted(path)); continue; }
                    print("shared_tree\t", quoted(path), "\t", links.len);
                    for link in links { let e = graph.edges[link]; print("branch\t", tree.rows[e.src].id, "\t", tree.rows[e.dst].id); }
                    continue;
                }
                if args[5] == "pareto" {
                    let flag = required(skills, args[8]); if flag.many || flag.kind != game::Kind.Flag { abort("expected passive boolean column"); }
                    var marked: bool[>..] = []; var missing = false;
                    for branch in tree.rows {
                        let row = rows.lookup(branch.id as i64); if row < 0 { missing = true; break; }
                        marked.push(scalar_at(skills, row, flag) != 0);
                    }
                    if missing { print("unresolved_flags\t", quoted(path)); continue; }
                    var visits: profiling::Visit[>..] = [];
                    let choices = graph.frontier(from as i32, to as i32, marked, visits);
                    if choices.len == 0 { print("disconnected\t", quoted(path)); }
                    for hit in choices {
                        var chain: i32[>..] = []; var x = hit;
                        while x >= 0 { chain.push(visits[x].node); x = visits[x].parent; }
                        var line = str(""); for k in chain.len { format(line, "\t", tree.rows[chain[chain.len - 1 - k]].id); }
                        print("pareto\t", quoted(path), "\t", visits[hit].steps, "\t", args[8], "\t", visits[hit].weight, line);
                    }
                    continue;
                }
                let route, ok = graph.witness(from as i32, to as i32);
                if !ok { print("disconnected\t", quoted(path)); continue; }
                print("topology\t", quoted(path), "\t", a, "\t", b, "\t", route.len);
                let mandatory = graph.unavoidable(from as i32, to as i32, route);
                for id, step in route {
                    let key = tree.rows[graph.edges[id].dst].id;
                    if step < mandatory.len && mandatory[step] { print("mandatory\t", step + 1, "\t", key); }
                    let row = rows.lookup(key as i64);
                    if row < 0 { print("unresolved_passive\t", step + 1, "\t", key); }
                    else { print("step\t", step + 1, "\t", key, "\t", v.label(v.g.bases[passives] + row as i32)); }
                }
            }
        };
    };
}
// Resolve the same ID afresh for each observation. Never carry a row, a path
// or a reference from one client into the next.
fn series(a: u8[:][:]) {
    let compare = a[5] == "compare";
    if (compare && a.len != 10) || (!compare && (a.len < 9 || a.len % 2 == 0)) { abort("expected history ENTITY PATCH ROOT ... or compare ENTITY GAME PATCH ROOT"); }
    let kind, key, ok = split_once(a[6], ':');
    if !ok || key.len == 0 || key[0] == '#' { abort("multi-build lookup requires a stable Id"); }
    var current: u8[:][>..] = []; current.append(a[..7]);
    var timeline = profiling::Timeline {};
    if compare { run_profile(current); } else { run_profile(current, timeline); }
    if compare {
        if a[7] == a[1] { abort("expected a different game"); }
        current[1] = a[7]; current[2] = a[8]; current[3] = a[9];
        print("compare_id\t", quoted(a[6]));
        run_profile(current);
    } else {
        var next = 7;
        while next < a.len {
            if !game::at_least(a[next], current[2]) || game::at_least(current[2], a[next]) { abort("expected patches in ascending order"); }
            current[2] = a[next]; current[3] = a[next + 1]; next += 2;
            timeline.build++; run_profile(current, timeline);
        }
        fn version(i: i64) -> const u8[:] { return if i == 0 { a[2] } else { a[5 + 2 * i] }; }
        for run in timeline.runs { print("interval\t", version(run.start), "\t", version(run.stop), "\t", run.stop - run.start + 1, "\t", run.fact); }
        print("series_end\t", timeline.build + 1);
    }
}

// Columns 2-4 are explorer triples. The remaining fields locate this exact
// occurrence; keep unkeyed rows available through #ROW, never as stable IDs.
fn export_facts(v: View&, scope: u8[:]) {
    var valid: bool[>..] = []; valid.resize(v.g.heads.len, false);
    for input, i in v.inputs {
        if input.rows > 0 { v.ids.mark_keys(valid, v.g.bases[i], input.rows); }
    }
    var buffer = str("");
    fn flush() { if buffer.len > 0 { write_stdout(buffer); buffer.clear(); } }
    var links = 0; var skipped = 0; var properties = 0;
    for input, table in v.inputs {
        let spec = v.specs[table]; let kind = kind_of(spec.name);
        let base = v.g.bases[table]; var keyed = 0;
        if input.rows > 0 { for r in input.rows { if valid[base + r] { keyed++; } } }
        print("identity\t", kind, "\t", spec.name, "\t", input.path, "\t", input.status, "\t", input.rows, "\t", keyed);
        if keyed == 0 { continue; }
        // Only project literals from known domains, never unidentified foreign
        // keys as numbers. Keep the native encodings and list order.
        if kind != spec.name {
            v.with_table(table) { t =>
                let raw = storage::headers(spec.header); let parts = split(raw, 0);
                var nodes: json::Node[>..] = []; var decoded = str("");
                let fields, err = json::parse(parts[0], nodes, decoded); guard fields else { abort(err); }
                var column = 0;
                json::each(fields) { field =>
                    var cells = str(""); let c = t.columns[column];
                    if prop(field, "key").len == 0 && c.kind != game::Kind.Ref && !starts_with(c.name, "Unknown") && !starts_with(c.name, "Data") && !starts_with(c.name, "Flag") {
                        for row in t.count {
                            let node = base + row; if !valid[node] { continue; }
                            if !t.valid(row, c) { print("malformed\t", kind, "\t", row, "\t", column); continue; }
                            let value = cell_json(t, row, c);
                            if value == "null" || value == "[]" || value == "\"\"" { continue; }
                            format(cells, "fact\t", kind, ":", v.ids.identity(node), "\t", c.name, "\t=", value, "\tcell\t", row, "\t", column, "\t-\t-\n");
                            properties++;
                            if cells.len >= 262144 { write_stdout(cells); cells.clear(); }
                        }
                    }
                    if cells.len > 0 { write_stdout(cells); } column++;
                };
            };
        }
    }
    let counts = v.g.dependencies();
    for rel, i in v.g.relations {
        let dep = counts[i]; if dep.first < 0 { continue; }
        let src = kind_of(v.specs[rel.source].name); let dst = kind_of(v.specs[rel.target].name);
        let fields = words(v.specs[rel.source].description);
        let column, encoding, ok = split_once(fields[rel.column], ':');
        for e in v.g.edges[dep.first..dep.first + dep.occurrences] {
            if scope.len == 0 && (!valid[e.src] || !valid[e.dst]) { skipped++; continue; }
            let source = e.src - v.g.bases[rel.source]; let target = e.dst - v.g.bases[rel.target];
            buffer.append("fact\t");
            v.ids.append_key(buffer, scope, src, e.src, source, valid[e.src]);
            format(buffer, "\t", column, "\t");
            v.ids.append_key(buffer, scope, dst, e.dst, target, valid[e.dst]);
            format(buffer, "\tvalidated\t", source, "\t", rel.column, "\t", e.element, "\t", target, "\n");
            links++;
            if buffer.len >= 262144 { flush(); }
        }
    }
    flush(); print("projection\t", properties, "\t", links, "\t", skipped);
}

// Probe only literal client asset paths. No guessing extensions or deriving
// filenames from display names. Resolve all candidates with one bundle index.
fn assets(v: View&, node: i32) {
    let table = v.g.owner(node); let row = node - v.g.bases[table];
    v.with_table(table) { t =>
        var bytes = str(""); var paths: const u8[:][>..] = [];
        var columns: i32[>..] = []; var elements: i32[>..] = [];
        for c, column in t.columns {
            if c.kind != game::Kind.Text { continue; }
            let values, ok = t.values(row, c); if !ok { abort(c.name); }
            for i in values.count {
                let path, good = t.string_at(values.integer(i)); if !good { abort(c.name); }
                if !(starts_with(path, "Art/") || starts_with(path, "Audio/") || starts_with(path, "Metadata/") || starts_with(path, "Data/")) || !contains(path, '.') { continue; }
                if !storage::safe(path) { print("invalid_path\t", column, "\t", i); continue; }
                let at = bytes.len; bytes.append(path); paths.push(bytes[at..]);
                columns.push(column as i32); elements.push(i as i32);
            }
        }
        var index = storage::Index {};
        if paths.len > 0 && !storage::index_data(v.root, paths, index) { abort("asset index"); }
        for path, i in paths {
            var data: u8[>..] = []; var present = false;
            let ok = storage::load_checked(v.root, path, index, data, present);
            print("asset\t", columns[i], "\t", t.columns[columns[i]].name, "\t", elements[i], "\t", quoted(path), "\t", if ok { "readable" } else if present { "unreadable" } else { "missing" }, "\t", data.len);
        }
    };
}

// A single feature against the table costs one pass per column, not all
// possible column pairs. Nulls and malformed values are excluded pairwise.
fn mine(root: u8[:], specs: game::TableSpec[:], id: i64, a: u8[:][:]) {
    for spec in specs {
        if spec.name != a[6] { continue; }
        let options = game::candidates(spec.name, spec.name, id, "English");
        var index = storage::Index {};
        if !storage::index_data(root, options, index) { abort("invalid bundle index"); }
        for path in options {
            var data: u8[>..] = []; var present = false;
            if !storage::load_checked(root, path, index, data, present) { if present { abort(path); } continue; }
            let word = if ends_with(path, ".dat") { 4 } else { 8 };
            let fields = game::layout(spec.description, word); let t = game::open_dat(data, fields, word);
            if t.width == 0 { abort(path); }
            let c = required(t, a[7]); let x = profiling::categories(t, c);
            let costs = profiling::information_costs(t.count);
            print("build\t", id, "\t", a[2], "\t", game::layout_digest_for(id, a[2]));
            print("feature\t", path, "\t", t.count, "\t", c.name, "\t", if c.many { "length" } else { "value" });
            for field, column in fields {
                if field.name == c.name { continue; }
                let y = profiling::categories(t, field);
                let r = profiling::association(x, y, costs);
                let pair = r.rows == t.count && r.rows > 1 && r.pairs == r.rows && r.left < r.rows && r.right < r.rows;
                print("association\t", column, "\t", field.name, "\t", if field.many { "length" } else { "value" },
                    "\t", r.rows, "\t", r.left, "\t", r.right, "\t", r.pairs, "\t", pair, "\t", r.entropy, "\t", r.bits, "\t", r.gain,
                    "\t", r.forward.first, "\t", r.forward.second, "\t", r.reverse.first, "\t", r.reverse.second);
            }
            print("end\t", t.columns.len - 1); return;
        }
        abort("table unavailable");
    }
    abort("unknown table");
}

fn motif_report(v: View&, source: i64, target: i64) {
    let rows = v.inputs[source].rows;
    let patterns = v.g.motifs(source, rows, target);
    for p in patterns {
        let x = v.g.relations[p.left]; let y = v.g.relations[p.right];
        let first = words(v.specs[source].description); let second = words(v.specs[x.target].description);
        let a, _, found = split_once(first[x.column], ':'); let b, encoding, good = split_once(second[y.column], ':');
        print("motif\t", v.specs[source].name, "\t", a, "\t", v.specs[x.target].name, "\t", b, "\t", v.specs[target].name,
            "\t", p.sources, "\t", rows, "\t", p.paths, "\t", p.first - v.g.bases[source], "\t", if p.gap < 0 { -1 } else { (p.gap - v.g.bases[source]) as i64 });
    }
}

fn rank_related(v: View&, seed: i32, target: i64) {
    var scores: f64[>..] = [];
    let r = v.g.diffuse(seed, scores);
    print("diffusion\t", r.rounds, "\t", r.residual);
    var best: profiling::Candidate[20] = [profiling::Candidate {}; 20];
    for row in v.inputs[target].rows {
        let node = v.g.bases[target] + row as i32;
        if node == seed || scores[node] == 0.0 { continue; }
        let score = scores[node] / r.degree[node];
        if score <= best[19].score { continue; }
        var slot = 19;
        while slot > 0 && best[slot - 1].score < score { best[slot] = best[slot - 1]; slot--; }
        best[slot] = profiling::Candidate { node, score };
    }
    for entry in best {
        if entry.id < 0 { break; }
        print("related\t", v.label(entry.id as i32), "\t", entry.score, "\t", scores[entry.id], "\t", r.degree[entry.id]);
    }
}

fn observe_entity(v: View&, node: i32, timeline: profiling::Timeline&) {
    let table = v.g.owner(node); let spec = v.specs[table];
    v.with_table(table) { t =>
        let raw = storage::headers(spec.header); let parts = split(raw, 0);
        var nodes: json::Node[>..] = []; var decoded = str("");
        let fields, err = json::parse(parts[0], nodes, decoded); guard fields else { abort(err); }
        var column = 0;
        json::each(fields) { field =>
            let c = t.columns[column]; let row = node - v.g.bases[table];
            if prop(field, "key").len == 0 && c.kind != game::Kind.Ref && t.valid(row, c) {
                timeline.observe(str(c.name, "\t", c.encoding, "\t=", cell_json(t, row, c)));
            }
            column++;
        };
        var keyed:   bool[>..] = []; keyed.resize(v.g.heads.len, false);
        var checked: bool[>..] = []; checked.resize(v.inputs.len, false);
        v.g.each(node, false) { e =>
            let r = v.g.relations[e.rel]; let target = r.target;
            if !checked[target] {
                v.ids.mark_keys(keyed, v.g.bases[target], v.inputs[target].rows); checked[target] = true;
            }
            let c = t.columns[r.column];
            if keyed[e.dst] { timeline.observe(str(c.name, "\t", e.element, "\t", v.specs[target].name, ":", quoted(v.ids.identity(e.dst)))); }
            else { print("unresolved_history\t", c.name, "\t", e.element); }
        };
    };
}

// One round of typed neighbourhood refinement. Never include the source ID,
// source row, scalar hashes or self-table edges in the structural signature.
fn shapes(v: View&, table: i64, out: profiling::Shapes&) {
    var keyed:   bool[>..] = []; keyed.resize(v.g.heads.len, false);
    var checked: bool[>..] = []; checked.resize(v.inputs.len, false);
    let fields = words(v.specs[table].description);
    v.ids.mark_keys(keyed, v.g.bases[table], v.inputs[table].rows);
    for row in v.inputs[table].rows {
        let node = v.g.bases[table] + row as i32;
        var bytes = str(""); var parts: const u8[:][>..] = [];
        v.g.each(node, false) { e =>
            let rel = v.g.relations[e.rel]; let target = rel.target;
            if target != table {
                if !checked[target] {
                    v.ids.mark_keys(keyed, v.g.bases[target], v.inputs[target].rows); checked[target] = true;
                }
                if keyed[e.dst] {
                    let at = bytes.len;
                    format(bytes, fields[rel.column], "\t", e.element, "\t", v.specs[target].name, "\t", v.ids.identity(e.dst), "\n");
                    parts.push(bytes[at..]);
                }
            }
        };
        sort(parts) { x, y => compare(x, y) < 0 };
        var signature = str(""); for part in parts { signature.append(part); }
        out.add_shape(if keyed[node] { v.ids.identity(node) } else { "" }, signature);
    }
}
fn align_shapes(a: u8[:][:]) {
    if !source::valid_patch(a[7]) || !game::at_least(a[2], a[7]) || game::at_least(a[7], a[2]) { abort("expected older patch and client directory"); }
    var old = profiling::Shapes {}; var now = profiling::Shapes {};
    var prior: u8[:][>..] = []; prior.append(a[..7]); prior[2] = a[7]; prior[3] = a[8];
    run_profile(prior, null, old); run_profile(a[..7], null, now);
    var predicted = 0; var verified = 0; var agree = 0;
    for key, i in old.labels {
        let hit = old.match_shape(i, now); if hit < 0 { continue; }
        predicted++;
        if key.len > 0 && now.labels[hit].len > 0 {
            verified++; if key == now.labels[hit] { agree++; continue; }
        }
        print("structural_candidate\t", i, "\t", quoted(key), "\t", hit, "\t", quoted(now.labels[hit]));
    }
    print("shape_summary\t", a[6], "\t", old.labels.len, "\t", now.labels.len, "\t", predicted, "\t", verified, "\t", agree, "\t", old.labels.len - predicted);
}

fn replay_stat(a: u8[:][:], id: i64) {
    if !source::valid_patch(a[7]) || !game::at_least(a[2], a[7]) || game::at_least(a[7], a[2]) || !is_dir(a[8]) { abort("expected older patch and client directory"); }
    let prior = source::client_build(a[8], a[7]); if prior.failed { abort(prior.text); }
    let kind, key, found = split_once(a[6], ':'); let x, ok = parse_int(a[9]); let y, valid = parse_int(a[10]);
    if !found || kind != "Stat" || key.len == 0 || !ok || !valid || x == 0 || y == 0 || x < -2147483648 || x > 2147483647 || y < -2147483648 || y > 2147483647 { abort("expected Stat:ID and two nonzero int32 values"); }
    let paths = rule_paths(); var old = storage::Index {}; var now = storage::Index {};
    if !storage::index_data(a[8], paths, old) || !storage::index_data(a[3], paths, now) { abort("invalid bundle index"); }
    print("intervention\t", id, "\t", a[7], "\t", a[2], "\t", quoted(key), "\t", x, "\t", y);
    var count = 0;
    for path in paths {
        var before = game::Descriptions {}; var after = game::Descriptions {};
        if !read_rules(a[8], path, old, before) || !read_rules(a[3], path, now, after) { print("unavailable\t", path); continue; }
        var r = profiling::Replay {};
        if !r.replay(before, after, key, x, y) { print("unresolved\t", path); continue; }
        print("replay\t", path, "\t", quoted(r.old), "\t", quoted(r.value), "\t", quoted(r.rules), "\t", quoted(r.now));
        count++;
    }
    print("end\t", count, "\t", paths.len);
}
