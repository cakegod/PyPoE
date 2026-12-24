import std;
import os;
import json;
import binary;
import dictionary;

let COVER_ROOT = "Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage/GemHoverImage";

fn art_stem(text: u8[:]) -> u8[>..] {
    var out: u8[>..] = []; var replacing = false;
    for c in text {
        if c < 32 || contains("<>:\"/\\|?*#[]{}", c) {
            if !replacing { out.push('_'); }
            replacing = true;
        } else { out.push(c); replacing = false; }
    }
    var a = 0; var b = out.len;
    while a < b && contains(" .", out[a]) { a++; }
    while b > a && contains(" .", out[b - 1]) { b--; }
    if a == b { fail("Gem has no usable filename."); }
    return str(out[a..b]);
}

root struct ArtPlan {
    bytes:   u8[>..]          = [],
    paths:   const u8[:][>..] = [],
    outputs: ArtOutput[>..]   = [],
}
struct ArtOutput {
    paths: const u8[:][:], name: const u8[:], role: const u8[:], owner: const u8[:], main: bool,
}
fn candidate(plan: ArtPlan&, path: u8[:]) {
    if path.len > 0 { plan.paths.push(retain(plan.bytes, path)); }
}
fn output_art(plan: ArtPlan&, start: i64, stem: u8[:], file: u8[:], role: u8[:], owner: u8[:], main_effect: bool) {
    if start < plan.paths.len {
        plan.outputs.push(ArtOutput { plan.paths[start..], retain(plan.bytes, str(stem, file)),
            retain(plan.bytes, role), retain(plan.bytes, owner), main_effect });
    }
}
fn slash_after(path: u8[:]) -> i64 {
    var i = 0;
    for c, n in path { if c == '/' { i = n + 1; } }
    return i;
}
fn cover_art(plan: ArtPlan&, id: u8[:]) {
    if gem_identifier(id, false) { plan.candidate(str(COVER_ROOT, id, ".dds")); }
}
fn effect_art(plan: ArtPlan&, stem: u8[:], base_id: u8[:], effect: u8[:], active_id: u8[:], icon: u8[:], primary: bool) {
    let name = if primary { str(stem) } else { art_stem(str(stem, " (", effect, ")")) };
    let start = plan.paths.len;
    if icon.len > 0 {
        let i = slash_after(icon); plan.candidate(str(icon[..i], "4k/", icon[i..])); plan.candidate(icon);
    }
    plan.output_art(start, name, " skill icon.png", "icon", effect, primary);
    let at = plan.paths.len;
    let base = base_id[slash_after(base_id)..];
    if primary && starts_with(base, "SkillGem") { plan.cover_art(base["SkillGem".len..]); }
    let ids: const u8[:][2] = [active_id, effect];
    for id in ids {
        plan.cover_art(id);
        if ends_with(id, "Player") { plan.cover_art(id[..id.len - "Player".len]); }
    }
    plan.output_art(at, name, " skill cover.png", "cover", effect, primary);
}

root struct GemPackage {
    stage:  const u8[:], output: const u8[:], client: GemBuild&, download: bool = false,
    quiet:  bool                                                                = false, remaining: i64 = 536870912,
    names:  dictionary<const u8[:], bool>                                       = dictionary<const u8[:], bool> {},
    images: dictionary<const u8[:], const u8[:]>                                = dictionary<const u8[:], const u8[:]> {},
    bytes:  u8[>..]                                                             = [], manifest: u8[>..] = [],
}

