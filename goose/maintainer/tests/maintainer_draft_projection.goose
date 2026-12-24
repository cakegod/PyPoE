import maintainer from "..";
import source from "../../source";
import profiling from "../../profiling";
import game from "../../game";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import std;
import testing from "../../../tools/vendor/goose-test/testing";
fn test_draft_projection(t: Test&) {
    let gem = "{{Item\n|base_item_id=Metadata/Items/Gems/F\n|gem_effect_id=Variant\n|class_id=Active Skill Gem\n|skill_id=Fire\n|gem_tier=3\n|static_cost_types=Mana,Life\n|level1_cost_amounts=3,4\n|static_stat1_id=damage_+%\n|static_stat1_value=4\n}}";
    let pin = source::sha256_hex(gem); let c = maintainer::DraftCapture { "gem", "1.0.0.1", pin, 1 }; var f = profiling::Facts {}; var rows = str("");
    t.truth(maintainer::project_drafts(gem, c, f, rows, source::sha256_hex));
    t.truth(find(f.rows, "Gem:Metadata/Items/Gems/F#Variant\tdraft skill\tSkill:Fire\n") >= 0);
    t.truth(find(f.rows, "draft static_stat1_id\tStat:damage_+%\n") >= 0);
    t.truth(find(rows, str("gem_tier\t\"3\"\tgem\t1.0.0.1\t", pin, "\t1\tdeclared_export")) >= 0);
    fn reject(raw: u8[:], topic: u8[:], count: i64 = 1) {
        let sha = source::sha256_hex(raw); let cap = maintainer::DraftCapture { topic, "1.0.0.1", sha, count };
        var facts = profiling::Facts {}; var out = str("");
        t.is_false(maintainer::project_drafts(raw, cap, facts, out, source::sha256_hex)); t.equal(facts.rows.len, 0); t.equal(out.len, 0);
    }
    reject(str(gem, "\n\n", gem), "gem", 2);
    reject(gem, "gem", 2);
    reject("{{Item\n|metadata_id=Metadata/Items/Gems/F\n|base_item_id=Metadata/Items/Gems/F\n|gem_effect_id=Variant\n|class_id=Active Skill Gem\n|skill_id=Fire\n}}", "gem");
    reject("{{Item\n|metadata_id=Metadata/Items/Gems/F\n|gem_effect_id=Variant\n|class_id=Active Skill Gem\n|skill_id=Fire\n|static_cost_types=Mana,Life\n|level1_cost_amounts=3\n}}", "gem");
    reject("{{Mod\n|id=ModA\n|stat1_id=damage\n|stat1_min=99\n|stat1_max=1\n}}", "mod");
    let mod = "{{Mod\n|id=ModA\n|stat1_id=damage\n|stat1_min=1\n|stat1_max=9\n|granted_effect1_id=Effect\n|granted_effect1_level=1\n}}";
    let hash = source::sha256_hex(mod); var mf = profiling::Facts {}; var mr = str("");
    t.truth(maintainer::project_drafts(mod, maintainer::DraftCapture { "mod", "1.0.0.1", hash, 1 }, mf, mr, source::sha256_hex));
    t.truth(find(mf.rows, "Modifier:ModA\tdraft granted_effect1_id\tSkill:Effect\n") >= 0);
}
fn test_variant_binding(t: Test&) {
    let old = "{{Item\n|metadata_id=Metadata/Items/Gems/F\n|class_id=Active Skill Gem\n|skill_id=Fire\n|gem_effect_id=Variant\n|gem_tier=1\n}}";
    let now = "{{Item\n|base_item_id=Metadata/Items/Gems/F\n|class_id=Active Skill Gem\n|skill_id=Fire\n|gem_effect_id=Variant\n|gem_tier=2\n}}";
    let a = source::sha256_hex(old); let b = source::sha256_hex(now);
    var before = maintainer::VariantIndex {}; var after = maintainer::VariantIndex {};
    t.truth(maintainer::variant_index(before, old, maintainer::DraftCapture { "gem", "1.0.0.1", a, 1 }, source::sha256_hex));
    t.truth(maintainer::variant_index(after, now, maintainer::DraftCapture { "gem", "1.0.0.2.6", b, 1 }, source::sha256_hex));
    var audit = maintainer::VariantAudit { old: before, now: after, .. };
    let wiki = "{{Item\n|class_id=Active Skill Gem\n|base_item_id=Metadata/Items/Gems/F\n|skill_id=Fire\n}}";
    t.truth(maintainer::variant_page(audit, "Fire", 0, 1, 1, 1, "wikitext", wiki));
    t.equal(audit.bindings.len, 1); t.equal(maintainer::variant_effective_status(audit, audit.bindings[0]), "review_unique_same_variant");
    var rows = str(""); var facts = profiling::Facts {}; t.truth(maintainer::variant_report(audit, rows, facts));
    t.truth(find(facts.rows, "Page:Fire\tgame variant candidate\tGem:Metadata/Items/Gems/F#Variant\n") >= 0);
    t.truth(maintainer::variant_page(audit, "Other", 0, 2, 2, 2, "wikitext", wiki));
    var again = str(""); var c = profiling::Facts {}; t.truth(maintainer::variant_report(audit, again, c)); t.equal(c.rows.len, 0);
    t.equal(maintainer::variant_effective_status(audit, audit.bindings[0]), "held_competing_supplied_wiki_articles");
    t.is_false(maintainer::variant_page(audit, "Other", 0, 3, 3, 3, "wikitext", wiki));
    var competitor = maintainer::VariantAudit { old: before, now: after, .. };
    t.truth(maintainer::variant_page(competitor, "Fire", 0, 1, 1, 1, "wikitext", wiki));
    let explicit = "{{Item\n|class_id=Active Skill Gem\n|metadata_id=Metadata/Items/Gems/F\n|skill_id=Different\n|gem_effect_id=Variant\n}}";
    t.truth(maintainer::variant_page(competitor, "Explicit", 0, 2, 2, 2, "wikitext", explicit));
    t.equal(maintainer::variant_effective_status(competitor, competitor.bindings[0]), "held_competing_supplied_wiki_articles");
    var stale = maintainer::VariantAudit { old: before, now: after, .. };
    t.truth(maintainer::variant_page(stale, "Fire", 0, 1, 2, 1, "wikitext", wiki));
    t.equal(stale.bindings[0].status, "held_revision_not_confirmed_latest");
}
