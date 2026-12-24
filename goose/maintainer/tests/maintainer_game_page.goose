import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import maintainer from "..";
import maintainer.game_page;
import testing from "../../../tools/vendor/goose-test/testing";
import std;

fn test_explicit_game_projection(t: Test&) {
    var facts = profiling::Facts {}; var ev = str("");
    let raw = "{{Item\n|class_id=Active Skill Gem\n|metadata_id=Metadata/Items/Gem/SkillGemFireball\n|skill_id=FireballPlayer\n|gem_effect_id=FireballVariant\n|static_stat1_id=damage_+%\n|level1_stat1_id=fire\n|level2_stat1_id=fire\n}}";
    t.truth(maintainer::scan_game_page(facts, ev, "Fireball", 150406, raw));
    t.truth(find(facts.rows, "Page:Fireball\tgame identity\tGem:Metadata/Items/Gem/SkillGemFireball#FireballVariant\n") >= 0);
    t.truth(find(ev, "Page:Fireball\tgame identity\tGem:Metadata/Items/Gem/SkillGemFireball#FireballVariant\tFireball\t150406\t5\tdirect\n") >= 0);
}

fn test_identity_requires_variant_not_matching_skill_name(t: Test&) {
    var facts = profiling::Facts {}; var ev = str("");
    let raw = "{{Item\n|class_id=Active Skill Gem\n|metadata_id=Metadata/Items/Gem/SkillGemFireball\n|skill_id=FireballPlayer\n|name=Fireball\n}}";
    t.truth(maintainer::scan_game_page(facts, ev, "Fireball", 150406, raw));
    t.equal(facts.rows[..], "Page:Fireball\tgame dependency metadata_id\tItem:Metadata/Items/Gem/SkillGemFireball\nPage:Fireball\tgame dependency skill_id\tSkill:FireballPlayer\nPage:Fireball\tgame identity unresolved\t=missing or invalid explicit gem_effect_id\n");
    t.equal(ev[..], "Page:Fireball\tgame dependency metadata_id\tItem:Metadata/Items/Gem/SkillGemFireball\tFireball\t150406\t3\tdirect\nPage:Fireball\tgame dependency skill_id\tSkill:FireballPlayer\tFireball\t150406\t4\tdirect\nPage:Fireball\tgame identity unresolved\t=missing or invalid explicit gem_effect_id\tFireball\t150406\t1\tunresolved\n");
}
fn test_template_boundaries_and_negative_cases(t: Test&) {
    let box = "{{Item|class_id=Ring|metadata_id=Metadata/Items/RingA}}";
    fn negative(raw: u8[:]) {
        var facts = profiling::Facts {}; var ev = str("");
        t.truth(maintainer::scan_game_page(facts, ev, "Example", 22, raw));
        t.truth(find(facts.rows, "\tgame identity\t") < 0);
        t.truth(find(ev, "\tunresolved\n") >= 0);
    }
    negative(str(box, box)); negative(str("{{Other|example=", box, "}}"));
    negative(str(box, "{{Other|example=", box, "}}")); negative(str("<div>", box, "</div>"));
    for raw in ["{{Item|class_id=Ring|metadata_id=Metadata/Items/A| metadata_id = Metadata/Items/A}}", "{{Item|a|metadata_id=Metadata/Items/X|class_id=Ring}}", "{{Item|class_id=Ring|metadata_id=Metadata/Items/A|base_item_id=}}", "{{Item|class_id=Ring|metadata_id={{Other|a}}}}", "{{Item|class_id=Ring|metadata_id=Metadata/Items/A", "{{Item|class_id=Ring|metadata_id=Metadata/Items/../A}}"] { negative(raw); }
    fn ignored(raw: u8[:]) {
        var facts = profiling::Facts {}; var ev = str("");
        t.truth(maintainer::scan_game_page(facts, ev, "Example", 22, raw));
        t.equal(facts.rows.len, 0); t.equal(ev.len, 0);
    }
    ignored(str("<!--", box, "-->")); ignored(str("<nowiki>", box, "</nowiki>"));
    ignored(str("<ref name='example'>", box, "</ref>")); ignored(str("<gallery>", box, "</gallery>"));
    ignored(str("<!-- reason -->\n#REDIRECT [[Other]]\n", box));
    var facts = profiling::Facts {}; var ev = str("");
    t.truth(maintainer::scan_game_page(facts, ev, "Template:Example/doc", 22, box));
    t.equal(facts.rows.len, 0);
    t.truth(!maintainer::scan_game_page(facts, ev, "Bad\tTitle", 22, box));
    t.truth(!maintainer::scan_game_page(facts, ev, "Bad", 0, box));
    // The existing Item parser permits repeated inventory icons, literal
    // pipes in links, and comments in a template name.
    let good = "{{It<!--comment-->em|class_id=Ring|metadata_id=Metadata/Items/RingA|inventory_icon=X|inventory_icon=Y|notes=[[A|B]]<ref name=\"x|y\">a|b</ref>}}";
    t.truth(maintainer::scan_game_page(facts, ev, "Example", 22, good));
    t.equal(facts.rows[..], "Page:Example\tgame identity\tItem:Metadata/Items/RingA\n");
}
fn test_historical_and_variant_holds(t: Test&) {
    let prefix = "{{Item|class_id=Active Skill Gem|base_item_id=Metadata/Items/Gem/X|gem_effect_id=Variant|skill_id=FireballPlayer";
    for suffix in ["|removal_version=1.0}}", "|release_version=Unreleased}}", "|is_in_game=False}}", "|drop_text=Can only acquired in early access standard league}}", "}}\n{{Historical content}}", "}}\n{{Nobots}}", "|gem_description=[DNT] Placeholder}}"] {
        let raw = str(prefix, suffix);
        var facts = profiling::Facts {}; var ev = str("");
        t.truth(maintainer::scan_game_page(facts, ev, "Historical", 25, raw));
        t.truth(find(ev, "\tgame identity\tGem:Metadata/Items/Gem/X#Variant\tHistorical\t25\t1\tcandidate\n") >= 0);
        t.truth(find(ev, "\tunresolved\n") >= 0 && find(ev, "\tdirect\n") < 0);
    }
    var facts = profiling::Facts {}; var ev = str("");
    t.truth(maintainer::scan_game_page(facts, ev, "Unique", 5, "{{Item|class_id=Ring|rarity_id=unique|base_item_id=Metadata/Items/RingA}}"));
    t.truth(find(facts.rows, "\tgame identity\t") < 0 && find(facts.rows, "\tgame dependency base_item_id\tItem:Metadata/Items/RingA\n") >= 0);
    t.truth(maintainer::scan_game_page(facts, ev, "Legacy", 6, "{{Item|class_id=Key|metadata_id=Metadata/Items/Pinnacle/PinnacleKey1}}"));
    t.truth(find(ev, "Page:Legacy\tgame identity\tItem:Metadata/Items/Pinnacle/PinnacleKey1\tLegacy\t6\t1\tcandidate\n") >= 0);
}
fn test_release_family_examples(t: Test&) {
    // Minimal identities match the repository's release-contract fixtures;
    // a title's spelling never substitutes for the explicit template field.
    let titles = ["Modifier:Strong", "Passive Skill:Power", "Area:Lake", "Candlemass", "Deadeye"];
    let raws = ["{{Mod|id=Strong|stat1_id=damage_+%|granted_skill=A, B}}", "{{Passive skill|id=Power|stat1_id=damage|stat1_value=12}}", "{{Area|id=Lake|connection_ids=Hall, Cave|boss_monster_ids=Metadata/Monsters/Boss}}", "{{MonsterBox|metadata_id=Metadata/Monsters/Boss|name=Candlemass|skill_ids=Hit}}", "{{Ascendancy class|name=Deadeye|id=Ranger1}}"];
    let ids = ["Modifier:Strong", "Passive:Power", "Area:Lake", "Monster:Metadata/Monsters/Boss", "Ascendancy:Ranger1"];
    var facts = profiling::Facts {}; var ev = str("");
    for raw, i in raws {
        t.truth(maintainer::scan_game_page(facts, ev, titles[i], i + 1, raw));
        t.truth(find(ev, str("Page:", titles[i], "\tgame identity\t", ids[i], "\t", titles[i], "\t", i + 1, "\t1\tdirect\n")) >= 0);
    }
    for link in ["Page:Modifier:Strong\tgame dependency granted_skill\tSkill:A\n", "Page:Modifier:Strong\tgame dependency stat1_id\tStat:damage_+%\n", "Page:Area:Lake\tgame dependency connection_ids\tArea:Cave\n", "Page:Area:Lake\tgame dependency boss_monster_ids\tMonster:Metadata/Monsters/Boss\n"] { t.truth(find(facts.rows, link) >= 0); }
    t.truth(maintainer::scan_game_page(facts, ev, "Titan", 7, "{{Ascendancy class|name=Titan}}"));
    t.truth(find(facts.rows, "Page:Titan\tgame identity unresolved\t=ascendancy has no explicit internal id\n") >= 0);
    t.truth(maintainer::scan_game_page(facts, ev, "Empty", 7, "{{Other|id=Fake}}"));
    t.truth(find(facts.rows, "Page:Empty") < 0);
    // Evidence rows are exact fact triples plus four provenance columns.
    var n = 0;
    for row in split(ev, '\n') {
        if row.len == 0 { continue; }
        let cols = split(row, '\t'); t.equal(cols.len, 7);
        let prefix = row[..cols[0].len + cols[1].len + cols[2].len + 2];
        t.truth(find(facts.rows, str(prefix, "\n")) >= 0);
        n++;
    }
    t.truth(n > 5);
}