fn package_bytes(pkg: GemPackage&, path: u8[:], index: storage::Index&, raw: u8[>..]&) {
    if !storage::safe(path) { fail(str("Invalid texture path: ", path)); }
    let entry = index.entries.get(storage::key(path, index.seed));
    guard entry else { fail(str("Texture not found in pinned index: ", path)); }
    if entry.bundle < 0 { fail(str("Texture not found in pinned index: ", path)); }
    let name = str(index.bundle_name(entry.bundle), ".bundle.bin");
    var region = storage::Region { 0, 0 };
    if storage::bundle_source(pkg.client.root, name, region) != 0 {
        if !storage::load(pkg.client.root, path, index, raw) { fail(str("Unreadable bundle ", name, " for ", path)); }
        return;
    }
    if !pkg.download { fail(str("Missing cached bundle Bundles2/", name, " for ", path)); }
    let file = str(pkg.stage, "/bundle-", entry.bundle);
    if !file_exists(file) {
        var req = CacheRequest { 2, pkg.client.build };
        let size = fetch_part(file, req, name, pkg.remaining, 0);
    }
    var b = storage::Bundle {};
    if !storage::open_bundle(file, storage::Region { 0, 0x7fffffffffffffff }, b)
        || !storage::read_span(file, b, entry.offset, entry.size, raw) { fail(str("Unreadable bundle ", name, " for ", path)); }
}
fn package_dds(pkg: GemPackage&, initial: u8[:], first: storage::Index&) -> u8[>..] {
    var seen = dictionary<const u8[:], bool> {}; var names: u8[>..] = []; var path = str(initial);
    for depth in 64 {
        if seen.contains(path[..]) { fail(str("Cyclic DDS alias: ", path)); }
        seen.insert(retain(names, path), true);
        var raw: u8[>..] = [];
        if depth == 0 { pkg.package_bytes(path, first, raw); } else {
            var next = storage::Index {};
            if !storage::index_data(pkg.client.root, [path[..]], next) { fail("Cannot read gem artwork index."); }
            pkg.package_bytes(path, next, raw);
        }
        if starts_with(raw, "*") { path.clear(); path.append(raw[1..]); continue; }
        if starts_with(raw, "DDS ") { return raw; }
        var expanded: u8[>..] = []; let size, ok = binary::read_u32le(raw, 0);
        if !ok || !storage::brotli(raw[4..], size, expanded) || !starts_with(expanded, "DDS ") { fail(str("Invalid brotli DDS: ", path)); }
        return expanded;
    }
    fail("Too many DDS aliases."); return str("");
}
fn nullable_art_text(out: u8[>..]&, value: u8[:]) {
    if value.len > 0 { json::format_string(out, value); } else { out.append("null"); }
}
fn package_images(pkg: GemPackage&, plan: ArtPlan&, stem: u8[:], page: SkillPage&) {
    var index = storage::Index {};
    if !storage::index_data(pkg.client.root, plan.paths[..], index) { fail("Cannot read gem artwork index."); }
    var count = 0;
    for art in plan.outputs {
        var path: u8[>..] = [];
        for candidate in art.paths {
            let found = index.entries.get(storage::key(candidate, index.seed));
            if found && found.bundle >= 0 { path.append(candidate); break; }
        }
        if path.len == 0 {
            if art.role == "inventory_icon" && !pkg.quiet { write_stderr(str("Inventory texture is not in this build's index: ", art.paths[0], "\n")); }
            continue;
        }
        let key = folded(art.name); let before = pkg.images.get(key);
        if before {
            if before != path { fail(str("Multiple textures map to ", art.name)); }
        } else {
            let raw = pkg.package_dds(path, index);
            var tex = formats::Texture {};
            let decode = formats::decode_dds(tex, raw); if decode.len > 0 { fail(str(decode, ": ", path)); }
            let saved = formats::write_png(tex, str(pkg.output, "/images/", art.name)); if saved.len > 0 { fail(str(saved, ": ", art.name)); }
            pkg.images.insert(retain(pkg.bytes, key), retain(pkg.bytes, path));
        }
        if count > 0 { pkg.manifest.push(','); }
        count++; pkg.manifest.append("{\"file\":"); json::format_string(pkg.manifest, str("images/", art.name));
        pkg.manifest.append(",\"game_path\":"); json::format_string(pkg.manifest, path);
        pkg.manifest.append(",\"role\":"); json::format_string(pkg.manifest, art.role);
        pkg.manifest.append(",\"effect\":"); nullable_art_text(pkg.manifest, art.owner); pkg.manifest.push('}');
        if art.main {
            let key = if art.role == "icon" { "skill_icon" } else if art.role == "cover" { "skill_card_cover" } else { "inventory_icon" };
            let value = if art.role == "cover" { art.name } else { stem };
            var updated = false;
            for &f in page.fields {
                if f.key == key { f.value = retain(page.bytes, value); updated = true; break; }
            }
            if !updated { page.field(key, value); }
        }
    }
}
fn package_variant(pkg: GemPackage&, s: SkillData&, pick: GemChoice, visual: game::Table&, page: SkillPage&, review: bool) {
    let name = gem_value(page.fields, "name"); let variant = gem_value(page.fields, "gem_effect_id");
    let effect = gem_value(page.fields, "skill_id"); let base = gem_table(s.client, "BaseItemTypes");
    let metadata = gem_text(base, pick.base, "Id");
    let label = art_stem(name);
    let stem = if pkg.names.contains(folded(str(label, ".wiki"))) { art_stem(str(label, " (", effect, ")")) } else { str(label) };
    let file = str(stem, ".wiki"); let key = folded(file);
    if pkg.names.contains(key) { fail(str("Multiple gem variants map to ", file)); }
    pkg.names.insert(retain(pkg.bytes, key), true);
    if pkg.manifest.len == 0 {
        pkg.manifest.append("{\"build\":"); json::format_string(pkg.manifest, pkg.client.build);
        pkg.manifest.append(",\"bundle_index_sha256\":"); json::format_string(pkg.manifest, pkg.client.digest);
        pkg.manifest.append(",\"metadata_id\":"); json::format_string(pkg.manifest, metadata);
        pkg.manifest.append(",\"gem_format\":\"numbered\",\"variants\":[");
    } else { pkg.manifest.push(','); }
    pkg.manifest.append("{\"infobox\":"); json::format_string(pkg.manifest, file);
    pkg.manifest.append(",\"variant\":"); nullable_art_text(pkg.manifest, variant);
    pkg.manifest.append(",\"effect\":"); nullable_art_text(pkg.manifest, effect);
    format(pkg.manifest, ",\"status\":\"", if review { "review" } else { "checked" }, "\",\"images\":[");
    var plan = ArtPlan {};
    let id = gem_ref(base, pick.base, "ItemVisualIdentity");
    if id >= 0 {
        if id >= visual.count { fail("Invalid or unavailable ItemVisualIdentity reference."); }
        plan.candidate(gem_text(visual, id, "DDSFile"));
        plan.output_art(0, stem, " inventory icon.png", "inventory_icon", "", true);
    }
    if pick.variant >= 0 {
        fn effect_row(row: i64, primary: bool) {
            if row < 0 || row >= s.effects.count { fail("Invalid GrantedEffect reference."); }
            let active = gem_ref(s.effects, row, "ActiveSkill");
            if active < 0 { return; }
            if active >= s.active.count { fail("Invalid ActiveSkill reference."); }
            plan.effect_art(stem, metadata, gem_text(s.effects, row, "Id"), gem_text(s.active, active, "Id"), gem_text(s.active, active, "Icon_DDSFile"), primary);
        }
        effect_row(pick.effect, true);
        let more, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects");
        if ok { for i in more.count { if !more.missing(i) { effect_row(more.integer(i), false); } } }
    }
    pkg.package_images(plan, stem, page);
    pkg.manifest.append("]}");
    if !write_file(str(pkg.output, "/", file), str(wiki_gem(page), "\n")) { fail(str("Cannot write ", file)); }
}
fn gem_package(client: GemBuild&, query: u8[:], effect: u8[:], target: u8[:], quiet: bool, debug: bool, download: bool) {
    check_output(target);
    if client.digest.len != 64 { fail("Gem packages need the pinned build's Bundles2 index."); }
    let stage = stage_root(target); let output = str(stage, "/package");
    if !make_dir(output) || !make_dir(str(output, "/images")) { fail("Cannot stage gem package."); }
    var vbytes: u8[>..] = []; var cols: game::Column[>..] = []; var vis: game::Table[>..] = [];
    wiki_tables(client.root, client.build, client.lang, 2, ["ItemVisualIdentity"], 0, vbytes, cols, vis);
    var pkg = GemPackage { stage, output, client, download, quiet };
    selected_gem_pages(client, query, effect, quiet, debug) { data, pick, page, audit, label =>
        pkg.package_variant(data, pick, vis[0], page, audit.reasons.len > 0);
        if audit.reasons.len > 0 { write_stderr(str("Review ", review_text(str(label, " · ", audit.reasons)), "\n")); }
    };
    if pkg.manifest.len == 0 { fail("No generated gem variants."); }
    pkg.manifest.append("]}\n");
    if !write_file(str(output, "/manifest.json"), pkg.manifest) { fail("Cannot write gem package manifest."); }
    if publish_new(terminated(output), terminated(target)) != 0 { fail(str("Cannot publish gem package to ", target)); }
    cleanup_tables(); if !quiet { write_stderr(str("Gem package: ", target, "\n")); }
}
