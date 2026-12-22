import std;
import game from "../game";

fn main() {
    var links = game::Links {};
    links.init_links(true);
    if links.english("Blight Monsters and Blighted Bosses") != "[[Blight]] [[Monster|Monsters]] and Blighted [[Boss|Bosses]]" { abort("Blight before linked nouns"); }
    for row in split(embed_file("fixtures/links.tsv"), '\n') {
        if row.len == 0 { continue; }
        let text, expected, ok = split_once(row, '\t');
        let actual = links.english(text);
        if !ok || actual != expected { print(actual); abort(expected); }
    }
    var lang = game::Links {};
    lang.init_links(false);
    lang.terms.insert("Buff", "Buff (effect)");
    let text = "[Buff]\r\n[Total|Sum] [[Page|Text]] [Missing|Missings]";
    if lang.keywords(text, false) != "[[Buff (effect)|Buff]]<br>Sum [[Page|Text]] [[Missing]]s" { abort("keyword targets"); }
    let skip = str("[DNT] ", text);
    if lang.keywords(skip, false) != skip { abort("do not translate"); }
    lang.overrides.insert("Armour", "Armour\tArm|Limb\tArmour|Gear");
    if lang.keywords("[Armour|Armour] [Armour|Armours] [Armour|Arm's] [Armour|Arm guard]", false) != "[[Armour]] [[Gear|Armours]] [[Armour|Arm's]] [[Armour|Arm guard]]" { abort("longest spelling"); }
    let fields = "[Attack|Attack] [Attack|] [Total|first|second] [[Page|Text]] []";
    if lang.keywords(fields, false) != "[[Attack]] [[Attack|]] first|second [[Page|Text]] []" { abort("keyword separator"); }
    if lang.keywords(fields, true) != "{{keyword|Attack}} {{keyword|Attack|}} {{keyword|Total|first|second}} [[Page|Text]] []" { abort("keyword template"); }
    if lang.keywords(fields, false, true) != "Attack  first|second [[Page|Text]] []" { abort("strip"); }
    for first in [true, false] {
        if lang.keywords("[Fire|Burn] [[Page|Label]] [Cold]", first, true) != "Burn [[Page|Label]] Cold" { abort("strip wiki links"); }
    }
}
