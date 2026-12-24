import json;
import std;
import dictionary;
import binary;
import batch;

struct MapOptions { kind: const u8[:] = "item", series: const u8[:] = "", by_id: bool = false, images: const u8[:] = "" }
struct MapItem { base: i64, tier: i64, level: i64, area: const u8[:], unique: const u8[:], series: const u8[:] }
struct AtlasArea { order: i64, id: const u8[:], tier: i64 }
fn off_atlas(id: u8[:]) -> bool {
    let prefix = "Metadata/Items/Maps/MapWorlds";
    if !starts_with(id, prefix) { return false; }
    for key in split("Chimera Hydra Minotaur Phoenix VaalTemple HarbingerLow HarbingerMid HarbingerHigh HarbingerUber Trialmaster Sanctuary Citadel Fortress Abomination Ziggurat CourtyardOfWasting ChambersOfImpurity TheatreOfLies SynthesisedWorld", ' ') { if key == id[prefix.len..] { return true; } }
    return false;
}
fn map_column(id: u8[:]) -> u8[>..] {
    let aliases = ["Scourge", "Kalandra", "Ancestor", "Secrets", "Mirage", "Abyssal"];
    for key, i in ["Hellscape", "Lake", "Ancestral", "Mercenaries", "Faridun", "Deepwater"] { if id == key { return str(aliases[i], "Tier"); } }
    return str(id, "Tier");
}
fn map_metadata_batch(root: u8[:], build: u8[:], lang: u8[:], name: u8[:], job: BatchPages&) {
    var none: const u8[:][>..] = [];
    var request = WikiRequest { "map", 1, none[..], none[..], none[..], none[..], "", false };
    var options = MapOptions { kind: if name == "atlas-nodes" { "atlas" } else { "series" } };
    var drafts = Drafts { [], [] }; var art = Drafts { [], [] };
    map_export(root, build, lang, request, options, false, drafts, art);
    for draft in drafts.pages { job.add_batch_entry(draft.out, draft.body, draft.hold, false); }
}

fn map_data_page(list: Rows&, out: Drafts&, file: u8[:], route: u8[:]) {
    close_rows(list); module_page(out, true, file, route, list.body);
}

fn map_item_batch(root: u8[:], build: u8[:], lang: u8[:], job: BatchPages&) {
    let none: const u8[:][] = [];
    var r = WikiRequest { "map", 1, none, none, none, none, "", true };
    var m = MapOptions {}; var unused = Drafts { [], [] }; var art = Drafts { [], [] };
    map_export(root, build, lang, r, m, false, unused, art, job);
}

