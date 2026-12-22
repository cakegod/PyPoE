import std;
import os;
import storage from "./storage";
import game from "./game";
import gem_source_json;
import gem_article;

fn gem_inspect(client: GemBuild&, query: u8[:], options: GemArguments&, article: u8[:], target: u8[:], quiet: bool) {
    var tables = storage::Index {};
    var plan = GemTablePlan { tables };
    var data = GemData { client.root, client.build, client.lang };
    var err:     u8[>..]        = [];
    var choices: GemChoice[>..] = [];
    var skipped = 0;
    if !plan.gem_catalogue(data, err, options.article.len == 0) || !select_gems(data, query, "", choices, skipped, err, true) { fail(err); }
    var index = SkillIndex {};
    var archive = GemArchive {};
    let reader = ArchiveReader { plan, data, archive, index, err };
    if !capture_source(reader, choices[0].base) { fail(err); }
    let raw = source_json(archive);
    let digest = content_digest(raw);
    let manifest = str(client.root, "/manifest.json");
    var review: u8[>..] = [];
    var render_index = SkillIndex {};
    var files = storage::Index {};
    var book = game::Descriptions {};
    var links = game::Links {};
    let resources = GemResources { render_index, files, book, links };
    if options.article.len > 0 {
        var error: u8[>..] = [];
        let base = gem_table(data, "BaseItemTypes");
        let id = gem_text(base, choices[0].base, "Id");
        if id.len == 0 { fail("Missing base item reference ID"); }
        var variants: GemChoice[>..] = [];
        var excluded = 0;
        if !select_gems(data, id, "", variants, excluded, error) || variants.len != 1 {
            fail("Expected one supported Item export for this gem; source-only review is available");
        }
        if !plan.prepare_gems(data, variants, resources, error) { fail(error); }
        let projection = skill_data(data, render_index);
        var levels = GemLevels {};
        var page = SkillPage {};
        var audit = GemAudit {};
        if !project_gem(projection, variants[0], resources, page, levels, audit) { fail(page.error); }
        var report = ReportJson { review };
        report.compare_item(article, options.revision, page, id);
    }
    let legacy = target == "-" && legacy_stdout();
    publish([0], target, false, quiet) { row, label, out =>
        var j = ReportJson { out };
        j.object() {
            if review.len > 0 { j.nested_json("article", review); }
            j.prop("bundle_index_sha256", client.digest);
            if file_exists(manifest) { j.prop("fetch_manifest_sha256", index_digest(manifest)); }
            j.prop("language", client.lang);
            j.prop("patch", client.build);
            j.prop("pypoe_version", embed_file("../.cache/goose/pypoe-version"));
            j.prop("report_version", 1);
            j.nested_json("source", raw);
            j.prop("source_sha256", digest);
        };
        if legacy {
            var escaped: u8[>..] = [];
            ascii_json(escaped, out);
            out.clear(); out.append(escaped);
        }
    };
}
