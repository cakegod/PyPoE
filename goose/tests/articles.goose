import knowledge from "../knowledge";
import profiling from "../profiling";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import testing from "../../tools/vendor/goose-test/testing";
import std;
import json;

fn test_item_articles(t: Test&) {
    let data = embed_file("fixtures/articles.jsonl");
    var index = 0;
    var count = 0;
    for line in split(data, '\n') {
        if line.len == 0 { continue; }
        let label = str(index);
        index++;
        t.named(label) {
            var doc:     json::Node[>..] = [];
            var decoded: u8[>..]         = [];
            let root, err = json::parse(line, doc, decoded);
            guard root else { t.fail(err); }
            let source, ok = json::as_string(json::member(root, "text"));
            let generated, mode = json::as_bool(json::member(root, "generated"));
            let expected, valid = json::as_string(json::member(root, "error"));
            let fields = json::member(root, "fields");
            guard fields else { t.fail(line); }
            t.truth(mode);
            t.truth(ok);
            t.truth(valid);
            var found: GemField[>..] = [];
            for attempt in 2 {
                found.clear();
                let error = project_item_article(source, found, generated);
                t.equal(error, expected);
                if error.len != 0 { continue; }
                match fields.val {
                    Obj o => { t.equal(o.count, found.len); },
                    _ => { t.fail(line); },
                }
                for field in found {
                    let value, present = json::as_string(json::member(fields, field.key));
                    t.truth(present);
                    t.equal(field.value, value);
                }
            }
            count++;
        };
    }
    t.truth(count >= 37);
}

fn test_catalogue_fields(t: Test&) {
    var a: GemField[>..] = []; var b: GemField[>..] = [];
    t.equal(project_item_article("{{Item|static_stat1_id=a|static_stat1_value=3|static_stat2_id=b|static_stat2_value=2}}", a), "");
    t.equal(project_item_article("{{Item|static_stat2_id=a|static_stat2_value=3|static_stat1_id=b|static_stat1_value=2}}", b), "");
    t.truth(equivalent_static(a, b));
    t.equal(numbered_stat(a, "static_stat1_value"), "a");
    t.equal(numbered_stat(b, "static_stat1_value"), "b");
    b = [];
    t.equal(project_item_article("{{Item|static_stat2_id=a|static_stat2_value=4|static_stat1_id=b|static_stat1_value=2}}", b), "");
    t.is_false(equivalent_static(a, b));
    t.equal(review_kind("advanced_thaumaturgy_stat_text", "", "bonus"), "Gemling");
    t.equal(review_kind("drop_text", "edited", ""), "Preserve");
    t.equal(review_kind("level7_cost", "10", "11"), "Number");
}

fn test_review_evidence(t: Test&) {
    var f: GemField[>..] = [];
    t.equal(project_item_article("{{Item|drop_enabled=false}}", f), "");
    t.equal(article_hold(f, "", "Example"), "");
    t.equal(article_hold(f, "* Disabled the Example Support Gem.", "Example"), "Disable notice");
    t.equal(article_hold(f, "* Disabled the Other Support Gem.", "Example"), "");
    f = [];
    t.equal(project_item_article("{{Item|removal_version=1.0.0}}", f), "");
    t.equal(article_hold(f, "", "Example"), "Historical");
    t.equal(text_delta("(1.5-30)% speed", "(0-30)% speed"), "Zero lower bound");
    t.equal(text_delta("(1-30)% speed", "(0-31)% speed"), "Numbers");
    t.equal(text_delta("1.5 seconds", "1.6 seconds"), "Numbers");
    t.equal(text_delta("+5% speed", "-5% speed"), "Wording or effect");
    t.equal(text_delta("1 more", "1 more<br>2 less"), "More client lines");
    t.equal(text_delta("1 more", ""), "Wiki only");
    t.equal(text_delta("1 more", "1 more"), "Presentation");
}

fn test_named_item_grants(t: Test&) {
    var names = str("");
    item_grants("Granted as an [[inherent skill]] from {{il|Acrid Wand}} and {{il|Corpsewade}}.") { name => format(names, name, ";"); };
    item_grants("Drops from {{il|Not a grant}}.") { name => names.append(name); };
    item_grants("Granted as a skill from {{il|id=Ambiguous}}.") { name => names.append(name); };
    t.equal(names, "Acrid Wand;Corpsewade;");
}

