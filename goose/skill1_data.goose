import std;
import dictionary;
import formats from "./formats";
import game from "./game";
import storage from "./storage";

// A single vocabulary and index serve standalone Skills and embedded gem item
// fields. No Python records, temporary JSON or per-effect client re-opening.
const skill1_tables = ["GrantedEffects", "ActiveSkills", "GrantedEffectStatSets", "GrantedEffectsPerLevel", "GrantedEffectStatSetsPerLevel", "GrantedEffectQualityStats", "ItemClasses", "Stats", "CostTypes", "SkillGems", "GemEffects", "ItemExperiencePerLevel"];
struct Skill1Context {
    root:      const u8[:], lang: const u8[:], t: game::Table[:], axes: Skill1Axes&, origins: Skill1Origins&,
    filters:   formats::StatFilters&, file_index: storage::Index&, book: game::Descriptions&, links: game::Links&,
    qualities: game::RowLinks&, stat_names: const u8[:][:],
}
fn with_skill1<Use>(root: u8[:], build: u8[:], lang: u8[:]) {
    let filter_path = "Metadata/StatDescriptions/skillpopup_stat_filters.txt";
    var filters = formats::StatFilters {};
    {
        var raw = str(""); if !storage::extract(root, filter_path, raw) { fail("Cannot read the PoE 1 skill popup stat filter."); }
        let reason = formats::read_filters(raw, filters); if reason.len > 0 { fail(reason); }
    }
    var paths: u8[][>..] = [];
    for key in skill1_tables { paths.push(item_path(1, lang, key)); }
    if lang != "English" { for key in skill1_tables { paths.push(item_path(1, "English", key)); } }
    var csds = dictionary<const u8[:], bool> {};
    fn want(key: const u8[:]) {
        if csds.contains(key) { return; }
        csds.insert(key, true);
        paths.push(if starts_with(key, "Metadata/") { str(key) } else { csd_path(true, key) });
    }
    for key in ["skill_stat_descriptions.csd", "gem_stat_descriptions.csd", "stat_descriptions.csd"] { want(key); }
    filters.skills.each() { _, f => want(f.path); };
    var idx = storage::Index {}; if !storage::index_data(root, paths[..], idx) { fail("Cannot index PoE 1 skill sources."); }
    var data = str(""); var cols: game::Column[>..] = []; var t: game::Table[>..] = [];
    wiki_tables_from_index(root, build, lang, 1, skill1_tables, skill1_tables.len, idx, data, cols, t);
    var axes = Skill1Axes {}; init_skill1_axes(axes, t[0], t[2], t[3], t[4]);
    var origins = Skill1Origins {}; skill1_origins(origins, t[0], t[10], t[9], t[11]);
    var quality = game::RowLinks {}; quality.build(t[0].count, t[5], "GrantedEffectsKey");
    var names: const u8[:][>..] = []; var ids = str(""); let col = t[7].column("Id");
    for i in t[7].count { names.push(retain(ids, field_text(t[7], i, col))); }
    var book = game::Descriptions {}; var links = game::Links {};
    let ctx = Skill1Context { root, lang, t[..], axes, origins, filters, idx, book, links, quality, names[..] };
    Use(ctx);
}
fn skill1_csd(c: Skill1Context&, effect: i64, err: u8[>..]&) -> i64 {
    let active = reference(c.t[0], effect, "ActiveSkill");
    var name = str("gem_stat_descriptions.csd");
    if active >= 0 {
        let base = reference(c.t[1], active, "TransfigureBase");
        let id = text_at(c.t[1], if base >= 0 { base } else { active }, "Id");
        let f = c.filters.skills.get(id);
        name = if f { str(f.path) } else { str("skill_stat_descriptions.csd") };
    }
    let full = if starts_with(name, "Metadata/") { str(name) } else { csd_path(true, name) };
    return read_stat_file(c.book, c.root, full, c.lang, c.file_index, err);
}