fn test_nested_markup_cannot_invent_identity(t: Test&) {
    let box = "{{Item|class_id=Ring|metadata_id=Metadata/Items/Fake}}";
    // ArticleTemplate.read refuses all these nested templates: a rendered
    // example, a transclusion-only fragment, a heading, or a cell is not
    // the article's own Item infobox.
    for raw in ["<includeonly>{{Item|class_id=Ring|metadata_id=Metadata/Items/Fake}}</includeonly>",
                "<noinclude>{{Item|class_id=Ring|metadata_id=Metadata/Items/Fake}}</noinclude>",
                "<onlyinclude>{{Item|class_id=Ring|metadata_id=Metadata/Items/Fake}}</onlyinclude>",
                "== {{Item|class_id=Ring|metadata_id=Metadata/Items/Fake}} ==",
                "{|\n|-\n| {{Item|class_id=Ring|metadata_id=Metadata/Items/Fake}}\n|}",
                "{|\n|-\n| cell\n{{Item|class_id=Ring|metadata_id=Metadata/Items/Fake}}\n|}",
                "{{Item|class_id=Ring|notes=<span>x|metadata_id=Metadata/Items/Fake|tail=x</span>}}",
                "{{Item|class_id=Ring|notes=<span>x|metadata_id=Metadata/Items/Fake|tail=x}}"] {
        var facts = profiling::Facts {}; var ev = str("");
        t.truth(maintainer::scan_game_page(facts, ev, "Example", 22, raw));
        t.truth(find(facts.rows, "\tgame identity\t") < 0);
        t.truth(find(ev, "\tunresolved\n") >= 0);
    }
    var facts = profiling::Facts {}; var ev = str("");
    let nested = str("Heading\n<includeonly>\n", box, "\n</includeonly>");
    t.truth(maintainer::scan_game_page(facts, ev, "Example", 23, nested));
    t.truth(find(ev, "\tExample\t23\t3\tunresolved\n") >= 0);
    facts.rows.clear(); ev.clear();
    // A real explicit field after HTML content must still be found.
    let good = "{{Item|class_id=Ring|notes=<span>a|b = c</span>|metadata_id=Metadata/Items/Real}}";
    t.truth(maintainer::scan_game_page(facts, ev, "Example", 24, good));
    t.equal(facts.rows[..], "Page:Example\tgame identity\tItem:Metadata/Items/Real\n");
    t.equal(ev[..], "Page:Example\tgame identity\tItem:Metadata/Items/Real\tExample\t24\t1\tdirect\n");
}