fn test_internal_evidence(t: Test&) {
    var f: GemField[>..] = [];
    t.equal(project_item_article("{{Item|level1_stat1_id=heal_duration_ms|level1_stat1_value=4000|level1_stat_text=Recovers 10% over 4 seconds|quality_type1_stat_text=Recovers (1-20)% over 0 seconds|stat_text=Recovers (10-30)% over 4 seconds}}", f), "");
    t.equal(duration_issue(f, "recovers (1-20)% over 0 seconds", "recovers (10-30)% over 4 seconds"), "heal_duration_ms");
    t.equal(duration_issue(f, "other effect over 0 seconds", "recovers (10-30)% over 4 seconds"), "");
    t.equal(duration_issue(f, "recovers (1-20)% over 4 seconds", "recovers (10-30)% over 4 seconds"), "");
    t.equal(range_end("deals (1-31) to (20-585) damage", false)[..], "deals 1 to 20 damage");
    t.equal(range_end("deals (1-31) to (20-585) damage", true)[..], "deals 31 to 585 damage");
    t.equal(range_end("(non-hit) (3-1.5)", false)[..], "(non-hit) 3");
    t.equal(actor_time("primary cast 400 ms; commanded effect 1000 ms", "1.0"), "Commanded effect");
    t.equal(actor_time("primary cast 400 ms; commanded effect 1000 ms", "0.4"), "Primary");
    t.equal(actor_time("primary cast 400 ms; commanded effect 400 ms", "0.4"), "Both");
    t.equal(actor_time("", "1.0"), "Unknown");
}

fn test_rounding_evidence(t: Test&) {
    var f: GemField[>..] = [];
    t.equal(project_item_article("{{Item|level18_stat1_id=base_fire_damage_to_deal_per_minute|level18_stat1_value=2703}}", f), "");
    t.truth(half_step(f, "level18_stat_text", "deals 45 damage", "deals 45.1 damage"));
    t.is_false(half_step(f, "level18_stat_text", "deals 54 damage", "deals 54.1 damage"));
    t.is_false(half_step(f, "level17_stat_text", "deals 45 damage", "deals 45.1 damage"));
    t.is_false(half_step(f, "level18_stat_text", "45 to 90", "45.1 to 92"));
}

fn test_verified_tier(t: Test&) {
    t.truth(tier_explains("deals (9-266) damage", "deals (16-266) damage", "deals 9 damage", "deals 16 damage"));
    t.is_false(tier_explains("deals (9-266) damage", "deals (16-267) damage", "deals 9 damage", "deals 16 damage"));
    t.is_false(tier_explains("deals (9-266) damage", "deals (16-266) damage", "deals 9 damage", "deals 17 damage"));
    t.equal(range_match("deals (9-266) damage", "deals 9 damage<br>deals 12 damage", false), "Ambiguous");
    t.equal(range_match("deals (9-266) damage", "deals 265 damage", true), "Mismatch");
}

fn test_primary_and_quality(t: Test&) {
    t.equal(primary_summary("<big>stab</big><br>deals (1-3)<br><br><big>blast</big><br>deals (2-5)"), "<big>stab</big><br>deals (1-3)");
    var f: GemField[>..] = [];
    t.equal(project_item_article("{{Item|quality_type1_stat1_id=damage_+%|quality_type1_stat1_value=1500}}", f), "");
    t.equal(quality_percent(f, "(1.5-30)% increased damage"), "Match");
    t.equal(quality_percent(f, "(0-30)% increased damage"), "Match");
    t.equal(quality_percent(f, "(0-15)% increased damage"), "Review scaling");
    t.equal(quality_percent(f, "(0-15) metres"), "");
}

fn test_effect_alignment(t: Test&) {
    var result = str("");
    effect_changes("a 1<br>b<br>b<br><big>blast</big><br>c", "a 2<br>b<br>c<br>d") { label, before, after, from_section, to_section =>
        if label == "Section changed" { t.equal(from_section, "<big>blast</big>"); t.equal(to_section, ""); }
        format(result, label, ":", before, "/", after, ";");
    };
    t.equal(result[..], "Different operands:a 1/a 2;Section changed:c/c;Wiki only:b/;Client only:/d;");
    t.equal(queue_priority("Historical", "Number", false), "");
    t.equal(queue_priority("", "Prior client", false), "Patch");
    t.equal(queue_priority("", "Number", true), "Actor");
}

fn test_queue_markup(t: Test&) {
    t.truth(queue_edit("stat_text", "[[Fire]] (5-8)<br>65%", "[[Fire]] (6-9)<br>85%"));
    t.truth(queue_edit("cast_time", "1.0", "0.4"));
    t.is_false(queue_edit("stat_text", "[[Fire 1|Fire]] 5", "[[Fire 2|Fire]] 6"));
    t.is_false(queue_edit("stat_text", "{{skill|1}} 5", "{{skill|2}} 6"));
    t.is_false(queue_edit("stat_text", "{{x|{{y}}|1}} 4", "{{x|{{y}}|2}} 5"));
    t.is_false(queue_edit("stat_text", "<ref>5</ref> 4", "<ref>6</ref> 5"));
    t.is_false(queue_edit("stat_text", "5% less", "6% more"));
    t.is_false(queue_edit("stat_text", "5%", "5%"));
    t.is_false(queue_edit("cast_time", "1", "1..2"));
}
