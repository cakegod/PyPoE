import std;
import game from "../game";
import testing from "../../tools/vendor/goose-test/testing";

fn test_english_links(t: Test&) {
    var links = game::Links {};
    links.init_links(true);
    t.equal(links.english("Blight Monsters and Blighted Bosses"), "[[Blight]] [[Monster|Monsters]] and Blighted [[Boss|Bosses]]");
    for row in split(embed_file("fixtures/links.tsv"), '\n') {
        if row.len == 0 { continue; }
        let text, expected, ok = split_once(row, '\t');
        let actual = links.english(text);
        t.truth(ok);
        t.equal(actual, expected);
    }
}

fn test_keyword_semantics(t: Test&) {
    var lang = game::Links {};
    lang.init_links(false);
    lang.terms.insert("Buff", "Buff (effect)");
    let text = "[Buff]\r\n[Total|Sum] [[Page|Text]] [Missing|Missings]";
    t.equal(lang.keywords(text, false), "[[Buff (effect)|Buff]]<br>Sum [[Page|Text]] [[Missing]]s");
    let skip = str("[DNT] ", text);
    t.equal(lang.keywords(skip, false), skip);
    lang.overrides.insert("Armour", "Armour\tArm|Limb\tArmour|Gear");
    t.equal(lang.keywords("[Armour|Armour] [Armour|Armours] [Armour|Arm's] [Armour|Arm guard]", false), "[[Armour]] [[Gear|Armours]] [[Armour|Arm's]] [[Armour|Arm guard]]");
    let fields = "[Attack|Attack] [Attack|] [Total|first|second] [[Page|Text]] []";
    t.equal(lang.keywords(fields, false), "[[Attack]] [[Attack|]] first|second [[Page|Text]] []");
    t.equal(lang.keywords(fields, true), "{{keyword|Attack}} {{keyword|Attack|}} {{keyword|Total|first|second}} [[Page|Text]] []");
    t.equal(lang.keywords(fields, false, true), "Attack  first|second [[Page|Text]] []");
    for first in [true, false] {
        t.equal(lang.keywords("[Fire|Burn] [[Page|Label]] [Cold]", first, true), "Burn [[Page|Label]] Cold");
    }
}
