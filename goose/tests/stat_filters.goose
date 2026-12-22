import formats from "../formats";
import std;

fn parse(text: u8[:], file: formats::StatFilters&) -> u8[>..] {
    var data: u8[>..] = [];
    formats::encode_utf16le(text, data, true);
    return formats::read_filters(data, file);
}

fn invalid(text: u8[:], expected: u8[:]) {
    var file = formats::StatFilters {};
    let error = parse(text, file);
    if !starts_with(error, expected) || file.skills.count != 0 || file.groups.count != 0 { abort(str(text, ": ", error)); }
}

fn main() {
    for nested in [false, true] {
        let groups = if nested { "group base\r\n{\r\nfire\r\n}\r\ngroup damage\r\n{\r\nbase_input\r\n$base\r\n}\r\n" } else { "group damage\r\n{\r\nbase_damage\r\nmore_damage\r\n}\r\n" };
        let text = str(groups, "skill_id \"stats.txt\"\r\n{\r\n$damage\r\nfinal_damage\r\n}\r\n");
        var file = formats::StatFilters {};
        let error = parse(text, file);
        if error.len != 0 { abort(error); }
        let group = file.groups.get("damage");
        let skill = file.skills.get("skill_id");
        guard group else { abort("missing group"); }
        guard skill else { abort("missing skill"); }
        if skill.path != "stats.txt" || skill.stats.len != 3 || group.stats.len != 2 || skill.stats[2] != "final_damage" { abort("skill block"); }
        let expected = if nested { ["base_input", "fire"] } else { ["base_damage", "more_damage"] };
        for name, i in expected { if group.stats[i] != name || skill.stats[i] != name { abort(name); } }
    }
    var file = formats::StatFilters {};
    let error = parse("copy third second\ncopy second first\ncopy second first // repeated\nfirst   \"metadata/skill-stats.txt\"\n{\n$damage\nbonus_+% #supports_all\n}\ngroup damage\n{\npower\n}", file);
    if error.len != 0 { abort(error); }
    for name in ["first", "second", "third"] {
        let entry = file.skills.get(name);
        guard entry else { abort(name); }
        if entry.path != "metadata/skill-stats.txt" || entry.stats.len != 3 || entry.stats[0] != "power" || entry.stats[1] != "bonus_+%" || entry.stats[2] != "#supports_all" { abort(name); }
    }
    let first = file.skills.get("first");
    let third = file.skills.get("third");
    guard first else { abort("first"); }
    guard third else { abort("third"); }
    third.stats[0] = "changed";
    if first.stats[0] != "power" { abort("aliased copy"); }
    invalid("skill_id \"stats.txt\"\r\n{\r\n$missing\r\n}\r\n", "Unknown stat filter group 'missing'");
    invalid("group first\n{\n$second\n}\ngroup second\n{\n$first\n}", "Cyclic stat filter group");
    invalid("garbage\ngroup damage\n{\nfire\n}", "Malformed stat filter section");
    invalid("group damage\n{\nfire\n}\ngarbage", "Malformed stat filter section");
    invalid("copy a b", "Unknown stat filter skill 'b'");
    invalid("copy a b\ncopy b a", "Cyclic stat filter copy");
    invalid("copy a b\ncopy a c", "Conflicting stat filter copy 'a'");
    invalid("copy a b\na \"x\"\n{\n}", "Conflicting stat filter copy 'a'");
    invalid("a \"x\"\n{\n}\na \"y\"\n{\n}", "Duplicate stat filter skill 'a'");
    invalid("group g\n{\n}\ngroup g\n{\n}", "Duplicate stat filter group 'g'");
    invalid("group g\n{\nstat", "Unclosed stat filter block");
    invalid("group g\n{\n$\n}", "Malformed stat filter token");
}