fn map_export(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, m: MapOptions&, lua: bool, out: Drafts&, art: Drafts&, job: BatchPages? = null) {
    let catalogue = m.kind == "series"; let atlas = m.kind == "atlas";
    if catalogue && m.series.len > 0 { usage("map export", "--kind series does not take a series selector"); }
    if m.kind != "item" && (r.every || r.names.len > 0) { usage("map export", "Names and --all select map items only"); }
    if m.kind == "item" && r.every == (r.names.len > 0) { usage("map export", "Choose map names or --all"); }
    let names = ["MapSeries", "BaseItemTypes", "Maps", "MapSeriesTiers", "WorldAreas", "MapKeys", "MapTiers"];
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var loaded: game::Table[>..] = [];
    wiki_tables(root, build, lang, 1, names[..if catalogue { 1 } else { names.len }], 1, data, fields, loaded);
    let series = loaded[0]; var selected = -1; var boundary = series.count; var matches: u8[>..] = [];
    var list = rows(true);
    for i in series.count {
        let id = text_at(series, i, "Id"); let name = text_at(series, i, "Name");
        if catalogue {
            begin_row(list); raw_field(list, "ordinal", str(i + 1)); string_field(list, "id", id); string_field(list, "name", name); end_row(list); continue;
        }
        if map_column(id) == "MirageTier" { boundary = min(boundary, i); }
        if m.series.len == 0 { selected = i; }
        else if m.series == (if m.by_id { id[..] } else { name[..] }) { comma(matches, id); selected = i; }
    }
    if catalogue { map_data_page(list, out, "map_series", "Atlas/map series"); return; }
    if selected < 0 { fail(str("Unknown map series '", m.series, "'. List series with 'pypoe map export --kind series'.")); }
    if contains(matches, ',') { fail(str("Ambiguous map series '", m.series, "'. Choose a --series-id: ", matches)); }
    let id = text_at(series, selected, "Id"); let name = text_at(series, selected, "Name");
    let gen = if id == "Map" { 1 } else if id == "Map2" { 2 } else if id == "MapAtlas" { 3 } else { 4 };
    if atlas && gen < 4 { fail(str("No Atlas node data for legacy map series ", name, ".")); }
    if atlas && selected == series.count - 1 { current_atlas(root, build, lang, id, loaded[1], loaded[4], m.images.len > 0, out, art); return; }
    let keys = !atlas && selected >= boundary;
    let base = loaded[1]; let maps = if keys { loaded[5] } else { loaded[2] }; let tiers = loaded[3]; let areas = loaded[4]; let levels = loaded[6];
    let tier_col = tiers.column(map_column(id));
    var tier_rows = dictionary<i64, i64> {}; for i in tiers.count { tier_rows.insert(reference(tiers, i, "MapsKey"), i); }
    var wanted = dictionary<const u8[:], bool> {}; for term in r.names { wanted.insert(term, false); }
    var items: MapItem[>..] = []; var nodes: AtlasArea[>..] = []; var strings: u8[>..] = [];
    for i in maps.count {
        if !keys && integer_at(maps, i, "MapGeneration") != gen { continue; }
        let row = reference(maps, i, if keys { "BaseItemType" } else { "BaseItemTypesKey" });
        let item_id = text_at(base, row, "Id"); if item_id == "Metadata/Items/Maps/MapAtlasShapersRealm" || item_id == "Metadata/Items/Maps/MapWorldsShapersRealm" { continue; }
        let label = text_at(base, row, "Name"); if r.names.len > 0 && !wanted.contains(label) { continue; }
        var tier = integer_at(maps, i, if keys { "MapTier" } else { "Tier" });
        if !keys && gen == 4 {
            let idx = tier_rows.get(i); guard idx else { continue; }
            tier = linked(tiers, idx, tier_col);
            if tier == 0 && off_atlas(item_id) {
                for col in tiers.columns { if col.offset >= tier_col.offset { break; } if ends_with(col.name, "Tier") { let prior = linked(tiers, idx, col); if prior > 0 { tier = prior; } } }
            }
            if tier <= 0 { continue; }
        }
        if r.names.len > 0 { wanted.update(retain(strings, label), true) { it = true; }; }
        var level = 67 + tier;
        var area: const u8[:] = strings[..0]; var unique: const u8[:] = strings[..0];
        if keys {
            level = 0;
            for k in levels.count { if integer_at(levels, k, "Tier") == tier { level = integer_at(levels, k, "Level"); break; } }
            if level == 0 { fail(str("Missing map tier ", tier)); }
        } else {
            let a = reference(maps, i, "Regular_WorldAreasKey"); let b = reference(maps, i, "Unique_WorldAreasKey");
            if a >= 0 { area = retain(strings, text_at(areas, a, "Id")); }
            if b >= 0 { unique = retain(strings, text_at(areas, b, "Id")); }
        }
        if atlas {
            if area.len > 0 { nodes.push(AtlasArea { i, area, tier }); } if unique.len > 0 { nodes.push(AtlasArea { i, unique, tier }); }
        } else { items.push(MapItem { row, tier, level, area, unique, name[..] }); }
    }
    for term in r.names { let found = wanted.get(term); guard found else { fail("Invalid selection."); } if !found { fail(str("No matching map in series '", name, "': '", term, "'")); } }
    if atlas {
        sort(nodes) { a, b => if a.id == b.id { a.order < b.order } else { compare(a.id, b.id) < 0 } };
        for node in nodes { begin_row(list); string_field(list, "series_id", id); string_field(list, "area_id", node.id); raw_field(list, "tier_0", str(node.tier)); end_row(list); }
        map_data_page(list, out, str("atlas_nodes_", filename(id)), str("Atlas/nodes_", id)); return;
    }
    if items.len == 0 { fail(str("No matching map in series '", name, "'")); }
    let unfiltered = item_filter("", "");
    if job {
        equipment_rows(root, build, lang, r, false, items[..], false, art, unfiltered, unfiltered) { item, kind, item_id, body, hold, mapping =>
            let label = map_label(item_id, item);
            let title = if keys { str(label) } else { str("Map:", label, " (", name, ")") };
            add_batch_entry(job, title, body, hold, false);
        };
    } else {
        equipment(root, build, lang, r, lua, out, items[..], m.images.len > 0, art, unfiltered, unfiltered);
    }
}
fn dds(root: u8[:], source: u8[:]) -> u8[>..] {
    var path = str(source); var seen = dictionary<const u8[:], bool> {}; var paths: u8[>..] = [];
    for depth in 64 {
        if !storage::safe(path) { fail("Invalid DDS path."); }
        if seen.contains(path) { fail(str("Cyclic DDS alias: ", path)); }
        seen.insert(retain(paths, path), true);
        var raw: u8[>..] = [];
        if !storage::extract(root, path, raw) { fail(str("Cannot read ", path)); }
        if starts_with(raw, "*") { path.clear(); path.append(raw[1..]); continue; }
        if starts_with(raw, "DDS ") { return raw; }
        var decoded: u8[>..] = []; let size, ok = binary::read_u32le(raw, 0);
        if !ok || !storage::brotli(raw[4..], size, decoded) || !starts_with(decoded, "DDS ") { fail(str("Invalid brotli DDS: ", path)); }
        return decoded;
    }
    fail("Too many DDS aliases."); return str("");
}
fn map_label(id: u8[:], name: u8[:]) -> u8[>..] {
    let labels = ["Low Tier", "Mid Tier", "High Tier", "Max Tier"];
    for suffix, i in ["HarbingerLow", "HarbingerMid", "HarbingerHigh", "HarbingerUber"] { if ends_with(id, suffix) { return str(name, " (", labels[i], ")"); } }
    return str(name);
}
fn precomposed(id: u8[:]) -> bool {
    return ends_with(id, "MapWorldsSynthesisedWorld") || ends_with(id, "MapWorldsTrialmaster") || ends_with(id, "MapKeyVaalTemple") || find(id, "MapWorldsHarbinger") >= 0 || find(id, "MapAtlasHarbinger") >= 0;
}
fn map_icon(id: u8[:], name: u8[:], series: u8[:]) -> u8[>..] {
    if precomposed(id) { return map_label(id, name); }
    return str(name, " (", series, ")");
}
fn atlas_links(list: Rows&, key: u8[:], refs: game::Cells, target: game::Table&) {
    if refs.count == 0 { return; }
    var s = str("{"); let id = target.column("Id");
    for i in refs.count { if i > 0 { s.append(",\n"); } json::format_string(s, field_text(target, refs.integer(i), id)); }
    s.push('}'); raw_field(list, key, s);
}
fn current_atlas(root: u8[:], build: u8[:], lang: u8[:], id: u8[:], base: game::Table&, areas: game::Table&, images: bool, out: Drafts&, art: Drafts&) {
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var loaded: game::Table[>..] = [];
    let names = ["AtlasNode", "AtlasRegions"]; wiki_tables(root, build, lang, 1, names[..], 2, data, fields, loaded);
    let nodes = loaded[0]; var list = rows(true);
    for i in nodes.count {
        let key = text_at(nodes, i, "Id"); begin_row(list); string_field(list, "id", key);
        let area = reference(nodes, i, "Area2"); if area >= 0 { string_field(list, "area_id", text_at(areas, area, "Id")); }
        let tier = integer_at(nodes, i, "Tier"); if tier > 0 { raw_field(list, "tier_0", str(tier)); }
        atlas_links(list, "connections", list_at(nodes, i, "Connections"), nodes);
        if integer_at(nodes, i, "NotOnAtlas") != 0 { raw_field(list, "is_off_atlas", "true"); }
        atlas_links(list, "div_cards", list_at(nodes, i, "DivCards"), base);
        let region = reference(nodes, i, "Region"); if region >= 0 { string_field(list, "region_id", text_at(loaded[1], region, "Id")); }
        string_field(list, "series_id", id); end_row(list);
        if images { let path = text_at(nodes, i, "Node_DDSFile"); if path.len > 0 { page(art, str(filename(key), ".dds"), dds(root, path)); } }
    }
    map_data_page(list, out, str("atlas_nodes_", filename(id)), str("Atlas/nodes_", id));
}
