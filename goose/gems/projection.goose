import std;
import game from "../game";
import storage from "../storage";

// The catalogues and description files live for the entire selection. The
// caller owns just one page's levels and translation evidence at a time.
struct GemResources {
    index: SkillIndex&,
    files: storage::Index&,
    book:  game::Descriptions&,
    links: game::Links&,
}

fn prepare_gems(plan: GemTablePlan&, d: GemData&, choices: GemChoice[:], resources: GemResources&, err: u8[>..]&) -> bool {
    if (any(choices) { it.gem >= 0 }) {
        if !plan.load_skills(d, choices, resources.index, err) { return false; }
        let s = skill_data(d, resources.index);
        return plan.prepare_skill_files(s, choices, resources.files, resources.book, resources.links, err);
    }
    // A client with only uncut items needs neither skill tables nor CSD files.
    var paths: u8[][>..] = [];
    let base = gem_table(d, "BaseItemTypes");
    for choice in choices { gem_paths(paths, base, choice.base); }
    gem_parents(paths);
    if !storage::index_data(d.root, paths[..], resources.files) { err.append("Cannot read gem index."); return false; }
    return true;
}

fn project_gem(s: SkillData&, pick: GemChoice, resources: GemResources&, page: SkillPage&, levels: GemLevels&, audit: GemAudit&) -> bool {
    if pick.gem < 0 { return uncut_page(s.client, resources.files, pick.base, page); }
    let book .= resources.book;
    let links .= resources.links;
    if !levels.join(s, pick, page.error) { return false; }
    let file = skill_file(s, pick.effect, book);
    if file < 0 { format(page.error, "Missing description file for ", gem_text(s.effects, pick.effect, "Id")); return false; }
    var expected: u8[>..] = [];
    if !skill_header(page, s, pick, levels, resources.files, links, expected) { return false; }
    var samples = SkillSamples {};
    var evidence = StatEvidence {};
    if !sample_stats(s, levels, samples, evidence, page.error) { return false; }
    let visible = samples.rows[levels.first - 1..levels.visible];
    if !gem_mechanics(s, pick, levels, page.progression, page.bytes, page.error)
        || !primary_stats(page, book, file, links, samples.rows[..], levels)
        || !skill_quality(page, s, pick, book, links, visible) { return false; }
    if levels.visible == 0 { page.note_stat(page.warnings, str(gem_value(page.fields, "name"), ": no primary stat-set level 1; exporting without progression.")); }
    else if !skill_sections(page, s, pick, levels, book, links, visible) { return false; }
    if !page.pack() { return false; }
    audit.check_skill(s, pick, levels, page);
    audit.check_description(page.fields, expected);
    audit.check_vectors(evidence);
    return true;
}
